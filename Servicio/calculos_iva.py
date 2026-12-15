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
    """Devuelve (base_sin_iva, valor_iva, total_con_iva) redondeados a 2 decimales.

    Se redondea UNA parte y la otra se saca por diferencia, para que siempre
    se cumpla base + IVA = total al centavo. Redondear las tres por separado
    descuadraba la factura en 0,01 en algunos valores (ej. 1.234.567,89 con
    IVA incluido)."""
    subtotal = round(subtotal or 0, 2)
    porcentaje = (porcentaje_iva or 0) / 100

    if incluye_iva:
        total = subtotal
        base_sin_iva = round(total / (1 + porcentaje), 2)
        valor_iva = round(total - base_sin_iva, 2)
    else:
        base_sin_iva = subtotal
        valor_iva = round(base_sin_iva * porcentaje, 2)
        total = round(base_sin_iva + valor_iva, 2)

    return base_sin_iva, valor_iva, total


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
