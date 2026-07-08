from django.db import models
from django.contrib.auth.models import User


class Sucursal(models.Model):
    nombre = models.CharField(max_length=255)
    numero = models.IntegerField(unique=True)
    direccion = models.CharField(max_length=255)
    ciudad = models.CharField(max_length=100)
    provincia = models.CharField(max_length=100)
    codigo_postal = models.CharField(max_length=10)
    telefono = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    activa = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Sucursales"
        ordering = ['numero']

    def __str__(self):
        return f"{self.nombre} ({self.numero})"


class Cliente(models.Model):
    TIPO_DOCUMENTO_CHOICES = [
        ('DNI', 'DNI'),
        ('CUIT', 'CUIT'),
        ('CUIL', 'CUIL'),
        ('OTRO', 'Otro'),
    ]

    nombre = models.CharField(max_length=255)
    tipo_documento = models.CharField(max_length=10, choices=TIPO_DOCUMENTO_CHOICES)
    numero_documento = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    direccion = models.CharField(max_length=255, blank=True)
    ciudad = models.CharField(max_length=100, blank=True)
    provincia = models.CharField(max_length=100, blank=True)
    codigo_postal = models.CharField(max_length=10, blank=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('tipo_documento', 'numero_documento')
        verbose_name_plural = "Clientes"
        ordering = ['nombre']

    def __str__(self):
        return f"{self.nombre} ({self.numero_documento})"


class Producto(models.Model):
    UNIDAD_CHOICES = [
        ('U', 'Unidad'),
        ('KG', 'Kilogramo'),
        ('LT', 'Litro'),
        ('M', 'Metro'),
        ('M2', 'Metro Cuadrado'),
    ]

    nombre = models.CharField(max_length=255)
    codigo = models.CharField(max_length=50, unique=True)
    descripcion = models.TextField(blank=True)
    unidad = models.CharField(max_length=10, choices=UNIDAD_CHOICES, default='U')
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Productos"
        ordering = ['codigo']

    def __str__(self):
        return self.nombre


class Venta(models.Model):
    TIPO_COMPROBANTE_CHOICES = [
        ('FA', 'Factura'),
        ('ND', 'Nota de Débito'),
        ('NC', 'Nota de Crédito'),
    ]

    ESTADO_CHOICES = [
        ('BORRADOR', 'Borrador'),
        ('PENDIENTE_CAE', 'Pendiente CAE'),
        ('AUTORIZADA', 'Autorizada'),
        ('CANCELADA', 'Cancelada'),
        ('ANULADA', 'Anulada'),
    ]

    sucursal = models.ForeignKey(Sucursal, on_delete=models.CASCADE, related_name='ventas')
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='ventas')
    numero = models.IntegerField()
    tipo_comprobante = models.CharField(max_length=2, choices=TIPO_COMPROBANTE_CHOICES)
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='BORRADOR')
    fecha = models.DateField(auto_now_add=True)
    fecha_vencimiento = models.DateField(null=True, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    impuestos = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cae = models.CharField(max_length=14, blank=True)
    cae_vencimiento = models.DateField(null=True, blank=True)
    observaciones = models.TextField(blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('sucursal', 'numero', 'tipo_comprobante')
        verbose_name_plural = "Ventas"
        ordering = ['-fecha']

    def __str__(self):
        return f"{self.get_tipo_comprobante_display()} {self.numero} - {self.cliente.nombre}"


class ItemVenta(models.Model):
    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name='items')
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    impuesto = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name_plural = "Items de Venta"

    def __str__(self):
        return f"{self.venta.numero} - {self.producto.nombre}"


class Comprobante(models.Model):
    venta = models.OneToOneField(Venta, on_delete=models.CASCADE, related_name='comprobante')
    cae = models.CharField(max_length=14)
    cae_vencimiento = models.DateField()
    qr_codigo = models.TextField()
    pdf_path = models.CharField(max_length=255, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Comprobante {self.cae}"


class Pago(models.Model):
    METODO_CHOICES = [
        ('EFECTIVO', 'Efectivo'),
        ('TARJETA_DEBITO', 'Tarjeta de Débito'),
        ('TARJETA_CREDITO', 'Tarjeta de Crédito'),
        ('TRANSFERENCIA', 'Transferencia'),
        ('CHEQUE', 'Cheque'),
    ]

    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('REALIZADO', 'Realizado'),
        ('RECHAZADO', 'Rechazado'),
    ]

    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name='pagos')
    metodo = models.CharField(max_length=20, choices=METODO_CHOICES)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    estado = models.CharField(max_length=15, choices=ESTADO_CHOICES, default='PENDIENTE')
    fecha = models.DateField(auto_now_add=True)
    referencia = models.CharField(max_length=255, blank=True)
    notas = models.TextField(blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Pago {self.id} - {self.venta.numero}"
