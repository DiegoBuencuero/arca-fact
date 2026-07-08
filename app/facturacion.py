"""
Facturación: caso de uso Venta → ARCA (Fase 2)
Genera comprobantes fiscales (Factura A/B/C) emitiendo CAE contra ARCA.

Método del residuo: garantiza que neto + iva == total exacto al centavo.
"""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.utils import timezone

from app.models import Venta, Comprobante
from app.services.arca import arca_client
from app.services.codigos import CBTE_TIPO, DOC_TIPO, IVA_ALICUOTA, CONDICION_IVA_RECEPTOR
from app.services.wsfev1 import Comprobante as ComprobanteWS, ItemComprobante
from app.services.wsaa import ARCAError


def facturar_venta(venta: Venta) -> Comprobante:
    """
    Emite un comprobante fiscal para una venta consultando ARCA (WSFEv1 + WSAA).

    Args:
        venta: Instancia de Venta con items ya registrados

    Returns:
        Comprobante: Instancia guardada en BD con CAE autorizado

    Raises:
        ValueError: Validación fallida (sin items, sucursal inactiva, NC/ND no soportadas)
        ARCAError: Error de ARCA (rechazo, red, timeout, etc.)
    """

    # 1. IDEMPOTENCIA
    if venta.estado == 'AUTORIZADA' and hasattr(venta, 'comprobante'):
        return venta.comprobante

    # 2. VALIDACIONES PREVIAS
    if not venta.items.exists():
        raise ValueError('La venta debe tener al menos un item')

    if not venta.sucursal.activa:
        raise ValueError('La sucursal no está activa')

    if venta.tipo_comprobante in ('ND', 'NC'):
        raise ValueError('Notas de Crédito/Débito no implementadas en esta fase')

    # 3. DETERMINAR LETRA Y DATOS DEL RECEPTOR
    if venta.cliente is None:
        # Consumidor final anónimo
        cbte_tipo = 'FB'
        doc_receptor_tipo = 'OTRO'
        doc_receptor_numero = 0
        condicion_iva_receptor = 'CONSUMIDOR_FINAL'
    else:
        # Cliente registrado: usar condición IVA del cliente
        condicion_iva_receptor = venta.cliente.condicion_iva

        if condicion_iva_receptor == 'RESPONSABLE_INSCRIPTO':
            cbte_tipo = 'FA'
            doc_receptor_tipo = 'CUIT'
            doc_receptor_numero = int(venta.cliente.numero_documento)
        elif condicion_iva_receptor == 'MONOTRIBUTISTA':
            cbte_tipo = 'FB'
            doc_receptor_tipo = 'CUIT'
            doc_receptor_numero = int(venta.cliente.numero_documento)
        elif condicion_iva_receptor == 'EXENTO':
            cbte_tipo = 'FB'
            # Usar CUIT si es numérico y de 11 dígitos, sino DNI
            try:
                numero = int(venta.cliente.numero_documento)
                if len(venta.cliente.numero_documento) == 11:
                    doc_receptor_tipo = 'CUIT'
                else:
                    doc_receptor_tipo = 'DNI'
            except (ValueError, TypeError):
                doc_receptor_tipo = 'OTRO'
                numero = 0
            doc_receptor_numero = numero
        else:
            # Otros casos: Consumidor Final por defecto
            cbte_tipo = 'FB'
            doc_receptor_tipo = 'CUIT' if venta.cliente.tipo_documento == 'CUIT' else 'DNI'
            try:
                doc_receptor_numero = int(venta.cliente.numero_documento)
            except (ValueError, TypeError):
                doc_receptor_numero = 0

    # 4. OBTENER NÚMERO DEL COMPROBANTE
    try:
        ultimo = arca_client.wsfev1.fe_comp_ultimo_autorizado(
            punto_venta=venta.sucursal.numero,
            cbte_tipo=cbte_tipo
        )
        proximo_numero = ultimo + 1
    except ARCAError as e:
        raise ARCAError(f'No se pudo obtener último comprobante: {str(e)}')

    # 5. ARMAR ITEMS (MÉTODO DEL RESIDUO)
    # Los precios en el sistema son FINALES (IVA incluido).
    # Agrupamos por alícuota, sumamos finales sin redondear, luego:
    #   final_redondeado = suma finales redondeada
    #   neto_redondeado = final / (1 + alic/100) redondeado
    #   iva = final_redondeado - neto_redondeado (residuo: garantiza exactitud)
    # Esto asegura que neto + iva == total al centavo, sin acumulación de errores.

    # Paso 1: agrupar items por alícuota y sumar importes finales
    finales_por_alicuota = {}  # {alicuota_pct: Decimal(suma_finales)}
    items_por_alicuota = {}    # {alicuota_pct: [ItemVenta, ...]}

    for item_venta in venta.items.all():
        alicuota_pct = Decimal(str(item_venta.producto.alicuota_iva))
        final_item = (item_venta.cantidad * Decimal(str(item_venta.precio_unitario)))

        if alicuota_pct not in finales_por_alicuota:
            finales_por_alicuota[alicuota_pct] = Decimal('0')
            items_por_alicuota[alicuota_pct] = []

        finales_por_alicuota[alicuota_pct] += final_item
        items_por_alicuota[alicuota_pct].append(item_venta)

    # Paso 2: procesar cada alícuota (calcular neto + iva con método del residuo)
    items_ws = []
    netos_y_ivas = {}  # {alicuota_pct: (neto_total, iva_total)}

    for alicuota_pct, suma_finales_sin_redondear in finales_por_alicuota.items():
        alicuota_id = IVA_ALICUOTA.get(float(alicuota_pct))
        if alicuota_id is None:
            raise ValueError(f'Alícuota IVA {alicuota_pct}% no permitida')

        # Redondear final
        final_redondeado = suma_finales_sin_redondear.quantize(Decimal('0.01'))

        # Calcular neto redondeado
        if alicuota_pct > 0:
            neto_redondeado = (final_redondeado / (1 + alicuota_pct / 100)).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
        else:
            neto_redondeado = final_redondeado

        # IVA por residuo: garantiza que neto + iva == final exacto
        iva_total = final_redondeado - neto_redondeado
        netos_y_ivas[alicuota_pct] = (neto_redondeado, iva_total)

        # Distribuir neto proporcional por item (para ARCA)
        items_grupo = items_por_alicuota[alicuota_pct]
        cantidad_total = sum(item.cantidad for item in items_grupo)

        for item_venta in items_grupo:
            proporcion = item_venta.cantidad / cantidad_total
            precio_neto_item = (neto_redondeado * proporcion / item_venta.cantidad).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )

            items_ws.append(ItemComprobante(
                codigo=item_venta.producto.codigo,
                descripcion=item_venta.producto.nombre,
                cantidad=item_venta.cantidad,
                precio_unitario=precio_neto_item,
                alicuota_iva_id=alicuota_id,
            ))

    # Fecha en formato YYYYMMDD
    fecha_str = timezone.now().strftime('%Y%m%d')

    # 6. CONSTRUIR COMPROBANTE PARA ARCA
    comprobante_ws = ComprobanteWS(
        cbte_tipo=cbte_tipo,
        punto_venta=venta.sucursal.numero,
        cbte_numero=proximo_numero,
        doc_receptor_tipo=doc_receptor_tipo,
        doc_receptor_numero=doc_receptor_numero,
        condicion_iva_receptor=condicion_iva_receptor,
        fecha=fecha_str,
        items=items_ws,
    )

    # 7. EMITIR CONTRA ARCA (dentro de transacción)
    try:
        with transaction.atomic():
            resultado = arca_client.wsfev1.fe_cae_solicitar(comprobante_ws)

            # Parsear resultado
            cae = resultado['cae']
            cae_vencimiento_str = resultado['cae_vencimiento']  # Formato YYYYMMDD

            # Convertir a date
            cae_vencimiento = datetime.strptime(cae_vencimiento_str, '%Y%m%d').date()

            # 8. PERSISTIR
            comprobante = Comprobante.objects.create(
                venta=venta,
                cbte_tipo=cbte_tipo,
                punto_venta=venta.sucursal.numero,
                numero=proximo_numero,
                neto=comprobante_ws.subtotal,
                iva=comprobante_ws.iva_total,
                total=comprobante_ws.total,
                cae=cae,
                cae_vencimiento=cae_vencimiento,
                qr_codigo='',  # Fase 4: QR con RG 4892
            )

            # Actualizar Venta
            venta.estado = 'AUTORIZADA'
            venta.cae = cae  # DEPRECADO: mantener para compatibilidad
            venta.cae_vencimiento = cae_vencimiento
            venta.subtotal = comprobante_ws.subtotal
            venta.impuestos = comprobante_ws.iva_total
            venta.total = comprobante_ws.total
            venta.save()

            return comprobante

    except ARCAError as e:
        # Rechazo de ARCA: guardar error en observaciones, NO autorizar
        error_msg = f'[ARCA] {str(e)}'
        venta.observaciones = error_msg
        venta.estado = 'PENDIENTE_CAE'  # Quedó pendiente, no autorizada
        venta.save()
        raise
