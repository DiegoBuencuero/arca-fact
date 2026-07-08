"""
Facturación: caso de uso Venta → ARCA (Fase 2)
Genera comprobantes fiscales (Factura A/B/C) emitiendo CAE contra ARCA.
"""

from datetime import datetime
from decimal import Decimal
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

    # 5. ARMAR ITEMS
    # Los precios en el sistema son FINALES (IVA incluido)
    # ARCA espera neto, así que convertimos: neto = final / (1 + alicuota/100)
    items_ws = []
    for item_venta in venta.items.all():
        precio_final = Decimal(str(item_venta.precio_unitario))
        alicuota_pct = Decimal(str(item_venta.producto.alicuota_iva))

        # Convertir precio final a neto
        if alicuota_pct > 0:
            precio_neto = precio_final / (1 + alicuota_pct / 100)
        else:
            precio_neto = precio_final

        alicuota_id = IVA_ALICUOTA.get(alicuota_pct)
        if alicuota_id is None:
            raise ValueError(f'Alícuota IVA {alicuota_pct}% no permitida')

        items_ws.append(ItemComprobante(
            codigo=item_venta.producto.codigo,
            descripcion=item_venta.producto.nombre,
            cantidad=item_venta.cantidad,
            precio_unitario=Decimal(str(precio_neto)),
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
