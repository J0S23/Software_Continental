"""Informes mensuales (seccion 16 del documento de requerimientos).

Este modulo no tiene tabla propia: cada funcion lee los modelos que ya
existen (Facturacion, Cartera, Contratos, Equipos, Costos, Rentabilidad,
Lecturas, Clientes) y devuelve un diccionario simple listo para
convertir a JSON.

El consumo de paginas sale siempre del mismo calculo que la facturacion
(por periodo de la lectura, no por la fecha en que se tomo), para que un
informe nunca muestre paginas distintas a las que se cobran.
"""

import re
from datetime import datetime, timedelta

from base_de_datos import SessionLocal
from configuracion import MARGEN_MINIMO
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Modulos.enums import EstadoFactura, TipoCosto
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.EntregasTonerRepositorio import EntregasTonerRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Servicio.cartera_calculada import cartera_por_cliente, estado_cuenta_factura
from Servicio.compromisos_pago import INCUMPLIDO, PENDIENTE, compromisos_evaluados
from Servicio.calculos_iva import ingreso_sin_iva
from Servicio.filtro_empresa import factura_es_de, ids_contratos_de_empresa, normalizar_empresa
from Servicio.tiempos_servicio import correctivos as todos_los_correctivos, resumir, tiempos_de_casos

# Que tipos de costo cuentan como "costos tecnicos" para el informe tecnico.
TIPOS_COSTO_TECNICOS = [
    TipoCosto.MANO_OBRA,
    TipoCosto.DESPLAZAMIENTO,
    TipoCosto.REPUESTO,
    TipoCosto.MANTENIMIENTO_PREVENTIVO,
    TipoCosto.MANTENIMIENTO_CORRECTIVO,
    TipoCosto.REPARACION_MAYOR,
    TipoCosto.EQUIPO_RESPALDO,
]


def _parse_periodo(periodo):
    """Convierte 'MM-YYYY' (o 'YYYY-MM') en (mes, anio) como enteros."""
    # fullmatch con [0-9]: int() tambien acepta espacios y digitos de otros alfabetos.
    partes = periodo.replace("/", "-").split("-")
    if len(partes) != 2 or not all(re.fullmatch("[0-9]{1,4}", parte) for parte in partes):
        raise ValueError(f"Periodo invalido: '{periodo}'. Se espera formato 'MM-YYYY'.")

    primero, segundo = int(partes[0]), int(partes[1])
    # vino como YYYY-MM o como MM-YYYY
    mes, anio = (segundo, primero) if primero > 12 else (primero, segundo)
    if not 1 <= mes <= 12 or anio < 1:
        raise ValueError(f"Periodo invalido: '{periodo}'. El mes debe ir de 01 a 12.")
    return mes, anio


def _en_periodo(fecha, mes, anio):
    return bool(fecha) and fecha.month == mes and fecha.year == anio


def _es_activo(estado, valor="activo"):
    """Compara un estado guardado como texto libre sin importar mayusculas ni espacios."""
    return (estado or "").strip().lower() == valor


def informe_general(periodo, empresa=None):
    """Totales del mes: contratos/clientes/equipos, facturacion, cartera,
    costos, utilidad, margen, paginas, rentabilidad por contrato,
    mantenimientos, alertas y recomendaciones.

    empresa (opcional): solo lo financiero de esa empresa facturadora
    (facturas, recaudo, cartera, contratos, costos y rentabilidad). Equipos,
    toner y mantenimientos son operativos y no se filtran. Ver
    Servicio/filtro_empresa.py."""
    # Import local: RentabilidadAutomatica -> FacturacionAutomatica importa
    # _parse_periodo de este modulo, asi que arriba seria un import circular.
    from Servicio.RentabilidadAutomatica import BAJA, PARA_FINALIZAR, PARA_RENEGOCIAR, PERDIDA, calcular_mes

    mes, anio = _parse_periodo(periodo)
    empresa = normalizar_empresa(empresa)

    contratos_todos = ContratosRepositorio.obtener_todos()
    clientes = ClientesRepositorio.obtener_todos()
    equipos = EquiposRepositorio.obtener_todos()
    facturas_periodo = FacturacionRepositorio.obtener_por_periodo(periodo)
    # Las facturas anuladas no cuentan como facturado ni como ingreso (paso 21;
    # rentabilidad y cartera ya las dejaban por fuera).
    facturas = [f for f in facturas_periodo
                if factura_es_de(f, empresa) and f.estado_factura != EstadoFactura.ANULADA]
    ids_contratos = ids_contratos_de_empresa(contratos_todos, facturas_periodo, empresa)
    contratos = [c for c in contratos_todos if c.id in ids_contratos]
    costos = [c for c in CostosRepositorio.obtener_por_periodo(periodo)
              if empresa is None or c.contrato_id in ids_contratos]
    entregas_toner = EntregasTonerRepositorio.obtener_por_periodo(periodo)

    facturado_mes = sum(f.total_facturado or 0 for f in facturas)
    # Recaudo real del mes: pagos RECIBIDOS en el mes (por fecha de pago), sin
    # importar de que periodo es la factura. Antes se sumaban las facturas del
    # periodo marcadas "pagada", que no dice cuanto dinero entro ni cuando.
    pagos_mes = PagosRepositorio.obtener_por_mes(mes, anio)
    if empresa is not None:
        ids_facturas_empresa = {
            f.id for f in FacturacionRepositorio.obtener_todos() if f.empresa_factura == empresa
        }
        pagos_mes = [p for p in pagos_mes if p.factura_id in ids_facturas_empresa]
    recaudado_mes = sum(p.valor or 0 for p in pagos_mes)
    costos_mes = sum(c.valor_total or 0 for c in costos)
    toneres_entregados = sum(e.cantidad or 0 for e in entregas_toner)

    # Utilidad y margen del MES COMPLETO: ingresos de todas las facturas del
    # periodo menos todos los costos del periodo. Antes se tomaba el ultimo
    # registro de Rentabilidad del periodo, que es el de UN solo contrato, y
    # se mostraba como si fuera la utilidad de toda la empresa.
    # El ingreso se toma SIN IVA (el IVA no es de la empresa, se le paga a la
    # DIAN), igual que pide la formula 15.2 del documento.
    ingresos_sin_iva = sum(ingreso_sin_iva(f) for f in facturas)
    utilidad_bruta = ingresos_sin_iva - costos_mes
    margen_promedio = (utilidad_bruta / ingresos_sin_iva * 100) if ingresos_sin_iva else 0

    # Cartera calculada con facturas y pagos (Servicio/cartera_calculada.py):
    # saldo de todas las facturas no anuladas, a hoy. Antes salia de la tabla
    # "cartera", que se llenaba a mano.
    resumen_cartera = cartera_por_cliente(empresa=empresa)
    cartera_pendiente = sum(c["saldo_pendiente"] for c in resumen_cartera)

    hoy = datetime.utcnow()
    limite = hoy + timedelta(days=60)
    contratos_activos = [c for c in contratos if _es_activo(c.estado_contrato)]
    clientes_activos = [
        c for c in clientes
        if c.estado_cliente is not None and c.estado_cliente.value == "activo"
    ]
    if empresa is not None:
        # Con filtro: clientes activos que tienen contrato con esa empresa.
        ids_clientes = {c.cliente_id for c in contratos}
        clientes_activos = [c for c in clientes_activos if c.id in ids_clientes]

    # Rentabilidad por contrato (paso 10), calculada en vivo: no depende de que
    # alguien haya guardado el mes. Tambien da las paginas producidas.
    rentabilidad_mes = calcular_mes(periodo, empresa=empresa)
    resumen_rentabilidad = rentabilidad_mes["resumen"]
    contratos_baja = [
        {
            "contrato_id": c["contrato_id"],
            "cliente_id": c["cliente_id"],
            "margen": c["margen"],
            "utilidad_bruta": c["utilidad_bruta"],
            "clasificacion": c["clasificacion"],
            "accion_sugerida": c["accion_sugerida"],
        }
        for c in rentabilidad_mes["contratos"]
        if c["clasificacion"] in (BAJA, PERDIDA)
    ]
    equipos_instalados = [e for e in equipos if _es_activo(e.estado_equipo, "instalado")]
    equipos_disponibles = [e for e in equipos if _es_activo(e.estado_equipo, "disponible")]
    equipos_en_reparacion = [e for e in equipos if _es_activo(e.estado_equipo, "en_reparacion")]

    contratos_por_vencer = [
        c for c in contratos_activos if c.fecha_fin and hoy <= c.fecha_fin <= limite
    ]
    # Seccion 18.2: contratos proximos a vencer, por tramo de dias.
    por_vencer_tramos = {"0-30 dias": 0, "31-60 dias": 0, "61-90 dias": 0}
    for c in contratos_activos:
        dias = (c.fecha_fin - hoy).days if c.fecha_fin and c.fecha_fin >= hoy else None
        if dias is not None and dias <= 90:
            tramo = "0-30 dias" if dias <= 30 else "31-60 dias" if dias <= 60 else "61-90 dias"
            por_vencer_tramos[tramo] += 1

    # Cliente en mora = tiene al menos una factura vencida con saldo.
    clientes_en_mora_ids = {c["cliente_id"] for c in resumen_cartera if c["en_mora"]}

    recomendaciones = []
    if contratos_baja:
        perdidas = sum(1 for c in contratos_baja if c["clasificacion"] == PERDIDA)
        recomendaciones.append(
            f"{len(contratos_baja)} contrato(s) con rentabilidad baja"
            + (f" ({perdidas} con perdida)" if perdidas else "")
            + ": revisar tarifas y costos."
        )
    por_accion = resumen_rentabilidad["por_accion"]
    if por_accion[PARA_RENEGOCIAR]:
        recomendaciones.append(f"{por_accion[PARA_RENEGOCIAR]} contrato(s) para renegociar: varios meses con margen bajo.")
    if por_accion[PARA_FINALIZAR]:
        recomendaciones.append(f"{por_accion[PARA_FINALIZAR]} contrato(s) para finalizar: varios meses seguidos con perdida.")
    if facturado_mes and margen_promedio < MARGEN_MINIMO:
        recomendaciones.append(
            f"Margen del mes por debajo del {MARGEN_MINIMO:g}%: revisar costos del periodo."
        )
    if clientes_en_mora_ids:
        recomendaciones.append(f"{len(clientes_en_mora_ids)} cliente(s) en mora: priorizar gestion de cobro.")
    if contratos_por_vencer:
        recomendaciones.append(f"{len(contratos_por_vencer)} contrato(s) vencen en los proximos 60 dias.")

    correctivos_mes = [
        s for s in todos_los_correctivos()
        if _en_periodo(s.fecha_solicitud or s.fecha_creacion, mes, anio)
    ]
    todos_los_preventivos = MantenimientosPreventivosRepositorio.obtener_todos()
    preventivos_mes = [p for p in todos_los_preventivos if p.periodo == periodo]
    conteo_fallas_equipo_general = {}
    for c in correctivos_mes:
        if c.equipo_id:
            conteo_fallas_equipo_general[c.equipo_id] = conteo_fallas_equipo_general.get(c.equipo_id, 0) + 1
    equipos_fallas_recurrentes = [
        eid for eid, n in conteo_fallas_equipo_general.items() if n >= 3
    ]

    return {
        "periodo": periodo,
        "empresa": empresa.value if empresa else None,
        # Seccion 16.1: contratos y clientes ACTIVOS (antes contaba todos,
        # incluidos finalizados, cancelados, prospectos e inactivos).
        "total_contratos": len(contratos_activos),
        "total_clientes": len(clientes_activos),
        # total_equipos sigue siendo el inventario completo; el desglose por
        # estado que pide el documento va en las tres claves siguientes.
        "total_equipos": len(equipos),
        "equipos_instalados": len(equipos_instalados),
        "equipos_disponibles": len(equipos_disponibles),
        "equipos_en_reparacion": len(equipos_en_reparacion),
        "facturado_mes": facturado_mes,
        # Seccion 9.2: cuanto de lo facturado es fijo y cuanto por paginas adicionales.
        "facturado_fijo": sum((f.valor_mensual_base or 0) + (f.otros_cargos or 0) for f in facturas),
        "facturado_adicionales": sum(
            (f.valor_adicionales_bn or 0) + (f.valor_adicionales_color or 0) + (f.valor_adicionales_escaneo or 0)
            for f in facturas
        ),
        "recaudado_mes": recaudado_mes,
        "cartera_pendiente": cartera_pendiente,
        "costos_mes": costos_mes,
        "utilidad_bruta": utilidad_bruta,
        "margen_promedio": margen_promedio,
        # Paginas producidas segun las lecturas de los contratos del mes.
        "paginas_bn": resumen_rentabilidad["paginas_bn"],
        "paginas_color": resumen_rentabilidad["paginas_color"],
        "paginas_producidas": resumen_rentabilidad["paginas_bn"] + resumen_rentabilidad["paginas_color"],
        "paginas_adicionales_bn": resumen_rentabilidad["paginas_adicionales_bn"],
        "paginas_adicionales_color": resumen_rentabilidad["paginas_adicionales_color"],
        "paginas_adicionales": (
            resumen_rentabilidad["paginas_adicionales_bn"] + resumen_rentabilidad["paginas_adicionales_color"]
        ),
        "contratos_sin_lectura": resumen_rentabilidad["contratos_sin_lectura"],
        "toneres_entregados": toneres_entregados,
        "preventivos_del_mes": len(preventivos_mes),
        "preventivos_realizados": sum(1 for p in todos_los_preventivos if _en_periodo(p.fecha_realizada, mes, anio)),
        "correctivos_del_mes": len(correctivos_mes),
        "contratos_por_vencer": len(contratos_por_vencer),
        "contratos_por_vencer_tramos": por_vencer_tramos,
        "contratos_baja_rentabilidad": len(contratos_baja),
        "detalle_baja_rentabilidad": contratos_baja,
        "rentabilidad_por_clasificacion": resumen_rentabilidad["por_clasificacion"],
        "contratos_por_accion": por_accion,
        "clientes_en_mora": len(clientes_en_mora_ids),
        "equipos_fallas_recurrentes": len(equipos_fallas_recurrentes),
        "recomendaciones": recomendaciones,
    }


def informe_por_cliente(periodo, cliente_id):
    """Contratos, facturacion, costos, utilidad y margen de un cliente en el periodo."""
    mes, anio = _parse_periodo(periodo)
    cliente = ClientesRepositorio.obtener_por_id(cliente_id)
    contratos_cliente = ContratosRepositorio.obtener_por_cliente(cliente_id)
    contratos_activos = [
        c for c in contratos_cliente if (c.estado_contrato or "").strip().lower() == "activo"
    ]
    facturas = FacturacionRepositorio.obtener_por_cliente(cliente_id, periodo)
    costos = CostosRepositorio.obtener_por_cliente(cliente_id, periodo)

    equipos_cliente = EquiposRepositorio.obtener_por_cliente(cliente_id)
    equipos_instalados = sum(
        1 for e in equipos_cliente if (e.estado_equipo or "").strip().lower() == "instalado"
    )

    # Consumo y adicionales: los mismos que cobra la factura de cada contrato.
    # Las paginas incluidas son de cada contrato y no se comparten entre ellos.
    # Import local: FacturacionAutomatica importa _parse_periodo de este modulo.
    from Servicio.FacturacionAutomatica import calcular_facturacion
    calculos = [c for c in (calcular_facturacion(contrato.id, periodo) for contrato in contratos_cliente) if c]
    consumo = sum(c["consumo_bn"] + c["consumo_color"] for c in calculos)
    paginas_adicionales = sum(c["paginas_adicionales_bn"] + c["paginas_adicionales_color"] for c in calculos)
    paginas_incluidas = sum(
        (c.paginas_bn_incluidas or 0) + (c.paginas_color_incluidas or 0) for c in contratos_activos
    )

    # Pagado y saldo de las facturas del periodo, segun los pagos registrados
    # (antes una factura contaba como pagada completa solo si estaba marcada asi).
    cuentas = [estado_cuenta_factura(f, PagosRepositorio.obtener_por_factura(f.id)) for f in facturas]
    facturado = sum(c["valor_facturado"] for c in cuentas)
    pagado = sum(c["valor_pagado"] for c in cuentas)
    saldo = sum(c["saldo"] for c in cuentas)
    costos_total = sum(c.valor_total or 0 for c in costos)
    # Utilidad sobre el ingreso SIN IVA (el IVA facturado no es ingreso de la empresa).
    ingresos = sum(ingreso_sin_iva(f) for f in facturas)
    utilidad = ingresos - costos_total
    margen = (utilidad / ingresos * 100) if ingresos else 0

    # Lo pactado hoy en los contratos activos (antes: la base de una sola factura).
    valor_mensual_contratado = sum(c.valor_mensual_base or 0 for c in contratos_activos)

    # Seccion 16.2, "novedades tecnicas": correctivos del mes y preventivos realizados.
    correctivos_mes = [
        c for c in todos_los_correctivos()
        if c.cliente_id == cliente_id and _en_periodo(c.fecha_solicitud or c.fecha_creacion, mes, anio)
    ]
    preventivos_realizados = [
        p for p in MantenimientosPreventivosRepositorio.obtener_todos()
        if p.cliente_id == cliente_id and _en_periodo(p.fecha_realizada, mes, anio)
    ]
    novedades = [
        f"Equipo {c.equipo_id}: {c.falla_reportada or 'falla sin detalle'} ({c.estado_caso or 'abierto'})"
        for c in correctivos_mes
    ]
    if preventivos_realizados:
        novedades.append(f"{len(preventivos_realizados)} preventivo(s) realizado(s)")

    # Import local por la misma razon que en informe_general (import circular).
    from Servicio.resumen_cliente import resumen_financiero_cliente
    financiero = resumen_financiero_cliente(cliente_id)

    return {
        "periodo": periodo,
        "cliente_id": cliente_id,
        "estado_general": cliente.estado_cliente.value if cliente and cliente.estado_cliente else None,
        "contratos_activos": len(contratos_activos),
        "equipos_instalados": equipos_instalados,
        "valor_mensual_contratado": valor_mensual_contratado,
        "consumo": consumo,
        "paginas_incluidas": paginas_incluidas,
        "paginas_adicionales": paginas_adicionales,
        "facturado": facturado,
        "pagado": pagado,
        "saldo": saldo,
        "costos": costos_total,
        "utilidad": utilidad,
        "margen": margen,
        "correctivos_del_mes": len(correctivos_mes),
        "preventivos_realizados": len(preventivos_realizados),
        "novedades_tecnicas": "; ".join(novedades) or "Sin novedades",
        # Seccion 3.3 (acumulado a hoy, no solo del periodo).
        "saldo_total_pendiente": financiero["saldo_total_pendiente"] if financiero else 0,
        "facturas_vencidas": financiero["facturas_vencidas"] if financiero else 0,
        "dias_promedio_pago": financiero["dias_promedio_pago"] if financiero else None,
        "comportamiento_pago": financiero["comportamiento_pago"] if financiero else None,
        "cupo_disponible": financiero["cupo_disponible"] if financiero else None,
        "contacto_principal": financiero["contacto_principal"] if financiero else None,
    }


def informe_por_equipo(periodo, equipo_id):
    #Datos tecnicos, consumo, costos y fallas de un equipo en el periodo.
    mes, anio = _parse_periodo(periodo)
    equipo = EquiposRepositorio.obtener_por_id(equipo_id)
    if not equipo:
        return None

    # Imports locales por el ciclo: estos modulos importan _parse_periodo de aqui.
    from Servicio.FacturacionAutomatica import _periodo_de_lectura
    from Servicio.comparativos import rentabilidad_de_equipo
    from Servicio.flujo_lecturas import calcular_consumos

    lecturas = [
        l for l in LecturasRepositorio.obtener_por_equipo(equipo_id)
        if _periodo_de_lectura(l) and _periodo_de_lectura(l) <= (anio, mes)
    ]
    lecturas.sort(key=lambda l: (_periodo_de_lectura(l), l.fecha_lectura or datetime.min, l.id))
    contador_actual_bn = lecturas[-1].contador_bn if lecturas else equipo.contador_inicial_bn
    contador_actual_color = lecturas[-1].contador_color if lecturas else equipo.contador_inicial_color

    # La ultima lectura del mes por contrato (el equipo pudo pasar de uno a otro).
    del_mes = {l.contrato_id: l for l in lecturas if _periodo_de_lectura(l) == (anio, mes)}
    consumos = [calcular_consumos(l)["contadores"] for l in del_mes.values()]
    consumo_mensual_bn = sum(c["bn"]["consumo"] for c in consumos) if consumos else None
    consumo_mensual_color = sum(c["color"]["consumo"] for c in consumos) if consumos else None

    financiero = rentabilidad_de_equipo(periodo, equipo_id) or {}
    costos = CostosRepositorio.obtener_por_equipo(equipo_id, periodo)
    costos_total = sum(c.valor_total or 0 for c in costos)

    correctivos_mes = [
        s for s in CorrectivosRepositorio.obtener_por_equipo(equipo_id)
        if _en_periodo(s.fecha_solicitud or s.fecha_creacion, mes, anio)
    ]
    preventivos_mes = [
        p for p in MantenimientosPreventivosRepositorio.obtener_por_equipo(equipo_id)
        if p.fecha_realizada and _en_periodo(p.fecha_realizada, mes, anio)
    ]

    return {
        "periodo": periodo,
        "equipo_id": equipo_id,
        "codigo": equipo.codigo_interno,
        "marca": equipo.marca,
        "modelo": equipo.modelo,
        "numero_serie": equipo.numero_serie,
        # Desbloqueado: Equipos.cliente_id/contrato_id ya existen en el modelo.
        "cliente_id": equipo.cliente_id,
        "contrato_id": equipo.contrato_id,
        "contador_actual_bn": contador_actual_bn,
        "contador_actual_color": contador_actual_color,
        "consumo_mensual_bn": consumo_mensual_bn,
        "consumo_mensual_color": consumo_mensual_color,
        # La factura es del contrato, no del equipo: el ingreso se reparte por
        # paginas entre sus equipos (igual que en los rankings).
        "ingreso_generado": financiero.get("ingreso"),
        "costos": costos_total,
        # Los del equipo mas su parte de los costos del contrato y la depreciacion.
        "costo_total": financiero.get("costo"),
        "utilidad": financiero.get("utilidad"),
        "rentabilidad": financiero.get("margen"),
        "numero_fallas": len(correctivos_mes),
        "mantenimientos_preventivos": len(preventivos_mes),
        "mantenimientos_correctivos": len(correctivos_mes),
        "estado_tecnico": equipo.estado_tecnico,
        "recomendacion": equipo.recomendacion_tecnica or None,
    }


def _recomendacion_cartera(datos, abiertos):
    """Seccion 16.4: que hacer con la cartera de un cliente segun su mora."""
    if not datos["saldo_pendiente"]:
        return "Sin saldo pendiente"
    if any(c["estado"] == INCUMPLIDO for c in abiertos):
        return "Contactar: incumplio un compromiso de pago"
    if datos["dias_mora_max"] <= 0:
        return "Al dia: sin accion"
    if abiertos:
        return "Hacer seguimiento al compromiso de pago vigente"
    if datos["dias_mora_max"] > 90:
        return "Escalar: evaluar suspension o cobro juridico"
    if datos["dias_mora_max"] > 30:
        return "Pactar un compromiso de pago"
    return "Enviar recordatorio de cobro"


def informe_cartera(periodo, empresa=None):
    """Cartera por cliente (seccion 16.4): facturas emitidas, pagadas y vencidas,
    saldo y dias de mora, calculados con facturas y pagos.

    La cartera es acumulada: muestra todo lo que se debe HOY, no solo lo
    facturado en el periodo (una factura de hace tres meses sin pagar sigue
    siendo cartera). El periodo queda en la respuesta como referencia del informe."""
    _parse_periodo(periodo)  # no filtra nada, pero va en el titulo y en el nombre del PDF
    compromisos_por_cliente = {}
    for compromiso in compromisos_evaluados():
        compromisos_por_cliente.setdefault(compromiso["cliente_id"], []).append(compromiso)

    # Sin compromiso abierto, responde el responsable de cartera del cliente.
    responsables = {c.id: c.responsable_cartera for c in ClientesRepositorio.obtener_todos()}

    clientes = []
    for datos in cartera_por_cliente(empresa=normalizar_empresa(empresa)):
        compromisos = compromisos_por_cliente.get(datos["cliente_id"], [])
        abiertos = [c for c in compromisos if c["estado"] in (PENDIENTE, INCUMPLIDO)]
        # Responsable del compromiso abierto mas proximo a vencer.
        abiertos.sort(key=lambda c: c["fecha_compromiso"] or "")
        clientes.append({
            "cliente_id": datos["cliente_id"],
            "facturas_emitidas": datos["facturas_emitidas"],
            "facturas_pagadas": datos["facturas_pagadas"],
            "facturas_vencidas": datos["facturas_vencidas"],
            "saldo_pendiente": datos["saldo_pendiente"],
            "dias_mora_max": datos["dias_mora_max"],
            "estado": datos["estado_cartera"],
            "compromisos_pago": len([c for c in abiertos if c["estado"] == PENDIENTE]),
            "compromisos_incumplidos": len([c for c in abiertos if c["estado"] == INCUMPLIDO]),
            "responsable_seguimiento": (
                (abiertos[0]["responsable_seguimiento"] if abiertos else None)
                or responsables.get(datos["cliente_id"])
            ),
            "recomendacion": _recomendacion_cartera(datos, abiertos),
        })
    clientes.sort(key=lambda c: c["saldo_pendiente"], reverse=True)

    return {
        "periodo": periodo,
        "clientes": clientes,
    }


def informe_tecnico(periodo):
    #Correctivos/preventivos del periodo, tiempos promedio, equipos con mas fallas, repuestos mas usados y costos tecnicos del periodo.
    mes, anio = _parse_periodo(periodo)

    correctivos = [
        s for s in todos_los_correctivos()
        if _en_periodo(s.fecha_solicitud or s.fecha_creacion, mes, anio)
    ]

    tiempos_respuesta = [
        (c.fecha_atencion - c.fecha_solicitud).days
        for c in correctivos if c.fecha_atencion and c.fecha_solicitud
    ]
    tiempos_solucion = [
        (c.fecha_solucion - c.fecha_solicitud).days
        for c in correctivos if c.fecha_solucion and c.fecha_solicitud
    ]

    conteo_fallas_equipo = {}
    for c in correctivos:
        if c.equipo_id:
            conteo_fallas_equipo[c.equipo_id] = conteo_fallas_equipo.get(c.equipo_id, 0) + 1
    equipos_con_mas_fallas = sorted(
        conteo_fallas_equipo.items(), key=lambda item: item[1], reverse=True
    )[:5]

    preventivos = MantenimientosPreventivosRepositorio.obtener_por_periodo(periodo)
    preventivos_por_estado = {}
    for p in preventivos:
        preventivos_por_estado[p.estado] = preventivos_por_estado.get(p.estado, 0) + 1

    costos_repuesto = CostosRepositorio.obtener_por_periodo_y_tipo(periodo, TipoCosto.REPUESTO)
    conteo_repuestos = {}
    for c in costos_repuesto:
        clave = (c.descripcion or "sin_descripcion").strip()
        conteo_repuestos[clave] = conteo_repuestos.get(clave, 0) + (c.cantidad or 0)
    repuestos_mas_usados = sorted(conteo_repuestos.items(), key=lambda item: item[1], reverse=True)[:5]

    costos_tecnicos = CostosRepositorio.obtener_por_periodo_y_tipos(periodo, TIPOS_COSTO_TECNICOS)
    costos_tecnicos_por_contrato = {}
    for c in costos_tecnicos:
        costos_tecnicos_por_contrato[c.contrato_id] = costos_tecnicos_por_contrato.get(
            c.contrato_id, 0
        ) + (c.valor_total or 0)

    return {
        "periodo": periodo,
        "correctivos_del_mes": len(correctivos),
        "preventivos_por_estado": preventivos_por_estado,
        "tiempo_promedio_respuesta": (sum(tiempos_respuesta) / len(tiempos_respuesta)) if tiempos_respuesta else None,
        "tiempo_promedio_solucion": (sum(tiempos_solucion) / len(tiempos_solucion)) if tiempos_solucion else None,
        # Paso 17: en horas y contra lo comprometido en cada contrato (seccion 6.4).
        "tiempos_servicio": resumir(tiempos_de_casos(correctivos)),
        "equipos_con_mas_fallas": [{"equipo_id": eid, "fallas": n} for eid, n in equipos_con_mas_fallas],
        "repuestos_mas_usados": [{"descripcion": desc, "cantidad": cant} for desc, cant in repuestos_mas_usados],
        "costos_tecnicos_por_contrato": costos_tecnicos_por_contrato,
    }