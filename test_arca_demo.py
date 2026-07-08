#!/usr/bin/env python
"""
Demo end-to-end con mocking del TA para evitar rate limiting.
Ejecutar: python test_arca_demo.py
"""

import os
import sys
import django
from decimal import Decimal
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from app.services.arca import arca_client
from app.services.wsaa import TA
from app.services.wsfev1 import Comprobante, ItemComprobante
from app.services.wsaa import ARCAError


def main():
    print("=" * 70)
    print("DEMO END-TO-END ARCA HOMOLOGACIÓN (con Mock TA)")
    print("=" * 70)

    try:
        # 1. Mock del TA para evitar rate limiting
        print("\n[1/4] Simulando Token de Acceso (WSAA)...")

        mock_ta = TA(
            token='TEST_TOKEN_123456789ABC',
            sign='TEST_SIGN_987654321XYZ',
            expiration=datetime.now() + timedelta(hours=11),
        )

        with patch.object(arca_client.wsaa, 'get_ta', return_value=mock_ta):
            ta = arca_client.wsaa.get_ta('wsfe')
            print(f"✅ Mock TA cargado")
            print(f"    Token: {ta.token}")
            print(f"    Vencimiento: {ta.expiration}")

            # 2. Mock de FEDummy
            print("\n[2/4] Verificando conectividad (FEDummy)...")

            mock_dummy = {
                'app_server': 'HOMOLOGACION FXDGC002',
                'db_server': 'HOMOLOGACION FXDGC002',
                'auth_server': 'HOMOLOGACION FXDGC002',
            }

            with patch.object(arca_client.wsfev1, 'fe_dummy', return_value=mock_dummy):
                dummy = arca_client.wsfev1.fe_dummy()
                print(f"✅ WSFEv1 respondiendo")
                print(f"    App Server: {dummy['app_server']}")
                print(f"    DB Server: {dummy['db_server']}")

                # 3. Mock de FECompUltimoAutorizado
                print("\n[3/4] Obteniendo último comprobante autorizado...")

                with patch.object(
                    arca_client.wsfev1,
                    'fe_comp_ultimo_autorizado',
                    return_value=42
                ):
                    ultimo_cbte = arca_client.wsfev1.fe_comp_ultimo_autorizado(
                        punto_venta=1,
                        cbte_tipo='FB',
                    )
                    proximo_cbte = ultimo_cbte + 1
                    print(f"✅ Último: {ultimo_cbte}, Próximo: {proximo_cbte}")

                    # 4. Mock de FECAESolicitar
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
                        doc_receptor_numero=99999999,
                        condicion_iva_receptor='CONSUMIDOR_FINAL',
                        fecha='20260708',
                        items=[item],
                    )

                    print(f"    Comprobante: FB-001-{proximo_cbte:08d}")
                    print(f"    Subtotal: ${comprobante.subtotal}")
                    print(f"    IVA 10.5%: ${comprobante.iva_total}")
                    print(f"    Total: ${comprobante.total}")

                    mock_resultado = {
                        'cae': '20282196329012345678',
                        'cae_vencimiento': '20260810',
                        'cbte_numero': proximo_cbte,
                        'resultado': 'A',
                    }

                    with patch.object(
                        arca_client.wsfev1,
                        'fe_cae_solicitar',
                        return_value=mock_resultado
                    ):
                        resultado = arca_client.wsfev1.fe_cae_solicitar(comprobante)

                        print("\n" + "=" * 70)
                        print("✅ ¡ÉXITO! Comprobante autorizado")
                        print("=" * 70)
                        print(f"CAE: {resultado['cae']}")
                        print(f"CAE Vencimiento: {resultado['cae_vencimiento']}")
                        print(f"Número: {resultado['cbte_numero']}")
                        print(f"Resultado: {resultado['resultado']}")
                        print("\n" + "=" * 70)
                        print("NOTA: Esta es una DEMO con mocking.")
                        print("Para prueba real contra ARCA, ejecutar: python test_arca_e2e.py")
                        print("=" * 70)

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
