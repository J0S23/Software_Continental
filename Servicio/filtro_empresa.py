# Filtro por empresa facturadora para informes y dashboard (paso 11).
#
# Que se filtra y como:
#   - Facturas: por Facturacion.empresa_factura.
#   - Contratos: los que tienen esa empresa en Contratos.empresa_facturadora,
#     mas los que se facturaron a nombre de esa empresa en el periodo (por si
#     el contrato no tiene empresa guardada).
#   - Costos y rentabilidad: los de esos contratos.
#   - Recaudo y cartera: pagos y saldos de las facturas de esa empresa.
# Equipos, toner y mantenimientos son operativos y NO dependen de la empresa:
# se muestran completos aunque haya filtro.
from errores import ErrorDeNegocio
from Modulos.enums import EmpresaFacturadora


def normalizar_empresa(valor):
    """None/'' -> sin filtro. Acepta el valor ('Continental Ltda.') o el
    nombre del enum ('CONTINENTAL_LTDA')."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, EmpresaFacturadora):
        return valor
    for empresa in EmpresaFacturadora:
        if valor in (empresa.value, empresa.name):
            return empresa
    opciones = ", ".join(e.value for e in EmpresaFacturadora)
    raise ErrorDeNegocio(f"Empresa '{valor}' no valida. Opciones: {opciones}.")


def factura_es_de(factura, empresa):
    return empresa is None or factura.empresa_factura == empresa


def ids_contratos_de_empresa(contratos, facturas_periodo, empresa):
    """Ids de contratos que pertenecen a la empresa (None = todos)."""
    if empresa is None:
        return {c.id for c in contratos}
    ids = {c.id for c in contratos if c.empresa_facturadora == empresa}
    ids |= {f.contrato_id for f in facturas_periodo if f.empresa_factura == empresa and f.contrato_id}
    return ids
