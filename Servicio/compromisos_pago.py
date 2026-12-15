# Estado de los compromisos de pago, calculado con los pagos registrados.
#
# Un compromiso se CUMPLE si, entre la fecha del acuerdo y la fecha limite
# (inclusive), entraron pagos por al menos el valor comprometido:
#   - de esa factura, si el compromiso esta atado a una factura;
#   - de cualquier factura del cliente, si es un compromiso sobre su saldo.
# Si la fecha limite paso sin llegar al valor, queda INCUMPLIDO.
from datetime import datetime, timedelta

from Persistencia.CompromisosPagoRepositorio import CompromisosPagoRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio, TOLERANCIA_PESOS

PENDIENTE = "pendiente"
CUMPLIDO = "cumplido"
INCUMPLIDO = "incumplido"
CANCELADO = "cancelado"


def _es_si(valor):
    return (valor or "").strip().lower() in ("si", "sí")


def evaluar_compromiso(compromiso, pagos, hoy=None):
    """Devuelve el compromiso como dict con valor_pagado y estado calculado."""
    hoy = hoy or datetime.utcnow()
    inicio = compromiso.fecha_acuerdo or datetime.min
    # Hasta el final del dia limite.
    limite = compromiso.fecha_compromiso + timedelta(days=1)

    pagos_que_cuentan = [
        p for p in pagos
        if p.fecha_pago and inicio <= p.fecha_pago < limite
        and (p.factura_id == compromiso.factura_id if compromiso.factura_id else p.cliente_id == compromiso.cliente_id)
    ]
    valor_pagado = sum(p.valor or 0 for p in pagos_que_cuentan)

    if _es_si(compromiso.cancelado):
        estado = CANCELADO
    elif valor_pagado + TOLERANCIA_PESOS >= (compromiso.valor_comprometido or 0):
        estado = CUMPLIDO
    elif hoy >= limite:
        estado = INCUMPLIDO
    else:
        estado = PENDIENTE

    return {
        "id": compromiso.id,
        "cliente_id": compromiso.cliente_id,
        "factura_id": compromiso.factura_id,
        "valor_comprometido": compromiso.valor_comprometido,
        "valor_pagado": valor_pagado,
        "fecha_acuerdo": compromiso.fecha_acuerdo.isoformat() if compromiso.fecha_acuerdo else None,
        "fecha_compromiso": compromiso.fecha_compromiso.isoformat() if compromiso.fecha_compromiso else None,
        "responsable_seguimiento": compromiso.responsable_seguimiento,
        "estado": estado,
    }


def compromisos_evaluados(hoy=None):
    pagos = PagosRepositorio.obtener_todos()
    return [evaluar_compromiso(c, pagos, hoy) for c in CompromisosPagoRepositorio.obtener_todos()]
