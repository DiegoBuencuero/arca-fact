from django.contrib import admin
from .models import Sucursal, Cliente, Producto, Venta, ItemVenta, Comprobante, Pago


@admin.register(Sucursal)
class SucursalAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'numero', 'ciudad', 'activa')
    list_filter = ('activa', 'provincia')
    search_fields = ('nombre', 'numero')


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo_documento', 'numero_documento', 'email', 'activo')
    list_filter = ('tipo_documento', 'activo')
    search_fields = ('nombre', 'numero_documento', 'email')


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'codigo', 'precio_unitario', 'unidad', 'activo')
    list_filter = ('unidad', 'activo')
    search_fields = ('nombre', 'codigo')


class ItemVentaInline(admin.TabularInline):
    model = ItemVenta
    extra = 0


@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    list_display = ('numero', 'cliente', 'sucursal', 'fecha', 'total', 'estado')
    list_filter = ('estado', 'tipo_comprobante', 'sucursal', 'fecha')
    search_fields = ('numero', 'cliente__nombre', 'cae')
    inlines = [ItemVentaInline]
    readonly_fields = ('creado_en', 'actualizado_en')


@admin.register(Comprobante)
class ComprobanteAdmin(admin.ModelAdmin):
    list_display = ('cae', 'venta', 'cae_vencimiento')
    list_filter = ('cae_vencimiento',)
    search_fields = ('cae',)
    readonly_fields = ('creado_en',)


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ('id', 'venta', 'metodo', 'monto', 'estado', 'fecha')
    list_filter = ('metodo', 'estado', 'fecha')
    search_fields = ('venta__numero',)
    readonly_fields = ('creado_en', 'actualizado_en')
