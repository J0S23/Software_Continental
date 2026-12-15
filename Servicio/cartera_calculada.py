# Cartera calculada a partir de facturas y pagos (seccion 10).
#
# Antes el saldo, la mora y el estado de cartera se escribian a mano en la
# tabla "cartera". Ahora salen de los datos: saldo = total facturado - pagos,
# dias de mora = dias desde el vencimiento, y la edad de cartera sale de esos
# dias. Asi no pueden quedar desactualizados ni contradecir a las facturas.
from datetime import datetime

from Modulos.enums import EstadoFactura
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio, TOLERANCIA_PESOS

# Estados de cartera de la seccion 10.1, en el mismo texto que usa el
# formulario de la tabla "cartera" (catalogo_modelos.py).
AL_DIA = "al dia"
TRAMOS_MORA = (
    (30, "vencida 1-30 dias"),
    (60, "vencida 31-60 dias"),
    (90, "vencida 61-90 dias"),
)
MAS_DE_90 = "mayor a 90 dias"


def estado_por_dias_mora(dias_mora):
    """Edad de cartera segun los dias de mora."""
    if dias_mora <= 0:
        return AL_DIA
    for limite, estado in TRAMOS_MORA:
        if dias_mora <= limite:
            return estado
    return MAS_DE_90


def estado_cuenta_factura(factura, pagos_factura, hoy=None):
    """Valor facturado, pagado, saldo, dias de mora y estado de UNA factura."""
    hoy = hoy or datetime.utcnow()
    valor_facturado = factura.total_facturado or 0
    valor_pagado = sum(p.valor or 0 for p in pagos_factura)
    saldo = max(0, valor_facturado - valor_pagado)

    if saldo <= TOLERANCIA_PESOS:
        saldo = 0
        dias_mora = 0
    elif factura.fecha_vencimiento and factura.fecha_vencimiento < hoy:
        dias_mora = (hoy - factura.fecha_vencimiento).days
    else:
        dias_mora = 0

    ultimo_pago = max((p.fecha_pago for p in pagos_factura if p.fecha_pago), default=None)

    return {
        "factura_id": factura.id,
        "numero_factura": factura.numero_factura,
        "cliente_id": factura.cliente_id,
        "contrato_id": factura.contrato_id,
        "periodo": factura.periodo,
        "fecha_factura": factura.fecha_factura.isoformat() if factura.fecha_factura else None,
        "fecha_vencimiento": factura.fecha_vencimiento.isoformat() if factura.fecha_vencimiento else None,
        "valor_facturado": valor_facturado,
        "valor_pagado": valor_pagado,
        "saldo": saldo,
        "fecha_ultimo_pago": ultimo_pago.isoformat() if ultimo_pago else None,
        "dias_mora": dias_mora,
        "estado_cartera": "pagada" if saldo == 0 else estado_por_dias_mora(dias_mora),
    }


def cartera_por_factura(hoy=None, cliente_id=None, solo_con_saldo=False, empresa=None):
    """Estado de cuenta de todas las facturas (excepto anuladas). Con
    'empresa' (EmpresaFacturadora) solo las facturas emitidas por esa empresa."""
    hoy = hoy or datetime.utcnow()
    facturas = (
        FacturacionRepositorio.obtener_por_cliente(cliente_id) if cliente_id
        else FacturacionRepositorio.obtener_todos()
    )

    pagos_por_factura = {}
    for p in PagosRepositorio.obtener_todos():
        pagos_por_factura.setdefault(p.factura_id, []).append(p)

    resultado = []
    for f in facturas:
        if f.estado_factura == EstadoFactura.ANULADA:
            continue
        if empresa is not None and f.empresa_factura != empresa:
            continue
        cuenta = estado_cuenta_factura(f, pagos_por_factura.get(f.id, []), hoy)
        if solo_con_saldo and cuenta["saldo"] == 0:
            continue
        resultado.append(cuenta)
    return resultado


def cartera_por_cliente(hoy=None, empresa=None):
    """Resumen por cliente: facturas, saldo total, facturas vencidas, mora maxima
    y estado (el de su factura mas atrasada)."""
    por_cliente = {}
    for cuenta in cartera_por_factura(hoy, empresa=empresa):
        datos = por_cliente.setdefault(cuenta["cliente_id"], {
            "cliente_id": cuenta["cliente_id"],
            "facturas_emitidas": 0,
            "facturas_pagadas": 0,
            "facturas_vencidas": 0,
            "valor_facturado": 0,
            "valor_pagado": 0,
            "saldo_pendiente": 0,
            "dias_mora_max": 0,
        })
        datos["facturas_emitidas"] += 1
        datos["valor_facturado"] += cuenta["valor_facturado"]
        datos["valor_pagado"] += cuenta["valor_pagado"]
        datos["saldo_pendiente"] += cuenta["saldo"]
        if cuenta["saldo"] == 0:
            datos["facturas_pagadas"] += 1
        if cuenta["dias_mora"] > 0:
            datos["facturas_vencidas"] += 1
            datos["dias_mora_max"] = max(datos["dias_mora_max"], cuenta["dias_mora"])

    for datos in por_cliente.values():
        datos["estado_cartera"] = estado_por_dias_mora(datos["dias_mora_max"])
        datos["en_mora"] = datos["dias_mora_max"] > 0

    return list(por_cliente.values())
