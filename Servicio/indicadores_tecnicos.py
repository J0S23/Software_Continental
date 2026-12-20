# Indicadores tecnicos del mes (paso 18, seccion 13.3 del documento):
#   - correctivos por equipo y por cliente;
#   - preventivos realizados y cumplimiento de preventivos;
#   - tiempo promedio de respuesta y de solucion (en horas, con cumplimiento
#     contra el contrato: Servicio/tiempos_servicio.py);
#   - equipos con fallas recurrentes;
#   - clientes con mayor demanda tecnica;
#   - costo tecnico por contrato (desde Costos; paso 20).
# Solo calcula; no guarda nada. Lo expone /api/informes/{periodo}/tecnico.
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Servicio.Alertas import UMBRAL_FALLAS_RECURRENTES
from Servicio.Informes_mensuales import TIPOS_COSTO_TECNICOS, _en_periodo, _parse_periodo
from Servicio.tiempos_servicio import correctivos, resumir, tiempos_de_casos

TOP = 5
# origen de la fila en Costos -> columna del desglose del costo tecnico.
_DESGLOSE = {"correctivo": "correctivos", "equipo_respaldo": "respaldos", None: "registrados"}


def _fecha_caso(caso):
    return caso.fecha_solicitud or caso.fecha_creacion


def _contar(elementos, clave):
    conteo = {}
    for e in elementos:
        valor = clave(e)
        if valor is not None:
            conteo[valor] = conteo.get(valor, 0) + 1
    return sorted(conteo.items(), key=lambda item: (-item[1], item[0]))


def _cumplimiento_preventivos(preventivos, mes, anio):
    """Programados en el mes (sin contar cancelados) contra los realizados.
    Un preventivo cuenta como realizado si tiene fecha realizada."""
    programados = [
        p for p in preventivos
        if _en_periodo(p.fecha_programada, mes, anio) and (p.estado or "").strip().lower() != "cancelado"
    ]
    cumplidos = [p for p in programados if p.fecha_realizada]
    return {
        "programados": len(programados),
        "cumplidos": len(cumplidos),
        "cumplimiento_porcentaje": round(len(cumplidos) * 100 / len(programados), 2) if programados else None,
    }


def indicadores_tecnicos(periodo):
    mes, anio = _parse_periodo(periodo)
    todos = correctivos()
    del_mes = [c for c in todos if _en_periodo(_fecha_caso(c), mes, anio)]
    seriales = {e.id: e.numero_serie for e in EquiposRepositorio.obtener_todos()}
    nombres = {c.id: c.nombre for c in ClientesRepositorio.obtener_todos()}

    preventivos = MantenimientosPreventivosRepositorio.obtener_todos()
    realizados_mes = [p for p in preventivos if _en_periodo(p.fecha_realizada, mes, anio)]

    # Fallas recurrentes: historial hasta el cierre del mes, mismo umbral que la alerta.
    hasta_el_mes = [c for c in todos if _fecha_caso(c) and (_fecha_caso(c).year, _fecha_caso(c).month) <= (anio, mes)]
    recurrentes = [
        {"equipo_id": equipo_id, "serial": seriales.get(equipo_id), "correctivos": cantidad}
        for equipo_id, cantidad in _contar(hasta_el_mes, lambda c: c.equipo_id)
        if cantidad >= UMBRAL_FALLAS_RECURRENTES
    ]

    # Demanda tecnica por cliente: correctivos del mes + preventivos realizados en el mes.
    demanda = {}
    for cliente_id, cantidad in _contar(del_mes, lambda c: c.cliente_id):
        demanda.setdefault(cliente_id, {"correctivos": 0, "preventivos": 0})["correctivos"] = cantidad
    for cliente_id, cantidad in _contar(realizados_mes, lambda p: p.cliente_id):
        demanda.setdefault(cliente_id, {"correctivos": 0, "preventivos": 0})["preventivos"] = cantidad
    clientes_demanda = sorted(
        ({"cliente_id": k, "nombre": nombres.get(k), **v, "total": v["correctivos"] + v["preventivos"]}
         for k, v in demanda.items()),
        key=lambda d: (-d["total"], d["cliente_id"]),
    )[:TOP]

    # Costo tecnico por contrato (paso 20): una sola fuente, Costos. Los
    # correctivos y los respaldos generan alli sus filas (Servicio/costos_automaticos.py),
    # asi que el total no suma dos veces; el desglose dice de donde salio.
    costo_por_contrato = {}
    for costo in CostosRepositorio.obtener_por_periodo_y_tipos(periodo, TIPOS_COSTO_TECNICOS):
        fila = costo_por_contrato.setdefault(costo.contrato_id, {"total": 0, **dict.fromkeys(_DESGLOSE.values(), 0)})
        clave = _DESGLOSE.get(costo.origen, "registrados")
        valor = costo.valor_total or 0
        fila[clave] = round(fila[clave] + valor, 2)
        fila["total"] = round(fila["total"] + valor, 2)

    return {
        "periodo": periodo,
        "correctivos_del_mes": len(del_mes),
        "correctivos_por_equipo": [
            {"equipo_id": k, "serial": seriales.get(k), "correctivos": v}
            for k, v in _contar(del_mes, lambda c: c.equipo_id)
        ],
        "correctivos_por_cliente": [
            {"cliente_id": k, "nombre": nombres.get(k), "correctivos": v}
            for k, v in _contar(del_mes, lambda c: c.cliente_id)
        ],
        "preventivos_realizados": len(realizados_mes),
        "cumplimiento_preventivos": _cumplimiento_preventivos(preventivos, mes, anio),
        "tiempos": resumir(tiempos_de_casos(del_mes)),
        "equipos_fallas_recurrentes": recurrentes,
        "clientes_mayor_demanda": clientes_demanda,
        "costo_tecnico_por_contrato": [
            {"contrato_id": k, **v} for k, v in sorted(costo_por_contrato.items(), key=lambda i: (i[0] is None, i[0] or 0))
        ],
    }
