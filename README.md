# ARCA Fact - Sistema de Facturación

Sistema de facturación Django integrado con ARCA (Autoridad de Recaudación de Ingresos Computarizados de Argentina).

## Requisitos

- Python 3.12+
- pipenv

## Instalación

1. Clonar el repositorio:
```bash
cd arca-fact
```

2. Instalar dependencias con pipenv:
```bash
pipenv install
```

3. Activar el entorno virtual:
```bash
pipenv shell
```

4. Copiar `.env.example` a `.env` y configurar:
```bash
cp .env.example .env
```

5. Ejecutar migraciones:
```bash
python manage.py migrate
```

6. Crear un superusuario:
```bash
python manage.py createsuperuser
```

7. Ejecutar el servidor de desarrollo:
```bash
python manage.py runserver
```

Acceder a:
- Admin: http://localhost:8000/admin/
- API: http://localhost:8000/api/

## Estructura del Proyecto

```
arca-fact/
├── core/                   # Configuración de Django
│   ├── settings.py        
│   ├── urls.py            
│   ├── wsgi.py            
│   └── asgi.py            
├── app/                   # Aplicación principal
│   ├── models.py          # Modelos: Sucursal, Cliente, Producto, Venta, etc.
│   ├── views.py           # ViewSets REST
│   ├── serializers.py     # Serializadores DRF
│   ├── urls.py            
│   └── admin.py           
├── manage.py
├── Pipfile                # Dependencias de pipenv
├── .env.example
└── README.md
```

## Modelos Principales

- **Sucursal**: Puntos de venta
- **Cliente**: Datos de clientes
- **Producto**: Catálogo de productos/servicios
- **Venta**: Comprobantes de venta
- **ItemVenta**: Líneas de detalle en ventas
- **Comprobante**: Datos del CAE y QR
- **Pago**: Registro de pagos

## Endpoints API

- `GET|POST /api/sucursales/`
- `GET|POST /api/clientes/`
- `GET|POST /api/productos/`
- `GET|POST /api/ventas/`
- `GET|POST /api/items/`
- `GET|POST /api/comprobantes/`
- `GET|POST /api/pagos/`

## Próximos Pasos

- Implementar servicios ARCA (WSAA, WSFEV1)
- Integración QR (RG 4892)
- Autenticación y autorización
- Tests unitarios e integración
