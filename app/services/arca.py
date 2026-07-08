"""
Fachada Django-aware para servicios ARCA.
Lee configuración de settings.ARCA y proporciona acceso centralizado.
"""

from django.conf import settings
from .wsaa import WSAA
from .wsfev1 import WSFEv1


class ARCAClient:
    """Cliente único para todos los servicios ARCA"""

    def __init__(self):
        config = settings.ARCA
        self.wsaa = WSAA(
            cert_path=config['CERT_PATH'],
            key_path=config['KEY_PATH'],
            cuit=config['CUIT'],
            produccion=config['PRODUCCION'],
            ta_cache_dir=config['TA_CACHE_DIR'],
        )
        self.wsfev1 = WSFEv1(self.wsaa)

    def get_ta(self, service: str = 'wsfe'):
        """Obtiene Token de Acceso para un servicio"""
        return self.wsaa.get_ta(service)


arca_client = ARCAClient()
