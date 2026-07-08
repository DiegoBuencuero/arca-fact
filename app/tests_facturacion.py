"""
Tests unitarios para facturacion.py
"""

from decimal import Decimal
from datetime import datetime, timedelta
from django.test import TestCase
from django.utils import timezone
from unittest.mock import Mock, patch, MagicMock

from app.models import Sucursal, Cliente, Producto, Venta, ItemVenta, Comprobante
from app.facturacion import facturar_venta
from app.services.wsaa import ARCAError


class TestFacturacionMapeoCliente(TestCase):
    """Tests para mapeo Cliente → Letra (FA/FB/FC) y condición IVA"""

    def setUp(self):
        self.sucursal = Sucursal.objects.create(
            nombre='Casa Central',
            numero=1,
            direccion='Av. Principal 100',
            ciudad='CABA',
            provincia='Buenos Aires',
            codigo_postal='1000',
            activa=True,
        )
        self.producto = Producto.objects.create(
            nombre='Producto Test',
            codigo='TEST001',
            descripcion='Producto para tests',
            unidad='U',
            precio_unitario=Decimal('1000.00'),
            alicuota_iva=Decimal('21'),
        )

    def test_consumidor_final_mapea_a_fb(self):
        """Cliente None (consumidor final) debe generar Factura B"""
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=None,
            numero=1,
            tipo_comprobante='FA',
            estado='BORRADOR',
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.producto,
            cantidad=Decimal('1'),
            precio_unitario=self.producto.precio_unitario,
            subtotal=Decimal('1000.00'),
            total=Decimal('1210.00'),
        )

        with patch('app.facturacion.arca_client.wsfev1.fe_comp_ultimo_autorizado', return_value=42):
            with patch('app.facturacion.arca_client.wsfev1.fe_cae_solicitar') as mock_cae:
                mock_cae.return_value = {
                    'cae': '12345678901234',
                    'cae_vencimiento': '20260710',
                    'cbte_numero': 43,
                    'resultado': 'A',
                }

                comp = facturar_venta(venta)

                # Verificar que se envió Factura B a ARCA
                call_args = mock_cae.call_args[0][0]  # Primer argumento (Comprobante)
                assert call_args.cbte_tipo == 'FB'
                assert call_args.doc_receptor_numero == 0
                assert call_args.condicion_iva_receptor == 'CONSUMIDOR_FINAL'

    def test_responsable_inscripto_mapea_a_fa(self):
        """Cliente Responsable Inscripto debe generar Factura A"""
        cliente = Cliente.objects.create(
            nombre='Empresa Test SA',
            tipo_documento='CUIT',
            numero_documento='30000000007',
            condicion_iva='RESPONSABLE_INSCRIPTO',
        )
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=cliente,
            numero=1,
            tipo_comprobante='FA',
            estado='BORRADOR',
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.producto,
            cantidad=Decimal('1'),
            precio_unitario=self.producto.precio_unitario,
            subtotal=Decimal('1000.00'),
            total=Decimal('1210.00'),
        )

        with patch('app.facturacion.arca_client.wsfev1.fe_comp_ultimo_autorizado', return_value=42):
            with patch('app.facturacion.arca_client.wsfev1.fe_cae_solicitar') as mock_cae:
                mock_cae.return_value = {
                    'cae': '12345678901234',
                    'cae_vencimiento': '20260710',
                    'cbte_numero': 43,
                    'resultado': 'A',
                }

                comp = facturar_venta(venta)

                call_args = mock_cae.call_args[0][0]
                assert call_args.cbte_tipo == 'FA'
                assert call_args.doc_receptor_numero == 30000000007

    def test_monotributista_mapea_a_fb(self):
        """Cliente Monotributista debe generar Factura B"""
        cliente = Cliente.objects.create(
            nombre='Monotributista Test',
            tipo_documento='CUIT',
            numero_documento='20000000000',
            condicion_iva='MONOTRIBUTISTA',
        )
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=cliente,
            numero=1,
            tipo_comprobante='FA',
            estado='BORRADOR',
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.producto,
            cantidad=Decimal('1'),
            precio_unitario=self.producto.precio_unitario,
            subtotal=Decimal('1000.00'),
            total=Decimal('1210.00'),
        )

        with patch('app.facturacion.arca_client.wsfev1.fe_comp_ultimo_autorizado', return_value=42):
            with patch('app.facturacion.arca_client.wsfev1.fe_cae_solicitar') as mock_cae:
                mock_cae.return_value = {
                    'cae': '12345678901234',
                    'cae_vencimiento': '20260710',
                    'cbte_numero': 43,
                    'resultado': 'A',
                }

                comp = facturar_venta(venta)

                call_args = mock_cae.call_args[0][0]
                assert call_args.cbte_tipo == 'FB'


class TestFacturacionMultipleIVA(TestCase):
    """Tests para manejo de múltiples alícuotas de IVA en un mismo comprobante"""

    def setUp(self):
        self.sucursal = Sucursal.objects.create(
            nombre='Casa Central',
            numero=1,
            direccion='Av. Principal 100',
            ciudad='CABA',
            provincia='Buenos Aires',
            codigo_postal='1000',
            activa=True,
        )
        self.prod_iva_105 = Producto.objects.create(
            nombre='Bife de chorizo',
            codigo='BIFE001',
            precio_unitario=Decimal('1000.00'),
            alicuota_iva=Decimal('10.5'),
        )
        self.prod_iva_21 = Producto.objects.create(
            nombre='Gaseosa',
            codigo='GASEOSA001',
            precio_unitario=Decimal('500.00'),
            alicuota_iva=Decimal('21'),
        )

    def test_multiples_alicuotas_separadas(self):
        """Comprobante con 2 alícuotas debe calcular IVA por separado"""
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=None,
            numero=1,
            tipo_comprobante='FA',
            estado='BORRADOR',
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.prod_iva_105,
            cantidad=Decimal('2'),
            precio_unitario=self.prod_iva_105.precio_unitario,
            subtotal=Decimal('2000.00'),
            total=Decimal('2210.00'),
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.prod_iva_21,
            cantidad=Decimal('1'),
            precio_unitario=self.prod_iva_21.precio_unitario,
            subtotal=Decimal('500.00'),
            total=Decimal('605.00'),
        )

        with patch('app.facturacion.arca_client.wsfev1.fe_comp_ultimo_autorizado', return_value=0):
            with patch('app.facturacion.arca_client.wsfev1.fe_cae_solicitar') as mock_cae:
                mock_cae.return_value = {
                    'cae': '12345678901234',
                    'cae_vencimiento': '20260710',
                    'cbte_numero': 1,
                    'resultado': 'A',
                }

                comp = facturar_venta(venta)

                call_args = mock_cae.call_args[0][0]
                # Verificar que haya 2 items
                assert len(call_args.items) == 2
                # Verificar que el IVA esté desglosado (iva_detallado debe tener 2 claves)
                assert len(call_args.iva_detallado) == 2


class TestFacturacionIdempotencia(TestCase):
    """Tests para idempotencia: segunda llamada NO debe pedir CAE a ARCA"""

    def setUp(self):
        self.sucursal = Sucursal.objects.create(
            nombre='Casa Central',
            numero=1,
            direccion='Av. Principal 100',
            ciudad='CABA',
            provincia='Buenos Aires',
            codigo_postal='1000',
            activa=True,
        )
        self.producto = Producto.objects.create(
            nombre='Producto Test',
            codigo='TEST001',
            precio_unitario=Decimal('1000.00'),
            alicuota_iva=Decimal('21'),
        )

    def test_segunda_facturacion_devuelve_mismo_comprobante(self):
        """Segunda llamada con AUTORIZADA debe retornar el Comprobante sin tocar ARCA"""
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=None,
            numero=1,
            tipo_comprobante='FA',
            estado='AUTORIZADA',  # Ya autorizada
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.producto,
            cantidad=Decimal('1'),
            precio_unitario=self.producto.precio_unitario,
            subtotal=Decimal('1000.00'),
            total=Decimal('1210.00'),
        )

        # Comprobante ya existe
        comp_original = Comprobante.objects.create(
            venta=venta,
            cbte_tipo='FB',
            punto_venta=1,
            numero=1,
            neto=Decimal('1000.00'),
            iva=Decimal('210.00'),
            total=Decimal('1210.00'),
            cae='12345678901234',
            cae_vencimiento=timezone.now().date() + timedelta(days=30),
        )

        # Segunda llamada con mock (no debe llamarse)
        with patch('app.facturacion.arca_client.wsfev1.fe_comp_ultimo_autorizado') as mock_ultimo:
            with patch('app.facturacion.arca_client.wsfev1.fe_cae_solicitar') as mock_cae:
                comp_resultado = facturar_venta(venta)

                # Debe retornar el original sin llamar a ARCA
                assert comp_resultado.pk == comp_original.pk
                assert mock_ultimo.call_count == 0
                assert mock_cae.call_count == 0


class TestFacturacionValidaciones(TestCase):
    """Tests para validaciones previas"""

    def setUp(self):
        self.sucursal = Sucursal.objects.create(
            nombre='Casa Central',
            numero=1,
            direccion='Av. Principal 100',
            ciudad='CABA',
            provincia='Buenos Aires',
            codigo_postal='1000',
            activa=True,
        )
        self.sucursal_inactiva = Sucursal.objects.create(
            nombre='Sucursal Cierre',
            numero=2,
            direccion='Calle X',
            ciudad='CABA',
            provincia='Buenos Aires',
            codigo_postal='1000',
            activa=False,
        )
        self.producto = Producto.objects.create(
            nombre='Producto Test',
            codigo='TEST001',
            precio_unitario=Decimal('1000.00'),
            alicuota_iva=Decimal('21'),
        )

    def test_venta_sin_items_falla(self):
        """Venta sin items debe levantar ValueError"""
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=None,
            numero=1,
            tipo_comprobante='FA',
            estado='BORRADOR',
        )

        with self.assertRaises(ValueError) as ctx:
            facturar_venta(venta)
        assert 'al menos un item' in str(ctx.exception)

    def test_sucursal_inactiva_falla(self):
        """Sucursal inactiva debe levantar ValueError"""
        venta = Venta.objects.create(
            sucursal=self.sucursal_inactiva,
            cliente=None,
            numero=1,
            tipo_comprobante='FA',
            estado='BORRADOR',
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.producto,
            cantidad=Decimal('1'),
            precio_unitario=self.producto.precio_unitario,
            subtotal=Decimal('1000.00'),
            total=Decimal('1210.00'),
        )

        with self.assertRaises(ValueError) as ctx:
            facturar_venta(venta)
        assert 'no está activa' in str(ctx.exception)

    def test_nota_credito_no_implementada(self):
        """Notas de Crédito/Débito no deben poder facturarse"""
        venta = Venta.objects.create(
            sucursal=self.sucursal,
            cliente=None,
            numero=1,
            tipo_comprobante='NC',
            estado='BORRADOR',
        )
        ItemVenta.objects.create(
            venta=venta,
            producto=self.producto,
            cantidad=Decimal('1'),
            precio_unitario=self.producto.precio_unitario,
            subtotal=Decimal('1000.00'),
            total=Decimal('1210.00'),
        )

        with self.assertRaises(ValueError) as ctx:
            facturar_venta(venta)
        assert 'no implementadas' in str(ctx.exception)
