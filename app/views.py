from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Sucursal, Cliente, Producto, Venta, ItemVenta, Comprobante, Pago
from .serializers import (
    SucursalSerializer, ClienteSerializer, ProductoSerializer,
    VentaSerializer, ItemVentaSerializer, ComprobanteSerializer, PagoSerializer
)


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
