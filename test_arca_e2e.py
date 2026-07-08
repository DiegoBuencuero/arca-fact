#!/usr/bin/env python
"""
Script de prueba end-to-end contra homologación de ARCA.
Ejecutar: python test_arca_e2e.py
"""

import os
import sys
import django
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from app.services.arca import arca_client
from app.services.wsfev1 import Comprobante, ItemComprobante
from app.services.wsaa import ARCAError


def main():
    print("=" * 70)
    print("PRUEBA END-TO-END ARCA HOMOLOGACIÓN")
    print("=" * 70)

    try:
        # 1. Obtener TA de WSAA
        print("\n[1/4] Obteniendo Token de Acceso (WSAA)...")
        ta = arca_client.wsaa.get_ta('wsfe')
        print(f"✅ Token obtenido")
        print(f"    Token: {ta.token[:20]}...")
        print(f"    Vencimiento: {ta.expiration}")

        # 2. Verificar conectividad con FEDummy
        print("\n[2/4] Verificando conectividad (FEDummy)...")
        dummy = arca_client.wsfev1.fe_dummy()
        print(f"✅ WSFEv1 respondiendo")
        print(f"    App Server: {dummy['app_server']}")
        print(f"    DB Server: {dummy['db_server']}")

        # 3. Obtener último número autorizado
        print("\n[3/4] Obteniendo último comprobante autorizado...")
        ultimo_cbte = arca_client.wsfev1.fe_comp_ultimo_autorizado(
            punto_venta=1,
            cbte_tipo='FB',  # Factura B
        )
        proximo_cbte = ultimo_cbte + 1
        print(f"✅ Último: {ultimo_cbte}, Próximo: {proximo_cbte}")

        # 4. Emitir Factura B por $1000 (neto 10.5% IVA) a consumidor final
        print("\n[4/4] Emitiendo Factura B a consumidor final...")

        item = ItemComprobante(
            codigo='TEST001',
            descripcion='Producto de Prueba',
            cantidad=Decimal('1'),
            precio_unitario=Decimal('1000.00'),
            alicuota_iva_id=4,  # 10.5%
        )

        comprobante = Comprobante(
            cbte_tipo='FB',
            punto_venta=1,
            cbte_numero=proximo_cbte,
            doc_receptor_tipo='DNI',
            doc_receptor_numero=99999999,  # DNI consumidor final genérico
            condicion_iva_receptor='CONSUMIDOR_FINAL',
            fecha='20260708',
            items=[item],
        )

        print(f"    Comprobante: FB-001-{proximo_cbte:08d}")
        print(f"    Subtotal: ${comprobante.subtotal}")
        print(f"    IVA 10.5%: ${comprobante.iva_total}")
        print(f"    Total: ${comprobante.total}")

        resultado = arca_client.wsfev1.fe_cae_solicitar(comprobante)

        print("\n" + "=" * 70)
        print("✅ ¡ÉXITO! Comprobante autorizado")
        print("=" * 70)
        print(f"CAE: {resultado['cae']}")
        print(f"CAE Vencimiento: {resultado['cae_vencimiento']}")
        print(f"Número: {resultado['cbte_numero']}")
        print(f"Resultado: {resultado['resultado']}")

    except ARCAError as e:
        print("\n" + "=" * 70)
        error_msg = str(e)

        if "Computador no autorizado" in error_msg:
            print(f"⚠️  CERTIFICADO NO AUTORIZADO")
            print("=" * 70)
            print(f"""
El certificado es válido y la firma es correcta, pero no está
autorizado en AFIP para usar WSFEv1.

Para autorizar el certificado:
1. Ir a https://www.afip.gob.ar/
2. Buscar "Servicios Web"
3. Solicitar autorización para WSFEv1 (COMPG)
4. Esperar aprobación (generalmente inmediata en homologación)

CUIT del certificado: 20282196329
Certificado: settle2
CN: settle2
            """)

        elif "TA vigente en el servidor" in error_msg or "CEE ya posee" in error_msg:
            print(f"⏱️  RATE LIMITING DE ARCA")
            print("=" * 70)
            print(f"""
ARCA tiene un TA válido vigente del intento anterior.
Este es un límite de rate limiting en homologación.

Soluciones:
1. Esperar 12 horas a que expire el TA anterior
2. Usar un certificado/alias de computador diferente
3. Usar el TA cacheado del intento anterior (si existe)

Si ya tienes un TA cacheado en secrets/ta_wsfe.json,
el siguiente intento lo usará automáticamente.
            """)

        elif "Firma inválida" in error_msg:
            print(f"❌ ERROR EN FIRMA PKCS#7")
            print("=" * 70)
            print(f"Mensaje: {error_msg}")

        else:
            print(f"❌ ERROR DE ARCA")
            print("=" * 70)
            print(f"Mensaje: {error_msg}")

    except Exception as e:
        print("\n" + "=" * 70)
        print(f"❌ ERROR")
        print("=" * 70)
        print(f"Tipo: {type(e).__name__}")
        print(f"Mensaje: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    main()
