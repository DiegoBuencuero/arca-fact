"""
WSAA - Web Service de Autenticación y Autorización de ARCA.
Genera TRA, lo firma CMS, obtiene TA (token válido 12 hs).
"""

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
import base64

from zeep import Client
from zeep.wsdl import wsdl

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.backends import default_backend
from cryptography import x509
from cryptography.x509.oid import NameOID
import OpenSSL.crypto as crypto


class ARCAError(Exception):
    """Excepción base para errores de ARCA"""
    pass


class TA:
    """Token de Acceso con datos relevantes"""

    def __init__(self, token: str, sign: str, expiration: datetime):
        self.token = token
        self.sign = sign
        self.expiration = expiration
        self.is_valid = expiration > datetime.now()

    def to_dict(self) -> dict:
        return {
            'token': self.token,
            'sign': self.sign,
            'expiration': self.expiration.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'TA':
        return cls(
            token=data['token'],
            sign=data['sign'],
            expiration=datetime.fromisoformat(data['expiration']),
        )


class WSAA:
    """Cliente WSAA de ARCA"""

    WSAA_HOMO = 'https://wsaahomo.afip.gov.ar/ws/services/LoginCms'
    WSAA_PROD = 'https://wsaa.afip.gov.ar/ws/services/LoginCms'

    def __init__(
        self,
        cert_path: str,
        key_path: str,
        cuit: int,
        produccion: bool = False,
        ta_cache_dir: str = 'secrets',
    ):
        self.cert_path = Path(cert_path)
        self.key_path = Path(key_path)
        self.cuit = cuit
        self.produccion = produccion
        self.ta_cache_dir = Path(ta_cache_dir)
        self.wsaa_url = self.WSAA_PROD if produccion else self.WSAA_HOMO
        self.ta_cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_tra_xml(self, service: str) -> str:
        """Genera XML del TRA (Ticket Requerimiento Acceso)"""
        now = datetime.now()
        expiration = now + timedelta(hours=12)

        tra = ET.Element('loginTicketRequest')
        tra.set('version', '1.0')

        header = ET.SubElement(tra, 'header')
        ET.SubElement(header, 'uniqueId').text = str(int(now.timestamp()))
        ET.SubElement(header, 'generationTime').text = now.isoformat()
        ET.SubElement(header, 'expirationTime').text = expiration.isoformat()

        service_elem = ET.SubElement(tra, 'service')
        service_elem.text = service

        return ET.tostring(tra, encoding='unicode')

    def _sign_tra(self, tra_xml: str) -> str:
        """Firma el TRA con CMS/PKCS#7"""
        cert_data = self.cert_path.read_bytes()
        key_data = self.key_path.read_bytes()

        cert = crypto.load_certificate(crypto.FILETYPE_PEM, cert_data)
        key = crypto.load_privatekey(crypto.FILETYPE_PEM, key_data)

        signed = crypto.sign(key, tra_xml.encode(), 'sha256')
        signed_cms = crypto.dump_certificate(crypto.FILETYPE_PEM, cert) + signed

        return base64.b64encode(signed_cms).decode()

    def _get_ta_cache_path(self, service: str) -> Path:
        """Ruta del archivo de cache del TA por servicio"""
        return self.ta_cache_dir / f'ta_{service}.json'

    def _load_ta_from_cache(self, service: str) -> Optional[TA]:
        """Carga el TA del cache si existe y es válido"""
        cache_path = self._get_ta_cache_path(service)

        if not cache_path.exists():
            return None

        try:
            data = json.loads(cache_path.read_text())
            ta = TA.from_dict(data)
            if ta.is_valid:
                return ta
        except (json.JSONDecodeError, KeyError, ValueError):
            pass

        return None

    def _save_ta_to_cache(self, service: str, ta: TA) -> None:
        """Guarda el TA en cache"""
        cache_path = self._get_ta_cache_path(service)
        cache_path.write_text(json.dumps(ta.to_dict(), indent=2))

    def get_ta(self, service: str = 'wsfe') -> TA:
        """
        Obtiene Token de Acceso válido para un servicio.
        Cachea por ~12 hs; si ya existe y es válido, lo devuelve del cache.

        Args:
            service: nombre del servicio ('wsfe', 'ws_sr_padron_a5', etc.)

        Returns:
            TA con token y sign

        Raises:
            ARCAError si la autenticación falla
        """
        cached_ta = self._load_ta_from_cache(service)
        if cached_ta:
            return cached_ta

        tra_xml = self._get_tra_xml(service)
        signed_tra = self._sign_tra(tra_xml)

        try:
            client = Client(wsdl=f'{self.wsaa_url}?WSDL')
            response = client.service.loginCms(signed_tra)
        except Exception as e:
            raise ARCAError(f'WSAA fallo al autenticar: {str(e)}')

        ta = TA(
            token=response['credentials']['token'],
            sign=response['credentials']['sign'],
            expiration=datetime.fromisoformat(
                response['credentials']['expirationTime'].replace('Z', '+00:00')
            ),
        )

        self._save_ta_to_cache(service, ta)

        return ta
