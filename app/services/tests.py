"""
Tests para servicios ARCA
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import json

from .codigos import CBTE_TIPO, DOC_TIPO, CONDICION_IVA_RECEPTOR, IVA_ALICUOTA
from .wsaa import WSAA, TA, ARCAError
from .wsfev1 import Comprobante, ItemComprobante, WSFEv1


class TestTA:
    """Tests para Token de Acceso"""

    def test_ta_valido(self):
        future = datetime.now() + timedelta(hours=1)
        ta = TA(token='TEST_TOKEN', sign='TEST_SIGN', expiration=future)
        assert ta.is_valid is True
        assert ta.token == 'TEST_TOKEN'

    def test_ta_expirado(self):
        past = datetime.now() - timedelta(hours=1)
        ta = TA(token='TEST_TOKEN', sign='TEST_SIGN', expiration=past)
        assert ta.is_valid is False

    def test_ta_to_dict(self):
        future = datetime.now() + timedelta(hours=1)
        ta = TA(token='TEST_TOKEN', sign='TEST_SIGN', expiration=future)
        data = ta.to_dict()
        assert data['token'] == 'TEST_TOKEN'
        assert data['sign'] == 'TEST_SIGN'
        assert 'expiration' in data

    def test_ta_from_dict(self):
        future = datetime.now() + timedelta(hours=1)
        ta1 = TA(token='TEST_TOKEN', sign='TEST_SIGN', expiration=future)
        data = ta1.to_dict()
        ta2 = TA.from_dict(data)
        assert ta2.token == ta1.token
        assert ta2.sign == ta1.sign


class TestWSAA:
    """Tests para autenticación WSAA"""

    @pytest.fixture
    def wsaa(self, tmp_path):
        """Crea instancia de WSAA con rutas de test"""
        cert_path = tmp_path / 'cert.pem'
        key_path = tmp_path / 'key.pem'

        cert_path.write_text('DUMMY_CERT')
        key_path.write_text('DUMMY_KEY')

        return WSAA(
            cert_path=str(cert_path),
            key_path=str(key_path),
            cuit=20282196329,
            produccion=False,
            ta_cache_dir=str(tmp_path),
        )

    def test_wsaa_urls(self):
        """Verifica que las URLs sean correctas por entorno"""
        wsaa_homo = WSAA(
            cert_path='dummy.pem',
            key_path='dummy.pem',
            cuit=20282196329,
            produccion=False,
        )
        assert 'wsaahomo' in wsaa_homo.wsaa_url

        wsaa_prod = WSAA(
            cert_path='dummy.pem',
            key_path='dummy.pem',
            cuit=20282196329,
            produccion=True,
        )
        assert 'wsaa.afip' in wsaa_prod.wsaa_url

    def test_tra_xml_generation(self, wsaa):
        """Verifica que el TRA XML se genera correctamente"""
        tra_xml = wsaa._get_tra_xml('wsfe')

        assert 'loginTicketRequest' in tra_xml
        assert 'wsfe' in tra_xml
        assert 'header' in tra_xml
        assert 'uniqueId' in tra_xml

    def test_ta_cache_path(self, wsaa):
        """Verifica que la ruta de cache es correcta por servicio"""
        cache_path = wsaa._get_ta_cache_path('wsfe')
        assert 'ta_wsfe.json' in str(cache_path)

        cache_path_a5 = wsaa._get_ta_cache_path('ws_sr_padron_a5')
        assert 'ta_ws_sr_padron_a5.json' in str(cache_path_a5)

    def test_ta_cache_save_and_load(self, wsaa):
        """Verifica que el TA se cachea y se carga correctamente"""
        future = datetime.now() + timedelta(hours=1)
        ta_orig = TA(token='TEST_TOKEN', sign='TEST_SIGN', expiration=future)

        wsaa._save_ta_to_cache('wsfe', ta_orig)

        ta_loaded = wsaa._load_ta_from_cache('wsfe')
        assert ta_loaded is not None
        assert ta_loaded.token == 'TEST_TOKEN'
        assert ta_loaded.sign == 'TEST_SIGN'

    def test_ta_cache_expired_not_loaded(self, wsaa):
        """Verifica que el TA expirado no se carga del cache"""
        past = datetime.now() - timedelta(hours=1)
        ta_expired = TA(token='TEST_TOKEN', sign='TEST_SIGN', expiration=past)

        wsaa._save_ta_to_cache('wsfe', ta_expired)

        ta_loaded = wsaa._load_ta_from_cache('wsfe')
        assert ta_loaded is None


class TestItemComprobante:
    """Tests para líneas de comprobante"""

    def test_item_comprobante_cálculos(self):
        """Verifica que los cálculos de IVA en items sean correctos"""
        item = ItemComprobante(
            codigo='001',
            descripcion='Producto Test',
            cantidad=Decimal('10'),
            precio_unitario=Decimal('100.00'),
            alicuota_iva_id=5,  # 21%
        )

        assert item.subtotal == Decimal('1000.00')
        assert item.iva_pct == Decimal('21')
        assert item.iva_monto == Decimal('210.00')
        assert item.total == Decimal('1210.00')

    def test_item_sin_iva(self):
        """Verifica item sin IVA (0%)"""
        item = ItemComprobante(
            codigo='002',
            descripcion='Exento',
            cantidad=Decimal('5'),
            precio_unitario=Decimal('200.00'),
            alicuota_iva_id=3,  # 0%
        )

        assert item.iva_pct == Decimal('0')
        assert item.iva_monto == Decimal('0.00')
        assert item.total == Decimal('1000.00')


class TestComprobante:
    """Tests para validación de comprobantes"""

    def test_comprobante_valido(self):
        """Crea un comprobante válido"""
        item = ItemComprobante(
            codigo='001',
            descripcion='Producto',
            cantidad=Decimal('1'),
            precio_unitario=Decimal('100.00'),
            alicuota_iva_id=5,
        )

        comp = Comprobante(
            cbte_tipo='FA',
            punto_venta=1,
            cbte_numero=1,
            doc_receptor_tipo='CUIT',
            doc_receptor_numero=20999999991,
            condicion_iva_receptor='RESPONSABLE_INSCRIPTO',
            fecha='20260708',
            items=[item],
        )

        assert comp.cbte_tipo == 'FA'
        assert comp.total == Decimal('121.00')

    def test_comprobante_sin_items(self):
        """Comprobante sin items debe fallar"""
        with pytest.raises(ValueError):
            Comprobante(
                cbte_tipo='FA',
                punto_venta=1,
                cbte_numero=1,
                doc_receptor_tipo='CUIT',
                doc_receptor_numero=20999999991,
                condicion_iva_receptor='RESPONSABLE_INSCRIPTO',
                fecha='20260708',
                items=[],
            )

    def test_comprobante_tipo_invalido(self):
        """Tipo de comprobante inválido debe fallar"""
        with pytest.raises(ValueError):
            Comprobante(
                cbte_tipo='XX',
                punto_venta=1,
                cbte_numero=1,
                doc_receptor_tipo='CUIT',
                doc_receptor_numero=20999999991,
                condicion_iva_receptor='RESPONSABLE_INSCRIPTO',
                fecha='20260708',
                items=[
                    ItemComprobante(
                        codigo='001',
                        descripcion='Test',
                        cantidad=Decimal('1'),
                        precio_unitario=Decimal('100'),
                        alicuota_iva_id=5,
                    )
                ],
            )

    def test_comprobante_totales(self):
        """Verifica cálculo de totales con múltiples alícuotas"""
        items = [
            ItemComprobante(
                codigo='001',
                descripcion='Producto 21%',
                cantidad=Decimal('2'),
                precio_unitario=Decimal('100.00'),
                alicuota_iva_id=5,  # 21%
            ),
            ItemComprobante(
                codigo='002',
                descripcion='Producto 10.5%',
                cantidad=Decimal('1'),
                precio_unitario=Decimal('200.00'),
                alicuota_iva_id=4,  # 10.5%
            ),
        ]

        comp = Comprobante(
            cbte_tipo='FA',
            punto_venta=1,
            cbte_numero=1,
            doc_receptor_tipo='CUIT',
            doc_receptor_numero=20999999991,
            condicion_iva_receptor='RESPONSABLE_INSCRIPTO',
            fecha='20260708',
            items=items,
        )

        assert comp.subtotal == Decimal('400.00')
        assert comp.iva_detallado[5] == Decimal('42.00')  # 21% sobre 200
        assert comp.iva_detallado[4] == Decimal('21.00')  # 10.5% sobre 200
        assert comp.iva_total == Decimal('63.00')
        assert comp.total == Decimal('463.00')


class TestWSFEv1:
    """Tests para facturación WSFEv1"""

    @pytest.fixture
    def mock_wsaa(self):
        """Mock de WSAA"""
        wsaa = Mock(spec=WSAA)
        wsaa.cuit = 20282196329
        wsaa.produccion = False

        ta = TA(
            token='TEST_TOKEN',
            sign='TEST_SIGN',
            expiration=datetime.now() + timedelta(hours=1),
        )
        wsaa.get_ta.return_value = ta

        return wsaa

    @pytest.fixture
    def wsfev1(self, mock_wsaa):
        """Instancia de WSFEv1 con WSAA mockeado"""
        return WSFEv1(mock_wsaa)

    def test_wsfev1_urls(self, mock_wsaa):
        """Verifica URLs por entorno"""
        wsfev1_homo = WSFEv1(mock_wsaa)
        assert 'wswhomo' in wsfev1_homo.wsfev1_url

        mock_wsaa.produccion = True
        wsfev1_prod = WSFEv1(mock_wsaa)
        assert 'servicios1.afip.gov.ar' in wsfev1_prod.wsfev1_url

    def test_get_auth(self, wsfev1, mock_wsaa):
        """Verifica que get_auth retorna las credenciales correctas"""
        auth = wsfev1._get_auth()

        assert auth['Token'] == 'TEST_TOKEN'
        assert auth['Sign'] == 'TEST_SIGN'
        assert auth['Cuit'] == 20282196329
        mock_wsaa.get_ta.assert_called_once_with('wsfe')
