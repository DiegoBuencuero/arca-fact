from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'sucursales', views.SucursalViewSet)
router.register(r'clientes', views.ClienteViewSet)
router.register(r'productos', views.ProductoViewSet)
router.register(r'ventas', views.VentaViewSet)
router.register(r'items', views.ItemVentaViewSet)
router.register(r'comprobantes', views.ComprobanteViewSet)
router.register(r'pagos', views.PagoViewSet)

urlpatterns = [
    path('', include(router.urls)),
]
