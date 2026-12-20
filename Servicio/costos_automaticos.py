# Costos automaticos (paso 20, seccion 11): las entregas de toner, los
# correctivos y los equipos de respaldo generan sus filas en Costos, en la
# misma transaccion en que se guardan. Asi rentabilidad, informes y dashboard
# (que leen Costos) los incluyen sin sumar dos veces:
#   - cada fila guarda origen + origen_id (y el tipo de costo distingue las
#     hasta 3 filas de un correctivo);
#   - al editar el registro de origen se actualizan sus filas, al borrarlo se
#     borran, y desde Costos no se pueden editar ni borrar (CostosRepositorio).
from datetime import datetime

from Modulos.Costos import Costos
from Modulos.enums import TipoCosto

ORIGEN_ENTREGA = "entrega_toner"
ORIGEN_CORRECTIVO = "correctivo"
ORIGEN_RESPALDO = "equipo_respaldo"
ORIGENES = (ORIGEN_ENTREGA, ORIGEN_CORRECTIVO, ORIGEN_RESPALDO)


def periodo_de(fecha):
    fecha = fecha or datetime.utcnow()
    return f"{fecha.month:02d}-{fecha.year}"


def _sincronizar(db, origen, origen_id, filas):
    """Deja en Costos exactamente 'filas' para ese origen: actualiza las que ya
    existen (por tipo de costo), crea las nuevas y borra las que sobran o
    quedaron en 0."""
    existentes = {
        c.tipo_costo: c
        for c in db.query(Costos).filter(Costos.origen == origen, Costos.origen_id == origen_id).all()
    }
    for fila in filas:
        if not fila.get("valor_total"):
            continue
        costo = existentes.pop(fila["tipo_costo"], None)
        if costo is None:
            costo = Costos(origen=origen, origen_id=origen_id)
            db.add(costo)
        for campo, valor in fila.items():
            setattr(costo, campo, valor)
    for sobrante in existentes.values():
        db.delete(sobrante)
    db.flush()


def borrar(db, origen, origen_id):
    _sincronizar(db, origen, origen_id, [])


def sincronizar_entrega(db, entrega):
    _sincronizar(db, ORIGEN_ENTREGA, entrega.id, [{
        "tipo_costo": TipoCosto.TONER,
        "fecha_costo": entrega.fecha_entrega,
        "periodo": entrega.periodo or periodo_de(entrega.fecha_entrega),
        "cliente_id": entrega.cliente_id,
        "contrato_id": entrega.contrato_id,
        "equipo_id": entrega.equipo_id,
        "descripcion": f"Entrega de {entrega.referencia or 'consumible'} (entrega {entrega.id})",
        "cantidad": entrega.cantidad or 0,
        "valor_unitario": entrega.costo_unitario or 0,
        "valor_total": round(entrega.costo_total or 0, 2),
        "responsable": entrega.persona_entrega or "automatico",
        "soporte": entrega.evidencia_recibido,
    }])


def sincronizar_correctivo(db, caso):
    fecha = caso.fecha_solicitud or caso.fecha_creacion or datetime.utcnow()
    comun = {
        "fecha_costo": fecha,
        "periodo": periodo_de(fecha),
        "cliente_id": caso.cliente_id,
        "contrato_id": caso.contrato_id,
        "equipo_id": caso.equipo_id,
        "cantidad": 1,
        "responsable": caso.tecnico_asignado or "automatico",
        "soporte": f"Correctivo {caso.id}",
    }
    partes = [
        (TipoCosto.REPUESTO, caso.costo_repuestos, caso.repuestos_utilizados or f"Repuestos correctivo {caso.id}"),
        (TipoCosto.MANO_OBRA, caso.costo_mano_obra, f"Mano de obra correctivo {caso.id}"),
        (TipoCosto.DESPLAZAMIENTO, caso.costo_desplazamiento, f"Desplazamiento correctivo {caso.id}"),
    ]
    _sincronizar(db, ORIGEN_CORRECTIVO, caso.id, [
        {**comun, "tipo_costo": tipo, "descripcion": descripcion,
         "valor_unitario": round(valor or 0, 2), "valor_total": round(valor or 0, 2)}
        for tipo, valor, descripcion in partes
    ])


def sincronizar_respaldo(db, asignacion):
    fecha = asignacion.fecha_instalacion or datetime.utcnow()
    _sincronizar(db, ORIGEN_RESPALDO, asignacion.id, [{
        "tipo_costo": TipoCosto.EQUIPO_RESPALDO,
        "fecha_costo": fecha,
        "periodo": periodo_de(fecha),
        "cliente_id": asignacion.cliente_id,
        "contrato_id": asignacion.contrato_id,
        "equipo_id": asignacion.equipo_principal_id,
        "descripcion": f"Equipo de respaldo {asignacion.equipo_respaldo_id} (asignacion {asignacion.id})",
        "cantidad": 1,
        "valor_unitario": round(asignacion.costo_asociado or 0, 2),
        "valor_total": round(asignacion.costo_asociado or 0, 2),
        "responsable": asignacion.tecnico_responsable or "automatico",
    }])
