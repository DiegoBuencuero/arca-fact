"""
Fachada Django-aware para servicios ARCA.
Lee configuración de settings.ARCA y proporciona acceso centralizado.
"""

from django.conf import settings
from .wsaa import WSAA
from .wsfev1 import WSFEv1


class ARCAClient:
    """Cliente único para todos los servicios ARCA (singleton con lazy init)"""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            config = settings.ARCA
            cls._instance.wsaa = WSAA(
                cert_path=config['CERT_PATH'],
                key_path=config['KEY_PATH'],
                cuit=config['CUIT'],
                produccion=config['PRODUCCION'],
                ta_cache_dir=config['TA_CACHE_DIR'],
            )
            cls._instance.wsfev1 = WSFEv1(cls._instance.wsaa)
        return cls._instance

    def get_ta(self, service: str = 'wsfe'):
        """Obtiene Token de Acceso para un servicio"""
        return self.wsaa.get_ta(service)


def get_arca() -> ARCAClient:
    """Factory function: obtiene la instancia singleton de ARCAClient (lazy init)"""
    return ARCAClient()


# Alias para compatibilidad con código existente
arca_client = ARCAClient()
