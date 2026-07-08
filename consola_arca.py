"""
Visor de tráfico ARCA para consola.
Uso en manage.py shell:
    from consola_arca import activar
    activar()
    # ... después hacé cualquier llamada con wsfe y se imprime ordenado
"""
import logging
import re
from lxml import etree

# Traducciones de códigos a nombres legibles
CBTE = {1: 'Factura A', 2: 'ND A', 3: 'NC A', 6: 'Factura B', 7: 'ND B',
        8: 'NC B', 11: 'Factura C', 12: 'ND C', 13: 'NC C'}
DOC = {80: 'CUIT', 86: 'CUIL', 96: 'DNI', 99: 'Consumidor Final'}
COND_IVA = {1: 'Resp. Inscripto', 2: 'Resp. No Inscripto', 4: 'Exento',
            5: 'Consumidor Final', 6: 'Monotributista', 13: 'Monotrib. Social',
            15: 'IVA Liberado', 16: 'IVA No Alcanzado'}
ALIC = {3: '0%', 4: '10,5%', 5: '21%', 6: '27%', 8: '5%', 9: '2,5%'}

ETIQUETAS = {
    'Token': 'Token WSAA', 'Sign': 'Firma', 'Cuit': 'CUIT emisor',
    'PtoVta': 'Punto de venta', 'CbteTipo': 'Tipo comprobante',
    'CbteNro': 'Número', 'CbteDesde': 'Comprobante desde', 'CbteHasta': 'hasta',
    'CbteFch': 'Fecha', 'DocTipo': 'Doc. receptor', 'DocNro': 'Nro. doc.',
    'CondicionIVAReceptorId': 'Cond. IVA receptor',
    'ImpTotal': 'TOTAL $', 'ImpNeto': 'Neto gravado $', 'ImpIVA': 'IVA $',
    'ImpTotConc': 'No gravado $', 'ImpOpEx': 'Exento $', 'ImpTrib': 'Tributos $',
    'MonId': 'Moneda', 'MonCotiz': 'Cotización', 'Concepto': 'Concepto',
    'CAE': '✅ CAE', 'CAEFchVto': 'Vencimiento CAE', 'Resultado': 'Resultado',
    'Id': 'Alícuota', 'BaseImp': '  base $', 'Importe': '  importe $',
    'Code': 'Código', 'Msg': 'Mensaje', 'ambiente': 'Ambiente', 'fecha': 'Fecha servidor',
}

def _valor(tag, texto):
    if texto is None:
        return ''
    t = texto.strip()
    if tag in ('Token', 'Sign'):
        return t[:25] + f'... ({len(t)} chars)'
    if tag == 'CbteTipo':
        return f'{t} ({CBTE.get(int(t), "?")})' if t.isdigit() else t
    if tag == 'DocTipo':
        return f'{t} ({DOC.get(int(t), "?")})' if t.isdigit() else t
    if tag == 'CondicionIVAReceptorId':
        return f'{t} ({COND_IVA.get(int(t), "?")})' if t.isdigit() else t
    if tag == 'Id' and t.isdigit() and int(t) in ALIC:
        return f'{t} (IVA {ALIC[int(t)]})'
    if tag == 'Resultado':
        return f'{t} ({"AUTORIZADO ✅" if t == "A" else "RECHAZADO ❌" if t == "R" else t})'
    return t

def _imprimir(direccion, xml_texto):
    try:
        root = etree.fromstring(xml_texto.encode() if isinstance(xml_texto, str) else xml_texto)
    except Exception:
        print(xml_texto)
        return
    # nombre de la operación = primer hijo del Body
    body = root.find('.//{http://schemas.xmlsoap.org/soap/envelope/}Body')
    op = etree.QName(body[0]).localname if body is not None and len(body) else '?'
    ancho = 62
    titulo = f' 📤 ENVIADO A ARCA — {op} ' if direccion == 'out' else f' 📥 RECIBIDO DE ARCA — {op} '
    print('\n╔' + '═' * ancho + '╗')
    print('║' + titulo.center(ancho) + '║')
    print('╚' + '═' * ancho + '╝')
    for el in root.iter():
        tag = etree.QName(el).localname
        if el.text and el.text.strip() and tag in ETIQUETAS:
            print(f'  {ETIQUETAS[tag]:<22} {_valor(tag, el.text)}')
        elif tag in ('Err', 'Obs', 'AlicIva', 'FECAEDetResponse'):
            print(f'  --- {tag} ---')

class _Handler(logging.Handler):
    def emit(self, record):
        msg = record.getMessage()
        if 'HTTP Post to' in msg:
            xml = msg.split(':', 1)[-1]
            i = xml.find('<?xml')
            if i >= 0:
                _imprimir('out', xml[i:])
        elif 'HTTP Response from' in msg:
            i = msg.find('<?xml')
            if i >= 0:
                _imprimir('in', msg[i:])

def activar():
    log = logging.getLogger('zeep.transports')
    log.setLevel(logging.DEBUG)
    log.handlers.clear()
    log.addHandler(_Handler())
    log.propagate = False
    print('✅ Visor ARCA activado — toda llamada se imprime ordenada.')
