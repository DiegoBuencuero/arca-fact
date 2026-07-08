from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Sucursal, Cliente, Producto, Venta, ItemVenta, Comprobante, Pago
from .serializers import (
    SucursalSerializer, ClienteSerializer, ProductoSerializer,
    VentaSerializer, ItemVentaSerializer, ComprobanteSerializer, PagoSerializer
)
from .facturacion import facturar_venta
from .services.wsaa import ARCAError


class SucursalViewSet(viewsets.ModelViewSet):
    queryset = Sucursal.objects.all()
    serializer_class = SucursalSerializer
    filterset_fields = ['activa']


class ClienteViewSet(viewsets.ModelViewSet):
    queryset = Cliente.objects.all()
    serializer_class = ClienteSerializer
    filterset_fields = ['activo', 'tipo_documento']
    search_fields = ['nombre', 'numero_documento', 'email']


class ProductoViewSet(viewsets.ModelViewSet):
    queryset = Producto.objects.all()
    serializer_class = ProductoSerializer
    filterset_fields = ['activo', 'unidad']
    search_fields = ['nombre', 'codigo']


class VentaViewSet(viewsets.ModelViewSet):
    queryset = Venta.objects.all()
    serializer_class = VentaSerializer
    filterset_fields = ['estado', 'tipo_comprobante', 'sucursal', 'cliente']

    @action(detail=True, methods=['post'])
    def facturar(self, request, pk=None):
        """Emite comprobante fiscal contra ARCA"""
        venta = self.get_object()

        try:
            comprobante = facturar_venta(venta)
            venta.refresh_from_db()

            return Response({
                'venta_id': venta.id,
                'estado': venta.estado,
                'comprobante': {
                    'tipo': comprobante.cbte_tipo,
                    'numero_completo': f"{comprobante.punto_venta:05d}-{comprobante.numero:08d}",
                    'cae': comprobante.cae,
                    'cae_vencimiento': comprobante.cae_vencimiento.isoformat(),
                    'total': str(comprobante.total),
                }
            }, status=status.HTTP_200_OK)

        except ValueError as e:
            # Validación fallida
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except ARCAError as e:
            # ARCA rechazó o error de red/timeout
            venta.refresh_from_db()
            return Response(
                {'error': str(e), 'estado_venta': venta.estado},
                status=status.HTTP_502_BAD_GATEWAY
            )

    @action(detail=True, methods=['post'])
    def autorizar(self, request, pk=None):
        venta = self.get_object()
        if venta.estado != 'PENDIENTE_CAE':
            return Response(
                {'error': 'La venta debe estar en estado PENDIENTE_CAE'},
                status=status.HTTP_400_BAD_REQUEST
            )
        venta.estado = 'AUTORIZADA'
        venta.save()
        return Response(VentaSerializer(venta).data)

    @action(detail=True, methods=['post'])
    def anular(self, request, pk=None):
        venta = self.get_object()
        venta.estado = 'ANULADA'
        venta.save()
        return Response(VentaSerializer(venta).data)


class ItemVentaViewSet(viewsets.ModelViewSet):
    queryset = ItemVenta.objects.all()
    serializer_class = ItemVentaSerializer
    filterset_fields = ['venta', 'producto']


class ComprobanteViewSet(viewsets.ModelViewSet):
    queryset = Comprobante.objects.all()
    serializer_class = ComprobanteSerializer
    filterset_fields = ['venta', 'cae']


class PagoViewSet(viewsets.ModelViewSet):
    queryset = Pago.objects.all()
    serializer_class = PagoSerializer
    filterset_fields = ['venta', 'metodo', 'estado']
