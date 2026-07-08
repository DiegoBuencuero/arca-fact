"""
WSFEv1 - Web Service de Facturación Electrónica v1 de ARCA.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Dict
from zeep import Client

from .codigos import (
    CBTE_TIPO, DOC_TIPO, IVA_ALICUOTA,
    CONDICION_IVA_RECEPTOR, PORCENTAJE_IVA
)
from .wsaa import WSAA, ARCAError


@dataclass
class ItemComprobante:
    """Línea de detalle de un comprobante"""
    codigo: str
    descripcion: str
    cantidad: Decimal
    precio_unitario: Decimal
    alicuota_iva_id: int  # ID del IVA (4=10.5%, 5=21%, etc.)

    @property
    def subtotal(self) -> Decimal:
        return self.cantidad * self.precio_unitario

    @property
    def iva_pct(self) -> Decimal:
        return Decimal(str(PORCENTAJE_IVA.get(self.alicuota_iva_id, 0)))

    @property
    def iva_monto(self) -> Decimal:
        return (self.subtotal * self.iva_pct / 100).quantize(Decimal('0.01'))

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.iva_monto


@dataclass
class Comprobante:
    """Estructura de un comprobante de venta para ARCA"""

    cbte_tipo: str              # 'FA', 'FB', 'FC', etc.
    punto_venta: int            # PV de ARCA (1-9999)
    cbte_numero: int            # Número del comprobante

    doc_receptor_tipo: str      # 'DNI', 'CUIT', etc.
    doc_receptor_numero: int    # CUIT/DNI del cliente
    condicion_iva_receptor: str # 'RESPONSABLE_INSCRIPTO', 'MONOTRIBUTISTA', etc.

    fecha: str                  # YYYYMMDD
    fecha_vencimiento: Optional[str] = None  # YYYYMMDD

    items: List[ItemComprobante] = field(default_factory=list)
    observaciones: Optional[str] = None

    moneda: str = 'ARS'         # 'ARS' o 'USD'
    ctz_moneda: Decimal = Decimal('1')  # cotización si no es ARS

    def __post_init__(self):
        """Valida el comprobante tras la inicialización"""
        self._validate()

    def _validate(self):
        """Validaciones básicas"""
        if self.cbte_tipo not in CBTE_TIPO:
            raise ValueError(f'Tipo de comprobante inválido: {self.cbte_tipo}')

        if self.doc_receptor_tipo not in DOC_TIPO:
            raise ValueError(f'Tipo de documento inválido: {self.doc_receptor_tipo}')

        if self.condicion_iva_receptor not in CONDICION_IVA_RECEPTOR:
            raise ValueError(f'Condición IVA inválida: {self.condicion_iva_receptor}')

        if not self.items:
            raise ValueError('El comprobante debe tener al menos un item')

    @property
    def subtotal(self) -> Decimal:
        """Subtotal sin IVA"""
        return sum(item.subtotal for item in self.items).quantize(Decimal('0.01'))

    @property
    def subtotal_por_alicuota(self) -> Dict[int, Decimal]:
        """Subtotal (neto) por alícuota"""
        subtotal_dict = {}
        for item in self.items:
            aid = item.alicuota_iva_id
            if aid not in subtotal_dict:
                subtotal_dict[aid] = Decimal('0')
            subtotal_dict[aid] += item.subtotal
        return subtotal_dict

    @property
    def iva_detallado(self) -> Dict[int, Decimal]:
        """Monto de IVA por alícuota"""
        iva_dict = {}
        for item in self.items:
            aid = item.alicuota_iva_id
            if aid not in iva_dict:
                iva_dict[aid] = Decimal('0')
            iva_dict[aid] += item.iva_monto
        return iva_dict

    @property
    def iva_total(self) -> Decimal:
        """Total de IVA"""
        return sum(self.iva_detallado.values()).quantize(Decimal('0.01'))

    @property
    def total(self) -> Decimal:
        """Total del comprobante"""
        return (self.subtotal + self.iva_total).quantize(Decimal('0.01'))


class WSFEv1:
    """Cliente WSFEv1 de ARCA"""

    WSFEV1_HOMO = 'https://wswhomo.afip.gov.ar/wsfev1/service.asmx'
    WSFEV1_PROD = 'https://servicios1.afip.gov.ar/wsfev1/service.asmx'

    def __init__(self, wsaa: WSAA):
        self.wsaa = wsaa
        self.wsfev1_url = self.WSFEV1_PROD if wsaa.produccion else self.WSFEV1_HOMO
        self._client = None

    @property
    def client(self) -> Client:
        """Lazy-load del cliente SOAP"""
        if self._client is None:
            self._client = Client(wsdl=f'{self.wsfev1_url}?WSDL')
        return self._client

    def _get_auth(self) -> dict:
        """Obtiene credenciales para autenticación en WSFEv1"""
        ta = self.wsaa.get_ta('wsfe')
        return {
            'Token': ta.token,
            'Sign': ta.sign,
            'Cuit': self.wsaa.cuit,
        }

    def fe_dummy(self) -> dict:
        """Test de conectividad"""
        try:
            response = self.client.service.FEDummy()
            return {
                'app_server': response['AppServer'],
                'db_server': response['DbServer'],
                'auth_server': response['AuthServer'],
            }
        except Exception as e:
            raise ARCAError(f'FEDummy falló: {str(e)}')

    def fe_param_get_tipos_cbte(self) -> dict:
        """Obtiene tipos de comprobantes permitidos"""
        try:
            auth = self._get_auth()
            response = self.client.service.FEParamGetTiposCbte(auth)

            if response['ResultGet']['Resultado'] != 'A':
                raise ARCAError(
                    f"Error en FEParamGetTiposCbte: {response['ResultGet']['Observaciones']}"
                )

            tipos = {}
            for cbte in response['ResultGet']['CbteTipo']:
                tipos[cbte['Codigo']] = cbte['Descripcion']

            return tipos
        except Exception as e:
            raise ARCAError(f'FEParamGetTiposCbte falló: {str(e)}')

    def fe_param_get_tipos_iva(self) -> dict:
        """Obtiene tipos de IVA permitidos"""
        try:
            auth = self._get_auth()
            response = self.client.service.FEParamGetTiposIva(auth)

            if response['ResultGet']['Resultado'] != 'A':
                raise ARCAError(
                    f"Error en FEParamGetTiposIva: {response['ResultGet']['Observaciones']}"
                )

            tipos = {}
            for iva in response['ResultGet']['IvaTipo']:
                tipos[iva['Id']] = {
                    'desc': iva['Desc'],
                    'valor': float(iva['Valor']),
                }

            return tipos
        except Exception as e:
            raise ARCAError(f'FEParamGetTiposIva falló: {str(e)}')

    def fe_comp_ultimo_autorizado(self, punto_venta: int, cbte_tipo: str) -> int:
        """Obtiene el número del último comprobante autorizado"""
        try:
            auth = self._get_auth()
            cbte_tipo_id = CBTE_TIPO[cbte_tipo]

            result = self.client.service.FECompUltimoAutorizado(
                Auth=auth,
                PtoVta=punto_venta,
                CbteTipo=cbte_tipo_id
            )

            if hasattr(result, 'Errors') and result.Errors:
                errs = [f"{e.Code}: {e.Msg}" for e in result.Errors.Err]
                raise ARCAError(f"FECompUltimoAutorizado: {'; '.join(errs)}")

            return result.CbteNro
        except ARCAError:
            raise
        except Exception as e:
            raise ARCAError(f'FECompUltimoAutorizado falló: {str(e)}')

    def fe_cae_solicitar(self, comprobante: Comprobante) -> dict:
        """Solicita CAE para un comprobante"""
        try:
            auth = self._get_auth()

            # Convertir fecha a formato YYYYMMDD si es necesario
            fecha_str = comprobante.fecha
            if '-' in fecha_str:
                fecha_str = fecha_str.replace('-', '')

            # Construir array de AlicIva
            ns = '{http://ar.gov.afip.dif.FEV1/}'
            AlicIva = self.client.get_type(f'{ns}AlicIva')
            ArrayOfAlicIva = self.client.get_type(f'{ns}ArrayOfAlicIva')

            iva_items = []
            # BaseImp debe ser el subtotal (neto) de CADA alícuota, redondeado a 2 decimales
            for aid in comprobante.iva_detallado.keys():
                base_imp = comprobante.subtotal_por_alicuota.get(aid, Decimal('0')).quantize(Decimal('0.01'))
                iva_monto = comprobante.iva_detallado[aid].quantize(Decimal('0.01'))
                iva_items.append(AlicIva(
                    Id=aid,
                    BaseImp=float(base_imp),
                    Importe=float(iva_monto),
                ))
            iva_array = ArrayOfAlicIva(iva_items) if iva_items else None

            # Construir FECAEDetRequest
            FECAEDetRequest = self.client.get_type(f'{ns}FECAEDetRequest')
            fe_det = FECAEDetRequest(
                Concepto=1,  # 1=Producto/Servicio
                DocTipo=DOC_TIPO[comprobante.doc_receptor_tipo],
                DocNro=comprobante.doc_receptor_numero,
                CbteDesde=comprobante.cbte_numero,
                CbteHasta=comprobante.cbte_numero,
                CbteFch=fecha_str,
                ImpTotal=float(comprobante.total),  # Subtotal + IVA
                ImpTotConc=0.0,  # Inafecto a IVA
                ImpNeto=float(comprobante.subtotal),  # Base imponible
                ImpOpEx=0.0,  # Operaciones exentas
                ImpTrib=0.0,  # Otros tributos (no IVA)
                ImpIVA=float(comprobante.iva_total),  # Solo IVA
                MonId='PES' if comprobante.moneda == 'ARS' else 'DOL',
                MonCotiz=float(comprobante.ctz_moneda),
                CondicionIVAReceptorId=CONDICION_IVA_RECEPTOR[comprobante.condicion_iva_receptor],
                Iva=iva_array,
            )

            # Construir array de detalles
            ArrayOfFECAEDetRequest = self.client.get_type(f'{ns}ArrayOfFECAEDetRequest')
            fe_det_array = ArrayOfFECAEDetRequest([fe_det])

            # Construir request completo
            request = {
                'Auth': auth,
                'FeCAEReq': {
                    'FeCabReq': {
                        'CantReg': 1,
                        'PtoVta': comprobante.punto_venta,
                        'CbteTipo': CBTE_TIPO[comprobante.cbte_tipo],
                    },
                    'FeDetReq': fe_det_array
                }
            }

            response = self.client.service.FECAESolicitar(**request)

            # La respuesta es un FECAEResponse con FeDetResp (array de FECAEDetResponse)
            if not response.FeDetResp or not response.FeDetResp.FECAEDetResponse:
                raise ARCAError("Respuesta vacía de FECAESolicitar")

            fe_result = response.FeDetResp.FECAEDetResponse[0]

            if fe_result.Resultado != 'A':
                obs_list = []
                if fe_result.Observaciones and fe_result.Observaciones.Obs:
                    obs_list = [f"{o.Code}: {o.Msg}" for o in fe_result.Observaciones.Obs]
                obs_str = '; '.join(obs_list) if obs_list else 'Unknown error'
                raise ARCAError(f"CAE rechazado: {obs_str}")

            return {
                'cae': fe_result.CAE,
                'cae_vencimiento': fe_result.CAEFchVto,
                'cbte_numero': fe_result.CbteHasta,
                'resultado': fe_result.Resultado,
            }
        except ARCAError:
            raise
        except Exception as e:
            raise ARCAError(f'FECAESolicitar falló: {str(e)}')

    def fe_comp_consultar(self, punto_venta: int, cbte_tipo: str, cbte_numero: int) -> dict:
        """Consulta el estado de un comprobante"""
        try:
            auth = self._get_auth()
            cbte_tipo_id = CBTE_TIPO[cbte_tipo]

            result = self.client.service.FECompConsultar(
                Auth=auth,
                PtoVta=punto_venta,
                CbteTipo=cbte_tipo_id,
                CbteNro=cbte_numero
            )

            if hasattr(result, 'Errors') and result.Errors:
                errs = [f"{e.Code}: {e.Msg}" for e in result.Errors.Err]
                raise ARCAError(f"FECompConsultar: {'; '.join(errs)}")

            comp = result.Comprobante
            return {
                'cbte_numero': comp.CbteNro,
                'estado': comp.Resultado,
                'cae': getattr(comp, 'CAE', ''),
                'cae_vencimiento': getattr(comp, 'CAEFchVto', ''),
            }
        except ARCAError:
            raise
        except Exception as e:
            raise ARCAError(f'FECompConsultar falló: {str(e)}')
