from rest_framework import serializers
from .models import Sucursal, Cliente, Producto, Venta, ItemVenta, Comprobante, Pago


class SucursalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sucursal
        fields = '__all__'
        read_only_fields = ('creado_en', 'actualizado_en')


class ClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = '__all__'
        read_only_fields = ('creado_en', 'actualizado_en')


class ProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Producto
        fields = '__all__'
        read_only_fields = ('creado_en', 'actualizado_en')


class ItemVentaSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source='producto.nombre', read_only=True)

    class Meta:
        model = ItemVenta
        fields = '__all__'


class VentaSerializer(serializers.ModelSerializer):
    items = ItemVentaSerializer(many=True, read_only=True, source='items')
    cliente_nombre = serializers.CharField(source='cliente.nombre', read_only=True)
    sucursal_nombre = serializers.CharField(source='sucursal.nombre', read_only=True)

    class Meta:
        model = Venta
        fields = '__all__'
        read_only_fields = ('creado_en', 'actualizado_en', 'fecha')


class ComprobanteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Comprobante
        fields = '__all__'
        read_only_fields = ('creado_en',)


class PagoSerializer(serializers.ModelSerializer):
    venta_numero = serializers.CharField(source='venta.numero', read_only=True)

    class Meta:
        model = Pago
        fields = '__all__'
        read_only_fields = ('creado_en', 'actualizado_en', 'fecha')
