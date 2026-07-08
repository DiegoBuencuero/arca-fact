# ARCA Fact - Sistema de Facturación

Sistema de facturación Django integrado directamente con **ARCA** (Autoridad de Recaudación de Ingresos Computarizados de Argentina), sin intermediarios.

## Requisitos

- Python 3.12+
- pipenv
- Certificado + clave de homologación de ARCA (para testing)

## Instalación Rápida

```bash
cd arca-fact
pipenv install --dev
pipenv shell
python manage.py migrate
```

## Configuración ARCA

### 1. Obtener Certificado de Homologación

1. Ir a https://www.afip.gob.ar/wsfe/
2. Crear un "Trámite" en la sección de homologación
3. Generar CSR + certificado en la plataforma
4. Descargar: `certificado.pem` + `clave.key`

### 2. Colocar Certificados

```bash
cp certificado.pem secrets/cert.pem
cp clave.key secrets/key.pem
chmod 600 secrets/key.pem
```

### 3. Configurar .env

Copiar `.env.example` a `.env` (ya viene configurado para homologación):

```bash
cp .env.example .env
# Editar y confirmar:
# ARCA_CUIT=20282196329       (tu CUIT)
# ARCA_PRODUCCION=False       (False=homologación, True=producción)
```

## Desarrollar

```bash
# Activar entorno
pipenv shell

# Ejecutar servidor
python manage.py runserver

# Acceder a
# - Admin: http://localhost:8000/admin/
# - API: http://localhost:8000/api/

# Correr tests
pytest app/services/tests.py -v
```

## Estructura del Proyecto

```
arca-fact/
├── core/                        # Configuración Django
│   ├── settings.py             # Usa decouple + ARCA config
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── app/
│   ├── models.py               # Sucursal, Cliente, Producto, Venta, etc.
│   ├── views.py                # REST ViewSets
│   ├── serializers.py
│   ├── admin.py
│   ├── urls.py
│   └── services/               # 🆕 FASE 1: Servicios ARCA
│       ├── codigos.py          # Constantes (CBTE_TIPO, DOC_TIPO, IVA, etc.)
│       ├── wsaa.py             # Autenticación (token + sign 12hs)
│       ├── wsfev1.py           # Facturación (CAE, Dataclass Comprobante)
│       ├── arca.py             # Fachada Django-aware
│       └── tests.py            # Tests (17 passing ✅)
├── secrets/                    # 🔐 NO COMMITEAR
│   ├── cert.pem                (certificado ARCA)
│   └── key.pem                 (clave privada)
├── conftest.py                 # Config pytest + Django
├── Pipfile                     # Dependencies
├── .env.example
└── README.md
```

## Endpoints API

**Datos Maestros:**
- `GET|POST /api/sucursales/`
- `GET|POST /api/clientes/`
- `GET|POST /api/productos/`

**Comprobantes:**
- `GET|POST /api/ventas/`
- `GET|POST /api/items/`
- `GET|POST /api/comprobantes/`
- `GET|POST /api/pagos/`

## Fase 1: WSAA + WSFEv1 ✅

Implementado y testeado:

- ✅ **WSAA**: Token de acceso (12 hs, cacheado)
  - Genera TRA (Ticket Requerimiento Acceso)
  - Firma con CMS/PKCS#7
  - Cache en disco por servicio

- ✅ **WSFEv1**: Facturación
  - Dataclass `Comprobante` con validación automática
  - `ItemComprobante` con cálculo de IVA por alícuota
  - Métodos: `FECAESolicitar`, `FECompUltimoAutorizado`, `FECompConsultar`, `FEDummy`, etc.

- ✅ **Tests**: 17 tests pasando
  - Cache del TA
  - Cálculo de totales
  - Validaciones de comprobante

## Próximas Fases

- **Fase 2**: Fachada Django + integración con modelos ORM
  - `facturacion.py`: caso de uso Venta → Comprobante ARCA
  - Endpoint `POST /api/ventas/<id>/facturar/`
  - Transacciones atómicas + idempotencia

- **Fase 3**: Padrón A5/A10/A13 (consulta de datos fiscales por CUIT)

- **Fase 4**: PDF del comprobante con ReportLab + QR (RG 4892)

- **Fase 5**: Cola de reintentos (backoff exponencial)

## Referencias Legales

- Manual Desarrollador WSFEv1 v4.5: https://www.afip.gob.ar/ws/documentacion/manuales/manual-desarrollador-COMPG-v4-5.pdf
- RG 5616 (CAE, campos obligatorios): https://www.afip.gob.ar/fe/
- RG 4892 (QR código): https://www.afip.gob.ar/fe/qr/
- Afip.py (referencia MIT): https://github.com/afipsdk/afip.py

## Restricciones No Negociables

- ✅ CERO llamadas a `app.afipsdk.com` ni intermediarios
- ✅ SOAP directo contra WSDL oficial de ARCA
- ✅ `secrets/` en `.gitignore` (jamás commitear certificados)
- ✅ Empezar siempre en homologación
- ✅ Todos los comprobantes incluyen `CondicionIVAReceptorId` (RG 5616/2024)
# arca-fact
