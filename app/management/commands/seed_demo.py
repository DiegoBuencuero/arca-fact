"""
Management command: python manage.py seed_demo
Crea datos semilla para pruebas de Fase 2 (facturación).
"""

from decimal import Decimal
from django.core.management.base import BaseCommand
from app.models import Sucursal, Cliente, Producto


class Command(BaseCommand):
    help = 'Crea datos semilla: sucursal, clientes, productos'

    def handle(self, *args, **options):
        # 1. Sucursal
        sucursal, created = Sucursal.objects.get_or_create(
            numero=1,
            defaults={
                'nombre': 'Casa Central',
                'direccion': 'Av. Corrientes 1234',
                'ciudad': 'CABA',
                'provincia': 'Buenos Aires',
                'codigo_postal': '1043',
                'telefono': '(011) 4000-0000',
                'email': 'ventas@empresa.com.ar',
                'activa': True,
            }
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f'✓ Sucursal creada: {sucursal}'))
        else:
            self.stdout.write(self.style.WARNING(f'✓ Sucursal existente: {sucursal}'))

        # 2. Cliente: Frigorífico Test SA (Responsable Inscripto)
        cliente_ri, created = Cliente.objects.get_or_create(
            tipo_documento='CUIT',
            numero_documento='30000000007',
            defaults={
                'nombre': 'Frigorífico Test SA',
                'condicion_iva': 'RESPONSABLE_INSCRIPTO',
                'email': 'contacto@frigorificotest.com.ar',
                'telefono': '(011) 4000-1111',
                'direccion': 'Ruta 9 Km 50',
                'ciudad': 'Luján',
                'provincia': 'Buenos Aires',
                'codigo_postal': '6700',
                'activo': True,
            }
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f'✓ Cliente RI creado: {cliente_ri}'))
        else:
            self.stdout.write(self.style.WARNING(f'✓ Cliente RI existente: {cliente_ri}'))

        # 3. Productos
        productos_data = [
            {
                'codigo': 'BIFE001',
                'nombre': 'Bife de chorizo x kg',
                'descripcion': 'Bife de chorizo premium, pieza de 800g a 1.2kg',
                'unidad': 'KG',
                'precio_unitario': Decimal('12000.00'),
                'alicuota_iva': Decimal('10.5'),
            },
            {
                'codigo': 'VACIO001',
                'nombre': 'Vacío x kg',
                'descripcion': 'Vacío de res, corte tradicional',
                'unidad': 'KG',
                'precio_unitario': Decimal('10500.00'),
                'alicuota_iva': Decimal('10.5'),
            },
            {
                'codigo': 'CHORIZO001',
                'nombre': 'Chorizo casero x kg',
                'descripcion': 'Chorizo artesanal de la casa',
                'unidad': 'KG',
                'precio_unitario': Decimal('6800.00'),
                'alicuota_iva': Decimal('10.5'),
            },
            {
                'codigo': 'GASEOSA001',
                'nombre': 'Gaseosa 1.5L',
                'descripcion': 'Gaseosa cola de marca, botella 1.5L',
                'unidad': 'U',
                'precio_unitario': Decimal('2500.00'),
                'alicuota_iva': Decimal('21'),
            },
        ]

        for prod_data in productos_data:
            prod, created = Producto.objects.get_or_create(
                codigo=prod_data['codigo'],
                defaults=prod_data,
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f'✓ Producto creado: {prod}'))
            else:
                self.stdout.write(self.style.WARNING(f'✓ Producto existente: {prod}'))

        self.stdout.write(self.style.SUCCESS('\n✓ Datos semilla completados'))
