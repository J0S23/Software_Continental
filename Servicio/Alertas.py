#Sin tabla propia, igual que Informes_mensuales y Dashboard: lee los
#modelos existentes y devuelve alertas calculadas en el momento.
#
#Paso 22 (seccion 19 y 12.3) agrega: factura pendiente de emitir, paginas
#adicionales sin facturar, equipo en reparacion por muchos dias, consumo
#superior al promedio, toner que rinde menos de lo esperado y toner de
#respaldo dejado en sitio. Ademas generar_alertas(usuario) quita las alertas
#financieras a quien no puede leer facturacion, cartera o rentabilidad.
#
#Seccion 15.4: tarifa desactualizada (_alertas_tarifas) y costos tecnicos por
#encima de lo esperado (_alertas_rentabilidad).

import json
from datetime import datetime, timedelta

from base_de_datos import SessionLocal
from Persistencia.AlertaEstadoRepositorio import AlertaEstadoRepositorio
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.EntregasTonerRepositorio import EntregasTonerRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Persistencia.TiposInsumoRepositorio import TiposInsumoRepositorio
from Servicio.cartera_calculada import cartera_por_cliente, cartera_por_factura
from Servicio.compromisos_pago import INCUMPLIDO, compromisos_evaluados
from Servicio.tiempos_servicio import correctivos, tiempos_de_casos
from Persistencia.RentabilidadRepositorio import RentabilidadRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.EquiposRespaldoRepositorio import EquiposRespaldoRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Modulos.Historial import Historial
from Servicio.FacturacionAutomatica import calcular_facturacion

UMBRAL_VENCIMIENTO_DIAS = (90, 60, 30)
# Mas cerca del vencimiento, mas urgente.
NIVEL_POR_UMBRAL_VENCIMIENTO = {90: "info", 60: "advertencia", 30: "critico"}
UMBRAL_FACTURA_PROXIMA_DIAS = 7
# Dias de mora que se toleran antes de alertar como critico (seccion 10.2:
# "un cliente supere el limite de dias de mora permitido"). Ajustable.
UMBRAL_DIAS_MORA_PERMITIDO = 60
# Mora a partir de la cual la cartera de un contrato activo es critica.
UMBRAL_DIAS_CARTERA_CRITICA = 90
# Dias minimos esperados entre dos entregas de toner al mismo equipo.
# Valor de partida razonable, no un dato del documento de requerimientos, se ajusta si se tiene una referencia real de rendimiento de toner.
UMBRAL_DIAS_ENTREGA_TONER = 20
UMBRAL_FALLAS_RECURRENTES = 3       # correctivos acumulados por equipo para alertar
UMBRAL_FALLAS_CRITICO = 5
UMBRAL_DIAS_SIN_PREVENTIVO = 180    # equipo instalado sin preventivo 'realizado' en este lapso
# Paso 22. Valores de partida (el documento no da cifras); se ajustan aqui.
UMBRAL_DIAS_EN_REPARACION = 15      # equipo en reparacion mas de estos dias
UMBRAL_DIAS_REPARACION_CRITICO = 30
FACTOR_CONSUMO_SUPERIOR = 1.5       # consumo del mes > 1.5 veces el promedio
MIN_CONSUMOS_PROMEDIO = 3           # lecturas previas minimas para tener promedio
MAX_CONSUMOS_PROMEDIO = 6           # se promedian las ultimas 6
UMBRAL_DIAS_SIN_AJUSTE_TARIFA = 365  # contrato activo sin cambio de tarifa en este lapso
PORCENTAJE_COSTO_TECNICO_MAXIMO = 30 # costos tecnicos del mes sobre el ingreso sin IVA
CAMPOS_TARIFA = (
    "valor_mensual_base", "valor_pagina_adicional_bn", "valor_pagina_adicional_color", "valor_escaneo_adicional",
)
PORCENTAJE_MINIMO_RENDIMIENTO = 0.5 # toner que rinde menos del 50% de lo esperado
DIAS_TONER_RESPALDO = 60            # entregas por respaldo en sitio de los ultimos 60 dias

# Tipo de alerta -> tipo de datos que hay que poder LEER para verla (paso 22).
# Las alertas que no aparecen aqui (tecnicas, de contratos, de lecturas) las ven todos.
_PREFIJOS_POR_TIPO_DATOS = (
    (("factura_", "paginas_adicionales_"), "facturacion"),
    (("cliente_", "contrato_cartera_", "compromiso_"), "cartera"),
    (("contrato_con_perdida", "contrato_baja_rentabilidad", "contrato_costos_tecnicos_", "rentabilidad_"), "rentabilidad"),
)

def _alerta(tipo, nivel, mensaje, referencia_id=None):
    return {
        "id": f"{tipo}:{referencia_id}",
        "tipo": tipo,
        "nivel": nivel,
        "mensaje": mensaje,
        "referencia_id": referencia_id,
    }


def _alertas_contratos(hoy):
    alertas = []
    contratos = ContratosRepositorio.obtener_todos()

    for c in contratos:
        if not c.fecha_fin:
            continue

        dias_restantes = (c.fecha_fin - hoy).days
        activo = (c.estado_contrato or "").strip().lower() == "activo"
        if not activo:
            continue

        if dias_restantes < 0:
            alertas.append(_alerta(
                "contrato_vencido", "critico",
                f"El contrato {c.numero_contrato} esta vencido desde hace {abs(dias_restantes)} dia(s).",
                c.id,
            ))
            continue

        # Aviso escalonado a 90, 60 y 30 dias (seccion 19). Se toma el tramo
        # mas cercano que aplique: con 45 dias restantes sale el aviso de 60.
        # Cada tramo es un tipo distinto para que descartar el aviso de 90
        # no oculte despues el de 60 ni el de 30.
        for umbral in sorted(UMBRAL_VENCIMIENTO_DIAS):
            if dias_restantes <= umbral:
                alertas.append(_alerta(
                    f"contrato_por_vencer_{umbral}", NIVEL_POR_UMBRAL_VENCIMIENTO[umbral],
                    f"El contrato {c.numero_contrato} vence en {dias_restantes} dia(s).",
                    c.id,
                ))
                break

    return alertas


def _alertas_facturacion(hoy):
    """Facturas vencidas o proximas a vencer que todavia tienen saldo (seccion
    10.2). Se usa el saldo calculado con los pagos: una factura con abonos sigue
    alertando por lo que falta, y una pagada completa ya no alerta."""
    alertas = []

    for cuenta in cartera_por_factura(hoy, solo_con_saldo=True):
        if cuenta["dias_mora"] > 0:
            alertas.append(_alerta(
                "factura_vencida", "critico",
                f"La factura {cuenta['numero_factura']} esta vencida hace {cuenta['dias_mora']} dia(s) "
                f"con saldo de {cuenta['saldo']:,.0f}.",
                cuenta["factura_id"],
            ))
        elif cuenta["fecha_vencimiento"]:
            dias_para_vencer = (datetime.fromisoformat(cuenta["fecha_vencimiento"]) - hoy).days
            if dias_para_vencer <= UMBRAL_FACTURA_PROXIMA_DIAS:
                alertas.append(_alerta(
                    "factura_por_vencer", "advertencia",
                    f"La factura {cuenta['numero_factura']} vence en {max(dias_para_vencer, 0)} dia(s) "
                    f"con saldo de {cuenta['saldo']:,.0f}.",
                    cuenta["factura_id"],
                ))

    return alertas


def _alertas_cartera(hoy):
    """Alertas de cartera de la seccion 10.2, calculadas con facturas y pagos
    (antes salian de la tabla "cartera", que se llenaba a mano):
      - cliente con mas de una factura vencida;
      - cliente que supera los dias de mora permitidos;
      - cliente en mora (una factura vencida, dentro del limite);
      - contrato activo con cartera critica (factura con mas de 90 dias de mora);
      - compromiso de pago incumplido."""
    alertas = []

    resumen = cartera_por_cliente(hoy)
    for c in resumen:
        if not c["en_mora"]:
            continue
        if c["facturas_vencidas"] > 1:
            alertas.append(_alerta(
                "cliente_varias_facturas_vencidas", "critico",
                f"El cliente {c['cliente_id']} tiene {c['facturas_vencidas']} facturas vencidas "
                f"(saldo {c['saldo_pendiente']:,.0f}).",
                c["cliente_id"],
            ))
        if c["dias_mora_max"] > UMBRAL_DIAS_MORA_PERMITIDO:
            alertas.append(_alerta(
                "cliente_mora_excede_limite", "critico",
                f"El cliente {c['cliente_id']} lleva {c['dias_mora_max']} dias de mora "
                f"(limite permitido: {UMBRAL_DIAS_MORA_PERMITIDO}).",
                c["cliente_id"],
            ))
        if c["facturas_vencidas"] == 1 and c["dias_mora_max"] <= UMBRAL_DIAS_MORA_PERMITIDO:
            alertas.append(_alerta(
                "cliente_en_mora", "advertencia",
                f"El cliente {c['cliente_id']} tiene una factura vencida hace {c['dias_mora_max']} dia(s).",
                c["cliente_id"],
            ))

    contratos_activos = {c.id: c for c in ContratosRepositorio.obtener_activos()}
    contratos_criticos = {}
    for cuenta in cartera_por_factura(hoy, solo_con_saldo=True):
        if cuenta["contrato_id"] in contratos_activos and cuenta["dias_mora"] > UMBRAL_DIAS_CARTERA_CRITICA:
            contratos_criticos[cuenta["contrato_id"]] = max(
                contratos_criticos.get(cuenta["contrato_id"], 0), cuenta["dias_mora"]
            )
    for contrato_id, dias in contratos_criticos.items():
        alertas.append(_alerta(
            "contrato_cartera_critica", "critico",
            f"El contrato activo {contratos_activos[contrato_id].numero_contrato} tiene cartera "
            f"con {dias} dias de mora.",
            contrato_id,
        ))

    for compromiso in compromisos_evaluados(hoy):
        if compromiso["estado"] == INCUMPLIDO:
            alertas.append(_alerta(
                "compromiso_incumplido", "critico",
                f"El cliente {compromiso['cliente_id']} incumplio el compromiso de pagar "
                f"{compromiso['valor_comprometido']:,.0f} antes del {compromiso['fecha_compromiso'][:10]} "
                f"(pago {compromiso['valor_pagado']:,.0f}).",
                compromiso["id"],
            ))

    # Seccion 3.3: cliente con saldo pendiente mayor que su cupo de credito.
    cupos = {c.id: c.cupo_credito for c in ClientesRepositorio.obtener_todos() if c.cupo_credito is not None}
    for c in resumen:
        cupo = cupos.get(c["cliente_id"])
        if cupo is not None and c["saldo_pendiente"] > cupo:
            alertas.append(_alerta(
                "cliente_excede_cupo", "advertencia",
                f"El cliente {c['cliente_id']} debe {c['saldo_pendiente']:,.0f} y su cupo de credito "
                f"es {cupo:,.0f}.",
                c["cliente_id"],
            ))

    return alertas

def _periodo_mes_anterior(hoy):
    mes, anio = hoy.month - 1, hoy.year
    if mes == 0:
        mes, anio = 12, anio - 1
    return mes, anio


def _alertas_tarifas(hoy):
    """Seccion 15.4: contratos activos cuya tarifa no cambia hace mas de
    UMBRAL_DIAS_SIN_AJUSTE_TARIFA dias. El ultimo cambio sale del historial; si
    nunca se ha cambiado, cuenta desde el inicio del contrato. La referencia
    lleva los anios sin ajuste, para que descartarla no la oculte para siempre."""
    ultimo_cambio = {}
    with SessionLocal() as db:
        filas = db.query(Historial.entidad_id, Historial.fecha).filter(
            Historial.tipo_entidad == "contratos", Historial.accion == "actualizar",
            Historial.campo.in_(CAMPOS_TARIFA),
        )
        for contrato_id, fecha in filas:
            if fecha and fecha <= hoy:
                ultimo_cambio[contrato_id] = max(fecha, ultimo_cambio.get(contrato_id, fecha))

    alertas = []
    for c in ContratosRepositorio.obtener_activos():
        desde = max((f for f in (c.fecha_inicio, ultimo_cambio.get(c.id)) if f), default=None)
        dias = (hoy - desde).days if desde else 0
        if dias > UMBRAL_DIAS_SIN_AJUSTE_TARIFA:
            alertas.append(_alerta(
                "contrato_tarifa_desactualizada", "advertencia",
                f"El contrato {c.numero_contrato} lleva {dias} dias con la misma tarifa.",
                (dias // 365) * 100000 + c.id,
            ))
    return alertas


def _costos_tecnicos(registro):
    """Suma de los costos tecnicos del desglose guardado con la rentabilidad."""
    from Servicio.Informes_mensuales import TIPOS_COSTO_TECNICOS
    desglose = json.loads(registro.desglose_costos or "{}")
    return sum(desglose.get(tipo.value, 0) or 0 for tipo in TIPOS_COSTO_TECNICOS)


def _alertas_rentabilidad(hoy):
    """Alertas de rentabilidad (paso 11) sobre el ULTIMO MES CERRADO (el mes
    actual todavia no tiene todas sus facturas ni costos):
      - contrato con perdida (critico) o con rentabilidad baja (advertencia),
        segun la rentabilidad GUARDADA con el boton "Calcular y guardar mes".
        La referencia es el registro de rentabilidad, asi que descartar la
        alerta de un mes no oculta la del mes siguiente;
      - costos tecnicos por encima de PORCENTAJE_COSTO_TECNICO_MAXIMO del ingreso;
      - si ese mes aun no se ha guardado, un aviso para calcularlo."""
    mes, anio = _periodo_mes_anterior(hoy)
    periodo = f"{mes:02d}-{anio}"
    registros = RentabilidadRepositorio.obtener_por_periodo(periodo)

    if not registros:
        hay_contratos_activos = any(
            (c.estado_contrato or "").strip().lower() == "activo"
            for c in ContratosRepositorio.obtener_todos()
        )
        if not hay_contratos_activos:
            return []
        return [_alerta(
            "rentabilidad_mes_sin_calcular", "info",
            f"La rentabilidad de {periodo} no se ha calculado: usa \"Calcular y guardar mes\" en Rentabilidad.",
            anio * 100 + mes,
        )]

    alertas = []
    for r in registros:
        if r.clasificacion == "perdida":
            alertas.append(_alerta(
                "contrato_con_perdida", "critico",
                f"El contrato {r.contrato_id} dio perdida en {periodo} "
                f"(utilidad {r.ganancia or 0:,.0f}, margen {r.porcentaje_rentabilidad or 0:.1f}%).",
                r.id,
            ))
        elif r.clasificacion == "baja":
            alertas.append(_alerta(
                "contrato_baja_rentabilidad", "advertencia",
                f"El contrato {r.contrato_id} tuvo rentabilidad baja en {periodo} "
                f"(margen {r.porcentaje_rentabilidad or 0:.1f}%).",
                r.id,
            ))
        tecnicos = _costos_tecnicos(r)
        if r.ingresos and tecnicos > r.ingresos * PORCENTAJE_COSTO_TECNICO_MAXIMO / 100:
            alertas.append(_alerta(
                "contrato_costos_tecnicos_altos", "advertencia",
                f"Los costos tecnicos del contrato {r.contrato_id} en {periodo} fueron {tecnicos:,.0f}, "
                f"el {tecnicos / r.ingresos:.0%} de su ingreso (esperado: hasta {PORCENTAJE_COSTO_TECNICO_MAXIMO}%).",
                r.id,
            ))
    return alertas


def _alertas_toner():
    """Toner entregado con frecuencia inusual: dos entregas al mismo
    equipo separadas por menos de UMBRAL_DIAS_ENTREGA_TONER dias."""
    alertas = []
    entregas = EntregasTonerRepositorio.obtener_todos_ordenado_por_equipo()

    anterior_por_equipo = {}
    for e in entregas:
        anterior = anterior_por_equipo.get(e.equipo_id)

        if anterior and e.fecha_entrega and anterior.fecha_entrega:
            dias = (e.fecha_entrega - anterior.fecha_entrega).days
            if dias < UMBRAL_DIAS_ENTREGA_TONER:
                alertas.append(_alerta(
                    "toner_frecuencia_inusual", "advertencia",
                    f"El equipo {e.equipo_id} recibio dos entregas de toner "
                    f"con solo {dias} dia(s) de diferencia.",
                    e.id,
                ))

        anterior_por_equipo[e.equipo_id] = e

    return alertas

def _alertas_equipos():
    """Equipos instalados sin contrato activo que los referencie, y
    equipos disponibles sin uso (creados hace mas de 90 dias y aun
    'disponible').

    'Con contrato activo' se arma con dos fuentes, para no generar falsos
    positivos mientras se migra a multiequipo (ver migrar_contratos_multiequipo.py):
      - contrato_equipos: la fuente de verdad nueva (multiequipo).
      - Contratos.equipo_id: el campo legado de contratos que aun no se migraron.
    """
    alertas = []
    equipos = EquiposRepositorio.obtener_todos()

    asignaciones_activas = ContratoEquipoRepositorio.obtener_todos_activos()
    equipos_con_contrato = {a.equipo_id for a in asignaciones_activas}

    contratos_activos = ContratosRepositorio.obtener_activos()
    equipos_con_contrato |= {c.equipo_id for c in contratos_activos if c.equipo_id}

    hoy = datetime.utcnow()

    for e in equipos:
        estado = (e.estado_equipo or "").strip().lower()

        if estado == "instalado" and e.id not in equipos_con_contrato:
            alertas.append(_alerta(
                "equipo_sin_contrato", "advertencia",
                f"El equipo {e.numero_serie} figura instalado pero no tiene contrato activo asociado.",
                e.id,
            ))

        if estado == "disponible" and e.fecha_creacion and (hoy - e.fecha_creacion).days > 90:
            alertas.append(_alerta(
                "equipo_sin_uso", "info",
                f"El equipo {e.numero_serie} lleva mas de 90 dias disponible sin asignar.",
                e.id,
            ))

    return alertas


def _alertas_lecturas():
    #Lecturas pendientes (sin tomar, sin validar u observadas) y lecturas inconsistentes (contador actual menor al de la lectura anterior
    #del mismo equipo, revisado por separado para blanco y negro, color y escaner). Para la primera lectura de un equipo, se compara contra
    #Equipos.contador_inicial_* en vez de saltarse el chequeo -- misma regla que ya usa FacturacionAutomatica._contador_anterior para el
    #primer periodo de un contrato. El escaner es opcional: si no hay contador anterior de escaner no se compara.
    alertas = []
    lecturas = LecturasRepositorio.obtener_todos_ordenado_por_equipo()

    anterior_por_equipo = {}
    for l in lecturas:
        estado = (l.estado_lectura or "").strip().lower()
        if estado == "pendiente":
            alertas.append(_alerta(
                "lectura_pendiente", "advertencia",
                f"Lectura pendiente de tomar para el equipo {l.equipo_id} (periodo {l.periodo or 'sin periodo'}).",
                l.id,
            ))
        elif estado == "registrada":
            alertas.append(_alerta(
                "lectura_sin_validar", "info",
                f"La lectura {l.id} del equipo {l.equipo_id} (periodo {l.periodo or 'sin periodo'}) "
                "esta registrada y falta validarla para poder facturar.",
                l.id,
            ))
        elif estado == "observada":
            alertas.append(_alerta(
                "lectura_observada", "advertencia",
                f"La lectura {l.id} del equipo {l.equipo_id} fue observada: "
                f"{l.motivo_observacion or 'sin motivo'}. Corrigela para volver a validarla.",
                l.id,
            ))

        if l.equipo_id in anterior_por_equipo:
            anteriores = anterior_por_equipo[l.equipo_id]
        else:
            equipo = EquiposRepositorio.obtener_por_id(l.equipo_id)
            anteriores = (
                equipo.contador_inicial_bn if equipo else None,
                equipo.contador_inicial_color if equipo else None,
                equipo.contador_inicial_escaner if equipo else None,
            )

        for nombre, actual, anterior in (
            ("B/N", l.contador_bn, anteriores[0]),
            ("color", l.contador_color, anteriores[1]),
            ("escaner", l.contador_escaner, anteriores[2]),
        ):
            if anterior is not None and actual is not None and actual < anterior:
                alertas.append(_alerta(
                    "lectura_inconsistente", "critico",
                    f"El contador {nombre} del equipo {l.equipo_id} bajo respecto a la lectura anterior.",
                    l.id,
                ))

        anterior_por_equipo[l.equipo_id] = (
            l.contador_bn,
            l.contador_color,
            # Si esta lectura no trae escaner, se sigue comparando contra el ultimo conocido.
            l.contador_escaner if l.contador_escaner is not None else anteriores[2],
        )
    return alertas


def _alertas_mantenimiento_correctivo():
    """Equipos con fallas recurrentes: cuenta correctivos (tabla correctivos,
    paso 18) acumulados por equipo. No filtra por periodo:
    'recurrente' se evalua sobre el historial completo del equipo."""
    alertas = []
    conteo_por_equipo = {}
    for s in correctivos():
        if not s.equipo_id:
            continue
        conteo_por_equipo[s.equipo_id] = conteo_por_equipo.get(s.equipo_id, 0) + 1

    for equipo_id, cantidad in conteo_por_equipo.items():
        if cantidad < UMBRAL_FALLAS_RECURRENTES:
            continue
        nivel = "critico" if cantidad >= UMBRAL_FALLAS_CRITICO else "advertencia"
        alertas.append(_alerta(
            "equipo_fallas_recurrentes", nivel,
            f"El equipo {equipo_id} acumula {cantidad} correctivo(s) registrados.",
            equipo_id,
        ))

    return alertas


def _alertas_mantenimiento_preventivo(hoy):
    """Preventivos programados que ya vencieron sin marcarse 'realizado' ni
    'cancelado', y equipos instalados sin ningun preventivo 'realizado' en
    los ultimos UMBRAL_DIAS_SIN_PREVENTIVO dias."""
    alertas = []

    vencidos = MantenimientosPreventivosRepositorio.obtener_vencidos_sin_realizar(hoy)
    for m in vencidos:
        alertas.append(_alerta(
            "preventivo_vencido", "advertencia",
            f"El preventivo del equipo {m.equipo_id} programado para "
            f"{m.fecha_programada.strftime('%d/%m/%Y')} no se ha realizado.",
            m.id,
        ))

    equipos = EquiposRepositorio.obtener_todos()
    todos_preventivos = MantenimientosPreventivosRepositorio.obtener_todos()

    ultima_realizada_por_equipo = {}
    for m in todos_preventivos:
        if m.estado != "realizado" or not m.fecha_realizada:
            continue
        actual = ultima_realizada_por_equipo.get(m.equipo_id)
        if not actual or m.fecha_realizada > actual:
            ultima_realizada_por_equipo[m.equipo_id] = m.fecha_realizada

    for e in equipos:
        if (e.estado_equipo or "").strip().lower() != "instalado":
            continue
        ultima = ultima_realizada_por_equipo.get(e.id)
        dias_sin_preventivo = (hoy - ultima).days if ultima else None

        if ultima is None or dias_sin_preventivo > UMBRAL_DIAS_SIN_PREVENTIVO:
            detalle = (
                f"lleva {dias_sin_preventivo} dia(s) sin preventivo" if ultima
                else "no tiene preventivos registrados"
            )
            alertas.append(_alerta(
                "equipo_sin_preventivo", "advertencia",
                f"El equipo {e.numero_serie} esta instalado y {detalle}.",
                e.id,
            ))

    return alertas

def _alertas_stock():
    #Stock bajo de consumibles (seccion 12.3): compara el stock del catalogo (TipoInsumo.stock_disponible, paso 20) contra su
    #stock_minimo. Un consumible sin minimo (None o 0) o descontinuado no genera alerta: no hay con que comparar o ya no se repone.
    alertas = []
    for tipo in TiposInsumoRepositorio.obtener_todos():
        minimo = tipo.stock_minimo or 0
        if minimo <= 0 or (tipo.estado or "") == "descontinuado":
            continue

        disponible = tipo.stock_disponible or 0
        if disponible >= minimo:
            continue

        nivel = "critico" if disponible <= 0 else "advertencia"
        referencia = f" ({tipo.referencia})" if tipo.referencia else ""
        alertas.append(_alerta(
            "stock_bajo", nivel,
            f"El consumible '{tipo.nombre}'{referencia} tiene {disponible:g} unidad(es) disponible(s) "
            f"(minimo definido: {minimo:g}).",
            tipo.id,
        ))

    return alertas

def _alertas_tiempos_servicio():
    #Paso 17 (seccion 6.4): correctivos abiertos que ya pasaron, o estan por pasar, el tiempo de respuesta o de solucion
    #comprometido en el contrato. La referencia es el correctivo (servicio), asi que al atenderlo o solucionarlo la alerta se va sola.
    alertas = []
    for t in tiempos_de_casos(correctivos()):
        if t["estado_caso"] and t["estado_caso"].strip().lower() == "cerrado":
            continue
        equipo = f"equipo {t['equipo_id']}" if t["equipo_id"] else "sin equipo"
        if t["respuesta_vencida"]:
            alertas.append(_alerta(
                "respuesta_vencida", "critico",
                f"El correctivo {t['servicio_id']} ({equipo}, contrato {t['contrato_id']}) no se ha atendido y "
                f"ya paso el tiempo de respuesta comprometido de {t['tiempo_respuesta_comprometido']} h.",
                t["servicio_id"],
            ))
        elif t["solucion_vencida"]:
            alertas.append(_alerta(
                "solucion_vencida", "critico",
                f"El correctivo {t['servicio_id']} ({equipo}, contrato {t['contrato_id']}) no se ha solucionado y "
                f"ya paso el tiempo de solucion comprometido de {t['tiempo_solucion_comprometido']} h.",
                t["servicio_id"],
            ))
        elif t["respuesta_por_vencer"] or t["solucion_por_vencer"]:
            tramo = "respuesta" if t["respuesta_por_vencer"] else "solucion"
            limite = t["limite_respuesta"] if t["respuesta_por_vencer"] else t["limite_solucion"]
            alertas.append(_alerta(
                "tiempo_servicio_por_vencer", "advertencia",
                f"El correctivo {t['servicio_id']} ({equipo}, contrato {t['contrato_id']}) esta por pasar el "
                f"tiempo de {tramo} comprometido (limite {limite[:16].replace('T', ' ')}).",
                t["servicio_id"],
            ))
    return alertas


def _limites_mes(mes, anio):
    inicio = datetime(anio, mes, 1)
    fin = datetime(anio + 1, 1, 1) if mes == 12 else datetime(anio, mes + 1, 1)
    return inicio, fin


def _contrato_vigente_en(c, inicio, fin):
    if (c.estado_contrato or "").strip().lower() != "activo":
        return False
    if c.fecha_inicio and c.fecha_inicio >= fin:
        return False
    if c.fecha_fin and c.fecha_fin < inicio:
        return False
    return True


def _adicionales_de(calculo):
    return round(
        (calculo.get("valor_adicional_bn") or 0)
        + (calculo.get("valor_adicional_color") or 0)
        + (calculo.get("valor_adicional_escaneo") or 0), 2)


def _alertas_facturacion_pendiente(hoy):
    """Seccion 19, sobre el ULTIMO MES CERRADO:
      - factura_pendiente_emitir: contrato vigente ese mes sin factura (no anulada);
      - paginas_adicionales_sin_facturar: la factura existe pero cobra menos
        adicionales de los que salen de las lecturas del periodo.
    La referencia de la primera combina mes y contrato, para que descartar la
    alerta de un mes no oculte la del mes siguiente."""
    mes, anio = _periodo_mes_anterior(hoy)
    periodo = f"{mes:02d}-{anio}"
    inicio, fin = _limites_mes(mes, anio)

    facturas_por_contrato = {}
    for f in FacturacionRepositorio.obtener_por_periodo(periodo):
        estado = f.estado_factura.value if hasattr(f.estado_factura, "value") else f.estado_factura
        if estado == "anulada" or not f.contrato_id:
            continue
        facturas_por_contrato.setdefault(f.contrato_id, []).append(f)

    contratos_con_lectura = {
        l.contrato_id for l in LecturasRepositorio.obtener_todos()
        if l.periodo == periodo and l.contrato_id
        and (l.estado_lectura or "").strip().lower() != "pendiente"
    }

    alertas = []
    for c in ContratosRepositorio.obtener_todos():
        if not _contrato_vigente_en(c, inicio, fin):
            continue
        facturas = facturas_por_contrato.get(c.id)
        calculo = calcular_facturacion(c.id, periodo) if c.id in contratos_con_lectura else None
        adicionales = _adicionales_de(calculo) if calculo else 0

        if not facturas:
            detalle = f" Hay {adicionales:,.0f} en paginas adicionales por cobrar." if adicionales > 0 else ""
            alertas.append(_alerta(
                "factura_pendiente_emitir", "advertencia",
                f"El contrato {c.numero_contrato} no tiene factura de {periodo}.{detalle}",
                ((anio - 2000) * 12 + mes) * 100000 + c.id,
            ))
            continue

        if adicionales <= 0:
            continue
        cobrado = sum(
            (f.valor_adicionales_bn or 0) + (f.valor_adicionales_color or 0) + (f.valor_adicionales_escaneo or 0)
            for f in facturas
        )
        if adicionales - cobrado > 1:
            alertas.append(_alerta(
                "paginas_adicionales_sin_facturar", "advertencia",
                f"El contrato {c.numero_contrato} tiene {adicionales - cobrado:,.0f} en paginas adicionales "
                f"de {periodo} sin facturar (lecturas: {adicionales:,.0f}, facturado: {cobrado:,.0f}).",
                facturas[0].id,
            ))
    return alertas


def _inicio_reparacion(equipo, cambios_estado, respaldos, correctivos_abiertos):
    """Desde cuando esta en reparacion: el ultimo cambio de estado registrado en
    el historial; si no hay, el respaldo activo; si no, el correctivo abierto
    mas antiguo. None si no hay como saberlo (no se inventa una fecha)."""
    cambio = cambios_estado.get(equipo.id)
    if cambio:
        return cambio
    respaldo = respaldos.get(equipo.id)
    if respaldo:
        return respaldo
    return correctivos_abiertos.get(equipo.id)


def _alertas_equipos_en_reparacion(hoy):
    """Seccion 19: equipo en reparacion por mas de UMBRAL_DIAS_EN_REPARACION dias."""
    equipos = [e for e in EquiposRepositorio.obtener_todos()
               if (e.estado_equipo or "").strip().lower() == "en_reparacion"]
    if not equipos:
        return []
    ids = {e.id for e in equipos}

    db = SessionLocal()
    try:
        filas = (db.query(Historial)
                 .filter(Historial.tipo_entidad == "equipos", Historial.campo == "estado_equipo",
                         Historial.entidad_id.in_(ids))
                 .order_by(Historial.fecha).all())
    finally:
        db.close()
    cambios_estado = {}
    for h in filas:
        if (h.valor_nuevo or "").strip().lower() == "en_reparacion":
            cambios_estado[h.entidad_id] = h.fecha
        else:
            cambios_estado.pop(h.entidad_id, None)

    respaldos = {}
    for r in EquiposRespaldoRepositorio.obtener_activas():
        if r.equipo_principal_id in ids and r.fecha_instalacion:
            previo = respaldos.get(r.equipo_principal_id)
            respaldos[r.equipo_principal_id] = min(previo, r.fecha_instalacion) if previo else r.fecha_instalacion

    abiertos = {}
    for c in CorrectivosRepositorio.obtener_todos():
        if c.equipo_id not in ids or (c.estado_caso or "abierto").strip().lower() in ("cerrado", "solucionado", "anulado"):
            continue
        fecha = c.fecha_solicitud or c.fecha_creacion
        if fecha:
            previo = abiertos.get(c.equipo_id)
            abiertos[c.equipo_id] = min(previo, fecha) if previo else fecha

    alertas = []
    for e in equipos:
        desde = _inicio_reparacion(e, cambios_estado, respaldos, abiertos)
        if not desde:
            continue
        dias = (hoy - desde).days
        if dias > UMBRAL_DIAS_EN_REPARACION:
            alertas.append(_alerta(
                "equipo_en_reparacion_prolongada",
                "critico" if dias > UMBRAL_DIAS_REPARACION_CRITICO else "advertencia",
                f"El equipo {e.numero_serie} lleva {dias} dia(s) en reparacion.",
                e.id,
            ))
    return alertas


def _total_paginas(bn, color):
    return (bn or 0) + (color or 0)


def _alertas_consumo_superior():
    """Seccion 19: el consumo de la ultima lectura de un equipo supera en
    FACTOR_CONSUMO_SUPERIOR veces el promedio de sus consumos anteriores. Las
    lecturas pendientes (sin contador) no cuentan, ni los consumos negativos
    (esos ya salen como lectura_inconsistente)."""
    por_equipo = {}
    for l in LecturasRepositorio.obtener_todos_ordenado_por_equipo():
        if (l.estado_lectura or "").strip().lower() == "pendiente":
            continue
        por_equipo.setdefault(l.equipo_id, []).append(l)

    alertas = []
    for equipo_id, lecturas in por_equipo.items():
        if len(lecturas) < MIN_CONSUMOS_PROMEDIO + 2:
            continue
        consumos = []
        for previa, actual in zip(lecturas, lecturas[1:]):
            consumos.append((actual, _total_paginas(actual.contador_bn, actual.contador_color)
                             - _total_paginas(previa.contador_bn, previa.contador_color)))
        ultima, consumo = consumos[-1]
        anteriores = [c for _, c in consumos[:-1] if c >= 0][-MAX_CONSUMOS_PROMEDIO:]
        if consumo <= 0 or len(anteriores) < MIN_CONSUMOS_PROMEDIO:
            continue
        promedio = sum(anteriores) / len(anteriores)
        if promedio > 0 and consumo > promedio * FACTOR_CONSUMO_SUPERIOR:
            alertas.append(_alerta(
                "consumo_superior_promedio", "advertencia",
                f"El equipo {equipo_id} consumio {consumo:,} paginas en {ultima.periodo or 'su ultima lectura'}, "
                f"{consumo / promedio:.1f} veces su promedio ({promedio:,.0f}).",
                ultima.id,
            ))
    return alertas


def _rendimiento_esperado(equipo):
    """Paginas que deberia rendir un toner en ese equipo. Si estan los dos
    rendimientos (original y generico) se toma el menor, para no alertar por
    usar generico."""
    valores = [v for v in (equipo.rend_orig, equipo.rend_gen) if v and v > 0]
    return min(valores) if valores else None


def _alertas_toner_consumo(hoy):
    """Seccion 12.3:
      - toner_bajo_rendimiento: entre dos entregas de toner al mismo equipo se
        imprimieron menos del 50% de las paginas que debia rendir lo entregado
        la vez anterior (contadores de la entrega y rendimiento del equipo);
      - toner_respaldo_en_sitio: toner dejado como respaldo (motivo "respaldo")
        en los ultimos DIAS_TONER_RESPALDO dias, para que se controle."""
    equipos = {e.id: e for e in EquiposRepositorio.obtener_todos()}
    tipos = {t.id: t for t in TiposInsumoRepositorio.obtener_todos()}
    alertas = []
    anterior_por_equipo = {}

    for e in EntregasTonerRepositorio.obtener_todos_ordenado_por_equipo():
        tipo = tipos.get(e.tipo_insumo_id)
        if tipo and (tipo.tipo_consumible or "toner").strip().lower() != "toner":
            continue

        if "respaldo" in (e.motivo or "").strip().lower() and e.fecha_entrega \
                and (hoy - e.fecha_entrega).days <= DIAS_TONER_RESPALDO:
            alertas.append(_alerta(
                "toner_respaldo_en_sitio", "info",
                f"Se dejo toner de respaldo en sitio para el equipo {e.equipo_id} "
                f"el {e.fecha_entrega:%Y-%m-%d} ({e.cantidad or 1:g} unidad(es)).",
                e.id,
            ))

        if e.contador_bn is None and e.contador_color is None:
            continue
        anterior = anterior_por_equipo.get(e.equipo_id)
        anterior_por_equipo[e.equipo_id] = e
        equipo = equipos.get(e.equipo_id)
        rendimiento = _rendimiento_esperado(equipo) if equipo else None
        if not anterior or not rendimiento:
            continue
        paginas = _total_paginas(e.contador_bn, e.contador_color) - _total_paginas(anterior.contador_bn, anterior.contador_color)
        esperado = rendimiento * (anterior.cantidad or 1)
        if 0 <= paginas < esperado * PORCENTAJE_MINIMO_RENDIMIENTO:
            alertas.append(_alerta(
                "toner_bajo_rendimiento", "advertencia",
                f"El toner entregado al equipo {e.equipo_id} rindio {paginas:,} paginas "
                f"de {esperado:,.0f} esperadas ({paginas / esperado:.0%}).",
                e.id,
            ))
    return alertas


def _tipo_datos_de_alerta(tipo):
    for prefijos, tipo_datos in _PREFIJOS_POR_TIPO_DATOS:
        if tipo.startswith(prefijos):
            return tipo_datos
    return None


def tipo_visible_para(tipo, usuario):
    if usuario is None:
        return True
    tipo_datos = _tipo_datos_de_alerta(tipo)
    if tipo_datos is None:
        return True
    from Modulos.Permisos import puede_leer
    return puede_leer(tipo_datos, usuario)


def generar_alertas(incluir_descartadas=False, usuario=None):
    hoy = datetime.utcnow()

    alertas = (
        _alertas_contratos(hoy)
        + _alertas_facturacion(hoy)
        + _alertas_cartera(hoy)
        + _alertas_rentabilidad(hoy)
        + _alertas_tarifas(hoy)
        + _alertas_equipos()
        + _alertas_lecturas()
        + _alertas_toner()
        + _alertas_mantenimiento_correctivo()
        + _alertas_tiempos_servicio()
        + _alertas_mantenimiento_preventivo(hoy)
        + _alertas_stock()
        + _alertas_facturacion_pendiente(hoy)
        + _alertas_equipos_en_reparacion(hoy)
        + _alertas_consumo_superior()
        + _alertas_toner_consumo(hoy)
    )
    # Paso 22: cada rol ve solo las alertas de los datos que puede leer.
    alertas = [a for a in alertas if tipo_visible_para(a["tipo"], usuario)]

    estados_por_clave = {
        (estado.tipo, estado.referencia_id): estado for estado in AlertaEstadoRepositorio.obtener_todos()
    }

    for a in alertas:
        estado = estados_por_clave.get((a["tipo"], a["referencia_id"]))
        a["leida"] = bool(estado.leida) if estado else False
        a["guardada"] = bool(estado.guardada) if estado else False
        a["descartada"] = bool(estado.descartada) if estado else False

    if not incluir_descartadas:
        alertas = [a for a in alertas if not a["descartada"]]

    orden_nivel = {"critico": 0, "advertencia": 1, "info": 2}
    alertas.sort(key=lambda a: orden_nivel.get(a["nivel"], 3))

    return {
        "generado_en": hoy.isoformat(),
        "total": len(alertas),
        "criticas": sum(1 for a in alertas if a["nivel"] == "critico"),
        "alertas": alertas,
    }