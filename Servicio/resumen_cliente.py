# Resumen financiero de un cliente (seccion 3.3 del documento): historial de
# comportamiento de pago, dias promedio de pago, facturas vencidas, saldo
# total pendiente y cupo. Todo se CALCULA con facturas y pagos; no se guarda.
from datetime import datetime

from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContactosClienteRepositorio import ContactosClienteRepositorio
from Servicio.cartera_calculada import cartera_por_factura

SIN_HISTORIAL = "sin historial"
PUNTUAL = "puntual"
RETRASOS_OCASIONALES = "con retrasos ocasionales"
MOROSO = "moroso"


def _fecha(texto):
    return datetime.fromisoformat(texto) if texto else None


def clasificar_comportamiento(porcentaje_a_tiempo):
    """Etiqueta segun el % de facturas pagadas a tiempo."""
    if porcentaje_a_tiempo is None:
        return SIN_HISTORIAL
    if porcentaje_a_tiempo >= 90:
        return PUNTUAL
    if porcentaje_a_tiempo >= 60:
        return RETRASOS_OCASIONALES
    return MOROSO


def resumen_financiero_cliente(cliente_id, hoy=None):
    cliente = ClientesRepositorio.obtener_por_id(cliente_id)
    if not cliente:
        return None

    cuentas = cartera_por_factura(hoy=hoy, cliente_id=cliente_id)
    saldo = round(sum(c["saldo"] for c in cuentas), 2)
    vencidas = [c for c in cuentas if c["dias_mora"] > 0]

    # Historial: facturas YA pagadas completas, cuantos dias tardo el pago
    # (desde la fecha de la factura hasta el ultimo abono) y si fue a tiempo.
    historial = []
    for c in cuentas:
        fecha_factura = _fecha(c["fecha_factura"])
        ultimo_pago = _fecha(c["fecha_ultimo_pago"])
        if c["saldo"] != 0 or not fecha_factura or not ultimo_pago:
            continue
        vencimiento = _fecha(c["fecha_vencimiento"])
        historial.append({
            "factura_id": c["factura_id"],
            "numero_factura": c["numero_factura"],
            "periodo": c["periodo"],
            "valor_facturado": c["valor_facturado"],
            "dias_para_pagar": max(0, (ultimo_pago - fecha_factura).days),
            "pagada_a_tiempo": None if not vencimiento else ultimo_pago <= vencimiento,
        })
    historial.sort(key=lambda h: h["factura_id"], reverse=True)

    dias_promedio = (
        round(sum(h["dias_para_pagar"] for h in historial) / len(historial), 1) if historial else None
    )
    con_vencimiento = [h for h in historial if h["pagada_a_tiempo"] is not None]
    porcentaje_a_tiempo = (
        round(sum(1 for h in con_vencimiento if h["pagada_a_tiempo"]) / len(con_vencimiento) * 100, 1)
        if con_vencimiento else None
    )

    cupo = cliente.cupo_credito
    contactos = ContactosClienteRepositorio.obtener_por_cliente(cliente_id)
    principal = next((c for c in contactos if c.contacto_principal), None)

    return {
        "cliente_id": cliente_id,
        "nombre": cliente.nombre,
        "condicion_pago": cliente.condicion_pago,
        "responsable_cartera": cliente.responsable_cartera,
        "cupo_credito": cupo,
        "cupo_disponible": round(cupo - saldo, 2) if cupo is not None else None,
        "excede_cupo": cupo is not None and saldo > cupo,
        "saldo_total_pendiente": saldo,
        "facturas_pendientes": sum(1 for c in cuentas if c["saldo"] > 0),
        "facturas_vencidas": len(vencidas),
        "dias_mora_max": max((c["dias_mora"] for c in vencidas), default=0),
        "dias_promedio_pago": dias_promedio,
        "porcentaje_pagadas_a_tiempo": porcentaje_a_tiempo,
        "comportamiento_pago": clasificar_comportamiento(porcentaje_a_tiempo),
        "historial_pagos": historial,
        "contacto_principal": principal.nombre if principal else None,
        "contactos": [
            {
                "id": c.id, "nombre": c.nombre, "cargo": c.cargo, "area": c.area,
                "telefono": c.telefono, "celular": c.celular, "correo": c.correo,
                "tipo_contacto": c.tipo_contacto, "contacto_principal": c.contacto_principal,
            }
            for c in contactos
        ],
    }
