# Hoja de vida de un equipo (seccion 5 del documento): datos generales (5.1),
# informacion tecnica calculada (5.2: contador actual, ultima lectura,
# mantenimientos, fallas, repuestos) y documentos asociados (5.3).
# Lo calculado sale de lecturas, preventivos y correctivos; no se guarda.
from Modulos.Equipos import Equipos
from Persistencia.AdjuntosRepositorio import AdjuntosRepositorio
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Persistencia.ActasRepositorio import ActasRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Servicio.Alertas import UMBRAL_FALLAS_RECURRENTES
from Servicio.FacturacionAutomatica import _periodo_de_lectura
from Servicio.reglas_equipos import depreciacion_mensual, meses_de_uso


def _texto(valor):
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    if hasattr(valor, "value"):  # Enum
        return valor.value
    return valor


def _orden_lectura(lectura):
    return (_periodo_de_lectura(lectura) or (0, 0), lectura.fecha_lectura or lectura.fecha_creacion, lectura.id)


def informacion_tecnica(equipo):
    """Seccion 5.2: contador actual, ultima lectura, consumo del ultimo mes,
    mantenimientos, fallas y repuestos cambiados."""
    lecturas = sorted(LecturasRepositorio.obtener_por_equipo(equipo.id), key=_orden_lectura)
    ultima = lecturas[-1] if lecturas else None
    penultima = lecturas[-2] if len(lecturas) > 1 else None

    inicial_bn = equipo.contador_inicial_bn or 0
    inicial_color = equipo.contador_inicial_color or 0
    actual_bn = ultima.contador_bn if ultima else inicial_bn
    actual_color = ultima.contador_color if ultima else inicial_color
    # Escaner (paso 16): ultimo contador de escaner conocido, o el inicial.
    con_escaner = [l for l in lecturas if l.contador_escaner is not None]
    actual_escaner = con_escaner[-1].contador_escaner if con_escaner else equipo.contador_inicial_escaner

    consumo_ultimo_mes = None
    uso_capacidad = None
    if ultima and penultima:
        consumo_ultimo_mes = max((ultima.contador_bn or 0) - (penultima.contador_bn or 0), 0) + \
            max((ultima.contador_color or 0) - (penultima.contador_color or 0), 0)
        if equipo.capacidad_mensual:
            uso_capacidad = round(consumo_ultimo_mes * 100 / equipo.capacidad_mensual, 2)

    preventivos = MantenimientosPreventivosRepositorio.obtener_por_equipo(equipo.id)
    realizados = sorted((p for p in preventivos if p.fecha_realizada), key=lambda p: p.fecha_realizada)
    pendientes = sorted((p for p in preventivos if not p.fecha_realizada), key=lambda p: p.fecha_programada)

    correctivos = sorted(
        CorrectivosRepositorio.obtener_por_equipo(equipo.id),
        key=lambda s: s.fecha_solicitud or s.fecha_creacion,
    )
    ultimo_correctivo = correctivos[-1] if correctivos else None

    repuestos = [p.repuestos_utilizados for p in realizados if p.repuestos_utilizados]

    return {
        "contador_inicial_bn": inicial_bn,
        "contador_inicial_color": inicial_color,
        "contador_actual_bn": actual_bn,
        "contador_actual_color": actual_color,
        "contador_inicial_escaner": equipo.contador_inicial_escaner,
        "contador_actual_escaner": actual_escaner,
        "estado_ultima_lectura": ultima.estado_lectura if ultima else None,
        "paginas_desde_ingreso": max((actual_bn or 0) - inicial_bn, 0) + max((actual_color or 0) - inicial_color, 0),
        "ultima_lectura_id": ultima.id if ultima else None,
        "ultima_lectura_periodo": ultima.periodo if ultima else None,
        "fecha_ultima_lectura": _texto(ultima.fecha_lectura) if ultima else None,
        "consumo_ultimo_mes": consumo_ultimo_mes,
        "uso_capacidad_porcentaje": uso_capacidad,
        "ultimo_preventivo": _texto(realizados[-1].fecha_realizada) if realizados else None,
        "proximo_preventivo": _texto(pendientes[0].fecha_programada) if pendientes else None,
        "ultimo_correctivo": _texto(ultimo_correctivo.fecha_solicitud or ultimo_correctivo.fecha_creacion)
        if ultimo_correctivo else None,
        "numero_fallas": len(correctivos),
        "fallas_recurrentes": len(correctivos) >= UMBRAL_FALLAS_RECURRENTES,
        "fallas_reportadas": [s.falla_reportada for s in correctivos[-5:] if s.falla_reportada],
        "repuestos_cambiados": repuestos[-5:],
    }


def informacion_financiera(equipo, hoy=None):
    """Valor del equipo: si no se digito el valor actual, se estima con la
    depreciacion lineal (valor de adquisicion / vida util) por los meses de uso."""
    depreciacion = depreciacion_mensual(equipo)
    meses = meses_de_uso(equipo, hoy)
    estimado = equipo.valor_estimado_actual
    if estimado is None and depreciacion is not None and meses is not None:
        estimado = round(max(equipo.valor_adquisicion - depreciacion * meses, 0), 2)
    return {
        "valor_adquisicion": equipo.valor_adquisicion,
        "depreciacion_mensual": depreciacion,
        "meses_de_uso": meses,
        "valor_estimado_actual": estimado,
        "valor_actual_es_calculado": equipo.valor_estimado_actual is None and estimado is not None,
    }


def ficha_equipo(equipo_id, hoy=None):
    equipo = EquiposRepositorio.obtener_por_id(equipo_id)
    if not equipo:
        return None

    datos = {c.name: _texto(getattr(equipo, c.name)) for c in Equipos.__table__.columns}

    asignacion = ContratoEquipoRepositorio.obtener_activo_por_equipo(equipo.id)
    instalacion = None
    if asignacion:
        contrato = ContratosRepositorio.obtener_por_id(asignacion.contrato_id)
        cliente = ClientesRepositorio.obtener_por_id(contrato.cliente_id) if contrato and contrato.cliente_id else None
        instalacion = {
            "contrato_id": asignacion.contrato_id,
            "numero_contrato": contrato.numero_contrato if contrato else None,
            "cliente_id": cliente.id if cliente else None,
            "cliente": cliente.nombre if cliente else None,
            "sede": asignacion.sede,
            "area_uso": asignacion.area_uso,
            "fecha_instalacion": _texto(asignacion.fecha_instalacion),
        }

    historial = ContratoEquipoRepositorio.obtener_por_equipo(equipo.id, solo_activos=False)
    documentos = AdjuntosRepositorio.obtener_por_entidad("equipos", equipo.id)

    return {
        "equipo": datos,
        "instalacion_actual": instalacion,
        "contratos_historicos": len(historial),
        # Paso 19: instalaciones, cambios y retiros del equipo (seccion 7).
        "movimientos": [
            {"acta_id": a.id, "numero_acta": a.numero_acta, "tipo_acta": a.tipo_acta,
             "fecha": _texto(a.fecha_acta), "contrato_id": a.contrato_id,
             "rol": "instalado" if a.equipo_nuevo_id == equipo.id or a.tipo_acta == "instalacion" else "retirado"}
            for a in ActasRepositorio.obtener_por_equipo(equipo.id)
        ],
        "tecnico": informacion_tecnica(equipo),
        "financiero": informacion_financiera(equipo, hoy),
        "documentos": [
            {"id": d.id, "tipo_documento": d.tipo_documento, "nombre": d.nombre_original} for d in documentos
        ],
    }
