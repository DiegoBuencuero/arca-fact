"""
Códigos y constantes oficiales de ARCA/AFIP.
Referencia: Manual Desarrollador WSFEv1 v4.5
"""

CBTE_TIPO = {
    'FA': 1,      # Factura A
    'NDA': 2,     # Nota de Débito A
    'NCA': 3,     # Nota de Crédito A
    'FB': 6,      # Factura B
    'NDB': 63,    # Nota de Débito B
    'NCB': 64,    # Nota de Crédito B
    'FC': 11,     # Factura C
    'NDC': 65,    # Nota de Débito C
    'NCC': 66,    # Nota de Crédito C
}

DOC_TIPO = {
    'DNI': 96,
    'CUIT': 80,
    'CUIL': 86,
    'OTRO': 99,
}

IVA_ALICUOTA = {
    0: 3,       # 0%
    10.5: 4,    # 10.5%
    21: 5,      # 21%
    27: 6,      # 27% (no es estándar, pero existe)
    5: 8,       # 5%
    2.5: 9,     # 2.5%
}

PORCENTAJE_IVA = {v: k for k, v in IVA_ALICUOTA.items()}

CONDICION_IVA_RECEPTOR = {
    'RESPONSABLE_INSCRIPTO': 1,
    'MONOTRIBUTISTA': 2,
    'CONSUMIDOR_FINAL': 3,
    'EXENTO': 4,
    'NO_CATEGORIZADO': 5,
    'PEQUEÑO_CONTRIBUYENTE_NO_INSCRIPTO': 6,
    'MONOTRIBUTISTA_SOCIAL': 13,
    'AGRUPACION_PEQUEÑOS_CONTRIBUYENTES': 14,
}

CONDICION_IVA_RECEPTOR_NOMBRES = {v: k for k, v in CONDICION_IVA_RECEPTOR.items()}

MONEDA = {
    'ARS': 'PES',
    'USD': 'DOL',
}

TIPO_COMPROBANTE_VENTA = {
    'FA': 'Factura A',
    'FB': 'Factura B',
    'FC': 'Factura C',
}

TIPO_COMPROBANTE_NOTA = {
    'NDA': 'Nota de Débito A',
    'NDC': 'Nota de Débito C',
    'NDB': 'Nota de Débito B',
    'NCA': 'Nota de Crédito A',
    'NCC': 'Nota de Crédito C',
    'NCB': 'Nota de Crédito B',
}

ESTADO_COMPROBANTE = {
    'A': 'Autorizado',
    'R': 'Rechazado',
    'P': 'Parcialmente aceptado',
}
