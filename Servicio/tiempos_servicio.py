# Tiempos de servicio comprometidos (paso 17, seccion 6.4 y 13.2 del documento).
#
# Cada correctivo se mide contra el contrato del equipo:
#   tiempo de respuesta = fecha y hora de atencion - fecha y hora de solicitud
#   tiempo de solucion  = fecha y hora de solucion - fecha y hora de solicitud
# y se compara con tiempo_respuesta_horas / tiempo_solucion_horas del contrato.
# Las horas son corridas (de reloj). El horario de atencion del contrato es
# texto libre, asi que todavia no se descuentan noches ni fines de semana.
#
# Se escribe sobre "casos" (cualquier objeto con fecha_solicitud, fecha_atencion,
# fecha_solucion, contrato_id, equipo_id, estado_caso) para que siga sirviendo
# cuando los correctivos pasen a su propia tabla (paso 18).
from datetime import datetime, timedelta

from Modulos.enums import TipoMantenimiento
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.ServicioRepositorio import ServicioRepositorio

# Las fechas y horas se digitan en hora de Colombia y se guardan tal cual (sin
# zona). Colombia no cambia de hora en el ano, asi que basta un desfase fijo.
HORAS_DESDE_UTC = -5
ESTADOS_CERRADOS = {"cerrado"}
# Dentro de este porcentaje del tiempo comprometido se avisa que esta por vencer.
PORCENTAJE_AVISO = 80


def ahora_local():
    return datetime.utcnow() + timedelta(hours=HORAS_DESDE_UTC)


def horas_entre(inicio, fin):
    if not inicio or not fin:
        return None
    return round((fin - inicio).total_seconds() / 3600, 2)


def contrato_del_caso(caso, contratos_por_id=None, equipos_por_id=None):
    """El contrato del caso o, si no lo tiene, el contrato actual del equipo."""
    contrato_id = caso.contrato_id
    if not contrato_id and caso.equipo_id:
        equipo = (equipos_por_id or {}).get(caso.equipo_id) if equipos_por_id is not None \
            else EquiposRepositorio.obtener_por_id(caso.equipo_id)
        contrato_id = equipo.contrato_id if equipo else None
    if not contrato_id:
        return None
    if contratos_por_id is not None:
        return contratos_por_id.get(contrato_id)
    return ContratosRepositorio.obtener_por_id(contrato_id)


def _medir(inicio, fin, comprometido, ahora):
    """(horas, cumple, vencido, por_vencer, limite) de un tiempo."""
    horas = horas_entre(inicio, fin)
    if not inicio or not comprometido:
        return horas, None, False, False, None
    limite = inicio + timedelta(hours=comprometido)
    if fin:
        return horas, fin <= limite, False, False, limite
    transcurridas = horas_entre(inicio, ahora)
    vencido = ahora > limite
    por_vencer = not vencido and transcurridas >= comprometido * PORCENTAJE_AVISO / 100
    return horas, None, vencido, por_vencer, limite


def tiempos_caso(caso, contrato=None, ahora=None):
    """Tiempos del caso contra lo comprometido en el contrato.
    cumple_* es None si falta el compromiso o el caso sigue abierto en ese tramo."""
    ahora = ahora or ahora_local()
    respuesta_comp = contrato.tiempo_respuesta_horas if contrato else None
    solucion_comp = contrato.tiempo_solucion_horas if contrato else None
    cerrado = (caso.estado_caso or "").strip().lower() in ESTADOS_CERRADOS

    r_horas, r_cumple, r_vencido, r_por_vencer, r_limite = _medir(
        caso.fecha_solicitud, caso.fecha_atencion, respuesta_comp, ahora)
    s_horas, s_cumple, s_vencido, s_por_vencer, s_limite = _medir(
        caso.fecha_solicitud, caso.fecha_solucion, solucion_comp, ahora)
    if cerrado:
        # Un caso cerrado sin fecha de solucion no se cuenta como vencido.
        r_vencido = r_por_vencer = s_vencido = s_por_vencer = False

    return {
        "servicio_id": caso.id,
        "contrato_id": contrato.id if contrato else None,
        "equipo_id": caso.equipo_id,
        "prioridad": caso.prioridad,
        "estado_caso": caso.estado_caso,
        "fecha_solicitud": caso.fecha_solicitud.isoformat() if caso.fecha_solicitud else None,
        "tiempo_respuesta_horas": r_horas,
        "tiempo_respuesta_comprometido": respuesta_comp,
        "limite_respuesta": r_limite.isoformat() if r_limite else None,
        "cumple_respuesta": r_cumple,
        "respuesta_vencida": r_vencido,
        "respuesta_por_vencer": r_por_vencer,
        "tiempo_solucion_horas": s_horas,
        "tiempo_solucion_comprometido": solucion_comp,
        "limite_solucion": s_limite.isoformat() if s_limite else None,
        "cumple_solucion": s_cumple,
        "solucion_vencida": s_vencido,
        "solucion_por_vencer": s_por_vencer,
        # Correctivo en un contrato que no lo incluye (seccion 6.4): se puede cobrar aparte.
        "fuera_de_contrato": bool(contrato) and contrato.correctivo_incluido is False,
    }


def _promedio(valores):
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores), 2) if valores else None


def _porcentaje(cumplen, medidos):
    return round(cumplen * 100 / medidos, 2) if medidos else None


def resumir(tiempos):
    """Totales de una lista de tiempos_caso(): promedios en horas y porcentaje
    de cumplimiento (solo cuenta los casos con compromiso y ya medidos)."""
    r_medidos = [t for t in tiempos if t["cumple_respuesta"] is not None]
    s_medidos = [t for t in tiempos if t["cumple_solucion"] is not None]
    return {
        "casos": len(tiempos),
        "tiempo_promedio_respuesta_horas": _promedio(t["tiempo_respuesta_horas"] for t in tiempos),
        "tiempo_promedio_solucion_horas": _promedio(t["tiempo_solucion_horas"] for t in tiempos),
        "casos_medidos_respuesta": len(r_medidos),
        "cumplimiento_respuesta_porcentaje": _porcentaje(sum(t["cumple_respuesta"] for t in r_medidos), len(r_medidos)),
        "casos_medidos_solucion": len(s_medidos),
        "cumplimiento_solucion_porcentaje": _porcentaje(sum(t["cumple_solucion"] for t in s_medidos), len(s_medidos)),
        "abiertos_vencidos": sum(1 for t in tiempos if t["respuesta_vencida"] or t["solucion_vencida"]),
        "fuera_de_contrato": sum(1 for t in tiempos if t["fuera_de_contrato"]),
    }


def correctivos():
    return [s for s in ServicioRepositorio.obtener_todos() if s.mantenimiento == TipoMantenimiento.CORRECTIVO]


def tiempos_de_casos(casos, ahora=None):
    """tiempos_caso() para muchos casos con dos consultas, no una por caso."""
    contratos_por_id = {c.id: c for c in ContratosRepositorio.obtener_todos()}
    equipos_por_id = {e.id: e for e in EquiposRepositorio.obtener_todos()}
    ahora = ahora or ahora_local()
    return [
        tiempos_caso(c, contrato_del_caso(c, contratos_por_id, equipos_por_id), ahora)
        for c in sorted(casos, key=lambda c: c.id)
    ]


def cumplimiento_contrato(contrato, ahora=None):
    """Seccion 6.4 en la ficha del contrato: compromiso y como se ha cumplido."""
    casos = []
    equipos_por_id = {e.id: e for e in EquiposRepositorio.obtener_todos()}
    for c in correctivos():
        if contrato_del_caso(c, {contrato.id: contrato}, equipos_por_id) is contrato:
            casos.append(c)
    tiempos = [tiempos_caso(c, contrato, ahora) for c in sorted(casos, key=lambda c: c.id)]
    return {
        "tiempo_respuesta_comprometido": contrato.tiempo_respuesta_horas,
        "tiempo_solucion_comprometido": contrato.tiempo_solucion_horas,
        "horario_atencion": contrato.horario_atencion,
        **resumir(tiempos),
        "detalle": tiempos,
    }
