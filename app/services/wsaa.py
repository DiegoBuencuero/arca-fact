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
import subprocess
import tempfile
import re

from zeep import Client
from zeep.transports import Transport
from requests import Session
import ssl


class ARCAError(Exception):
    """Excepción base para errores de ARCA"""
    pass


class TA:
    """Token de Acceso con datos relevantes"""

    def __init__(self, token: str, sign: str, expiration: datetime):
        self.token = token
        self.sign = sign
        self.expiration = expiration

        now = datetime.now(tz=expiration.tzinfo) if expiration.tzinfo else datetime.now()
        self.is_valid = expiration > now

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

    def _clean(self, s: Optional[str]) -> Optional[str]:
        """Elimina caracteres de control y whitespace de bordes"""
        if s is None:
            return None
        return re.sub(r'[\x00-\x1F\x7F]', '', s).strip()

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
        """Firma el TRA con CMS/PKCS#7 usando openssl smime"""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)

            xml_file = tmpdir / 'tra.xml'
            xml_file.write_text(tra_xml)

            signed_file = tmpdir / 'tra.p7s'

            cmd = [
                'openssl', 'smime',
                '-sign',
                '-signer', str(self.cert_path),
                '-inkey', str(self.key_path),
                '-outform', 'DER',
                '-md', 'sha1',
                '-nodetach',
                '-in', str(xml_file),
                '-out', str(signed_file),
            ]

            try:
                subprocess.run(cmd, check=True, capture_output=True)
            except subprocess.CalledProcessError as e:
                raise ARCAError(f'Error al firmar TRA con openssl: {e.stderr.decode()}')

            signed_der = signed_file.read_bytes()
            return base64.b64encode(signed_der).decode()

    def _get_ta_cache_path(self, service: str) -> Path:
        """Ruta del archivo de cache del TA por servicio"""
        return self.ta_cache_dir / f'ta_{service}.json'

    def _load_ta_from_cache(self, service: str) -> Optional[TA]:
        """Carga el TA del cache si existe y es válido (con margen de 10 min)"""
        cache_path = self._get_ta_cache_path(service)

        if not cache_path.exists():
            return None

        try:
            data = json.loads(cache_path.read_text())
            ta = TA.from_dict(data)

            now = datetime.now(tz=ta.expiration.tzinfo) if ta.expiration.tzinfo else datetime.now()

            margen = timedelta(minutes=10)
            if ta.expiration - now > margen:
                return ta
        except (json.JSONDecodeError, KeyError, ValueError):
            pass

        return None

    def _save_ta_to_cache(self, service: str, ta: TA) -> None:
        """Guarda el TA en cache"""
        cache_path = self._get_ta_cache_path(service)
        cache_path.write_text(json.dumps(ta.to_dict(), indent=2))

    def _get_zeep_client(self) -> Client:
        """Configura zeep con mTLS usando los certificados"""
        session = Session()

        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = True
        ssl_context.verify_mode = ssl.CERT_REQUIRED

        session.cert = (str(self.cert_path), str(self.key_path))
        session.verify = True

        transport = Transport(session=session)

        return Client(wsdl=f'{self.wsaa_url}?WSDL', transport=transport)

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
            client = self._get_zeep_client()
            response = client.service.loginCms(signed_tra)
        except Exception as e:
            error_msg = str(e)

            if "El CEE ya posee un TA valido" in error_msg:
                raise ARCAError(
                    f'WSAA: TA vigente en el servidor. '
                    f'Espera 12 horas o usa otro CUIT/computador. '
                    f'Detalles: {error_msg}'
                )

            raise ARCAError(f'WSAA fallo al autenticar: {error_msg}')

        try:
            root = ET.fromstring(str(response))
        except ET.ParseError as e:
            raise ARCAError(f'Error al parsear respuesta XML de WSAA: {str(e)}')

        token = self._clean(root.findtext('.//token'))
        sign = self._clean(root.findtext('.//sign'))
        expiration_str = self._clean(root.findtext('.//expirationTime'))
        generado = self._clean(root.findtext('.//generationTime'))

        if not all([token, sign, expiration_str]):
            raise ARCAError(
                'Respuesta de WSAA incompleta: falta token, sign o expirationTime'
            )

        try:
            expiration = datetime.fromisoformat(
                expiration_str.replace('Z', '+00:00')
            )
        except (ValueError, AttributeError) as e:
            raise ARCAError(f'Error al parsear fecha de expiración: {str(e)}')

        ta = TA(
            token=token,
            sign=sign,
            expiration=expiration,
        )

        self._save_ta_to_cache(service, ta)

        return ta
