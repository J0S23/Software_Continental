# Calculos de IVA compartidos (seccion 24.6 del documento: "definir si los
# valores incluyen o no IVA y calcularlo automaticamente cuando aplique").
#
# Convencion (la misma que ya usaba Persistencia/FacturacionRepositorio.py):
#   - incluye_iva=False: el subtotal es SIN IVA; el IVA se calcula y se suma.
#   - incluye_iva=True:  el subtotal YA TRAE el IVA adentro; el IVA se extrae
#     con la formula inversa y no se vuelve a sumar.

# Tarifa general de IVA en Colombia. Es el valor por defecto de cada contrato;
# un contrato exento o con otra tarifa se cambia en el propio contrato.
PORCENTAJE_IVA_GENERAL = 19


def calcular_iva(subtotal, porcentaje_iva, incluye_iva):
    """Devuelve (base_sin_iva, valor_iva, total_con_iva) redondeados a 2 decimales."""
    subtotal = subtotal or 0
    porcentaje = (porcentaje_iva or 0) / 100

    if incluye_iva:
        base_sin_iva = subtotal / (1 + porcentaje)
        valor_iva = subtotal - base_sin_iva
        total = subtotal
    else:
        base_sin_iva = subtotal
        valor_iva = subtotal * porcentaje
        total = subtotal + valor_iva

    return round(base_sin_iva, 2), round(valor_iva, 2), round(total, 2)


def ingreso_sin_iva(factura):
    """Ingreso real de una factura para rentabilidad e informes: sin IVA,
    porque el IVA no es de la empresa (se le paga a la DIAN).
    Formula 15.2: ingreso total = mensualidad + adicionales + otros cargos."""
    if factura.subtotal:
        if factura.incluye_iva:
            return factura.subtotal - (factura.valor_iva or 0)
        return factura.subtotal
    # Facturas cargadas a mano sin subtotal: total menos IVA (aproximado).
    return (factura.total_facturado or 0) - (factura.valor_iva or 0)