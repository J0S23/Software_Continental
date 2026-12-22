# Rentabilidad por contrato y periodo (seccion 15 del documento, paso 10 del plan).
# Requiere Facturacion y Costos cargados por contrato/periodo; las paginas
# producidas salen de las Lecturas (mismo calculo de consumo que la facturacion).

import calendar
import json
from datetime import datetime

from base_de_datos import SessionLocal
from configuracion import MARGEN_ALTO, MARGEN_MINIMO
from errores import ErrorDeNegocio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.RentabilidadRepositorio import RentabilidadRepositorio
from Servicio import costos_estandar
from Servicio.calculos_iva import ingreso_sin_iva
from Servicio.FacturacionAutomatica import calcular_facturacion
from Servicio.filtro_empresa import ids_contratos_de_empresa, normalizar_empresa

ALTA = "alta"
MEDIA = "media"
BAJA = "baja"
PERDIDA = "perdida"
SIN_DATOS = "sin_datos"
CLASIFICACIONES = [ALTA, MEDIA, BAJA, PERDIDA, SIN_DATOS]

# Seccion 15.3: ademas del margen, que hacer con el contrato. El documento no
# da la regla; esta es un punto de partida y se ajusta aqui.
EN_OBSERVACION = "en_observacion"
PARA_RENEGOCIAR = "para_renegociar"
PARA_FINALIZAR = "para_finalizar"
ACCIONES = [EN_OBSERVACION, PARA_RENEGOCIAR, PARA_FINALIZAR]
MESES_PARA_RENEGOCIAR = 2  # meses seguidos con rentabilidad baja o perdida
MESES_PARA_FINALIZAR = 3   # meses seguidos con perdida


def umbrales(margen_minimo=None, margen_alto=None):
    """Umbrales a usar: los del .env salvo que se pidan otros. El alto nunca
    queda por debajo del minimo (si no, no existiria la franja 'media')."""
    minimo = MARGEN_MINIMO if margen_minimo is None else float(margen_minimo)
    alto = MARGEN_ALTO if margen_alto is None else float(margen_alto)
    if margen_alto is not None and alto < minimo:
        raise ErrorDeNegocio("El margen alto no puede ser menor que el margen minimo.")
    return minimo, max(alto, minimo)


def clasificar(ingreso, utilidad, margen, margen_minimo, margen_alto):
    """alta / media / baja / perdida segun el margen; sin_datos si no hubo ni
    ingreso ni costo en el periodo."""
    if not ingreso and utilidad == 0:
        return SIN_DATOS
    if utilidad < 0:
        return PERDIDA
    if margen < margen_minimo:
        return BAJA
    if margen < margen_alto:
        return MEDIA
    return ALTA


def _periodo_anterior(periodo):
    inicio, _ = _limites_periodo(periodo)
    mes, anio = inicio.month, inicio.year
    return f"12-{anio - 1}" if mes == 1 else f"{mes - 1:02d}-{anio}"


def accion_sugerida(contrato_id, periodo, clasificacion):
    """en_observacion (primer mes con rentabilidad baja o perdida),
    para_renegociar (MESES_PARA_RENEGOCIAR seguidos) o para_finalizar
    (MESES_PARA_FINALIZAR seguidos con perdida). None si el contrato va bien.

    Los meses anteriores salen de la rentabilidad GUARDADA; un mes sin guardar
    corta la racha, para no sugerir algo asi sin datos."""
    if clasificacion not in (BAJA, PERDIDA):
        return None
    racha = [clasificacion]
    while len(racha) < max(MESES_PARA_RENEGOCIAR, MESES_PARA_FINALIZAR):
        periodo = _periodo_anterior(periodo)
        guardados = RentabilidadRepositorio.obtener_por_contrato(contrato_id, periodo)
        if not guardados or guardados[0].clasificacion not in (BAJA, PERDIDA):
            break
        racha.append(guardados[0].clasificacion)
    if racha[:MESES_PARA_FINALIZAR] == [PERDIDA] * MESES_PARA_FINALIZAR:
        return PARA_FINALIZAR
    return PARA_RENEGOCIAR if len(racha) >= MESES_PARA_RENEGOCIAR else EN_OBSERVACION


def _nombre_tipo(tipo):
    if tipo is None:
        return "sin_tipo"
    return getattr(tipo, "value", tipo)


def _paginas_producidas(contrato_id, periodo):
    """Consumo del periodo segun las lecturas: {"total", "bn", "color",
    "adicionales_bn", "adicionales_color"}. Todo None si no hay lectura (no se
    inventa un 0: el costo por pagina no se puede calcular)."""
    vacio = dict.fromkeys(["total", "bn", "color", "adicionales_bn", "adicionales_color"])
    try:
        calculo = calcular_facturacion(contrato_id, periodo)
    except ValueError:
        return vacio
    if not calculo:
        return vacio
    bn = calculo.get("consumo_bn") or 0
    color = calculo.get("consumo_color") or 0
    return {
        "total": bn + color,
        "bn": bn,
        "color": color,
        "adicionales_bn": calculo.get("paginas_adicionales_bn") or 0,
        "adicionales_color": calculo.get("paginas_adicionales_color") or 0,
    }


def _depreciacion_estimada(contrato_id, periodo, costos, estandar):
    """Depreciacion del mes (secciones 11.1 y 11.3, paso 20) de los equipos que
    estuvieron asignados al contrato en el periodo: la de cada equipo (valor de
    adquisicion / vida util) o el estandar. Si ya hay costos de depreciacion
    registrados para el contrato en el periodo, mandan esos y no se estima."""
    if any(_nombre_tipo(c.tipo_costo) == "depreciacion" for c in costos):
        return 0
    try:
        inicio, fin = _limites_periodo(periodo)
    except ErrorDeNegocio:
        return 0
    equipos = {
        a.equipo_id
        for a in ContratoEquipoRepositorio.obtener_por_contrato(contrato_id, solo_activos=False)
        if (a.fecha_instalacion is None or a.fecha_instalacion <= fin)
        and (a.fecha_retiro is None or a.fecha_retiro >= inicio)
    }
    return round(sum(
        costos_estandar.depreciacion_mensual(EquiposRepositorio.obtener_por_id(e), estandar) for e in equipos
    ), 2)


def calcular_rentabilidad(contrato_id, periodo, margen_minimo=None, margen_alto=None):
    """Ingreso sin IVA, costos por tipo, utilidad, margen, valores por pagina y
    clasificacion del contrato en el periodo. SIN guardar nada."""
    minimo, alto = umbrales(margen_minimo, margen_alto)
    facturas = [
        f for f in FacturacionRepositorio.obtener_por_contrato(contrato_id, periodo)
        if getattr(f.estado_factura, "value", f.estado_factura) != "anulada"
    ]
    costos = CostosRepositorio.obtener_por_contrato(contrato_id, periodo)
    estandar = costos_estandar.valores()
    depreciacion_estimada = _depreciacion_estimada(contrato_id, periodo, costos, estandar)

    # Ingreso SIN IVA (formula 15.2): el IVA se le paga a la DIAN, no es utilidad.
    ingreso_total = round(sum(ingreso_sin_iva(f) for f in facturas), 2)
    costo_total = round(sum(c.valor_total or 0 for c in costos) + depreciacion_estimada, 2)
    utilidad_bruta = round(ingreso_total - costo_total, 2)
    margen = round(utilidad_bruta / ingreso_total * 100, 2) if ingreso_total else 0

    costos_por_tipo = {}
    for c in costos:
        clave = _nombre_tipo(c.tipo_costo)
        costos_por_tipo[clave] = round(costos_por_tipo.get(clave, 0) + (c.valor_total or 0), 2)
    if depreciacion_estimada:
        costos_por_tipo["depreciacion"] = depreciacion_estimada

    consumo = _paginas_producidas(contrato_id, periodo)
    paginas = consumo["total"]
    ingreso_por_pagina = round(ingreso_total / paginas, 2) if paginas else None
    costo_por_pagina = round(costo_total / paginas, 2) if paginas else None

    cliente_id = facturas[0].cliente_id if facturas else (costos[0].cliente_id if costos else None)
    if cliente_id is None:
        contrato = ContratosRepositorio.obtener_por_id(contrato_id)
        cliente_id = contrato.cliente_id if contrato else None

    clasificacion = clasificar(ingreso_total, utilidad_bruta, margen, minimo, alto)
    return {
        "contrato_id": contrato_id,
        "cliente_id": cliente_id,
        "periodo": periodo,
        "ingreso_total": ingreso_total,
        "costo_total": costo_total,
        "utilidad_bruta": utilidad_bruta,
        "margen": margen,
        "costos_por_tipo": costos_por_tipo,
        "paginas_producidas": paginas,
        "paginas_bn": consumo["bn"],
        "paginas_color": consumo["color"],
        "paginas_adicionales_bn": consumo["adicionales_bn"],
        "paginas_adicionales_color": consumo["adicionales_color"],
        "ingreso_por_pagina": ingreso_por_pagina,
        "costo_por_pagina": costo_por_pagina,
        # Paso 20: depreciacion que se estimo (0 si hay registrada o no aplica)
        # y costo por pagina estandar como referencia (None si no se definio).
        "depreciacion_estimada": depreciacion_estimada,
        "costo_por_pagina_estandar": estandar.get("costo_por_pagina") or None,
        "clasificacion": clasificacion,
        "accion_sugerida": accion_sugerida(contrato_id, periodo, clasificacion),
        "total_facturas": len(facturas),
        "total_costos": len(costos),
    }


def _campos_registro(calculo):
    """Columnas de la tabla Rentabilidad a partir de un calculo."""
    return {
        "periodo": calculo["periodo"],
        "contrato_id": calculo["contrato_id"],
        "cliente_id": calculo["cliente_id"],
        "ingresos": calculo["ingreso_total"],
        "costos": calculo["costo_total"],
        "ganancia": calculo["utilidad_bruta"],
        "porcentaje_rentabilidad": calculo["margen"],
        "paginas_producidas": calculo["paginas_producidas"],
        "ingreso_por_pagina": calculo["ingreso_por_pagina"],
        "costo_por_pagina": calculo["costo_por_pagina"],
        "clasificacion": calculo["clasificacion"],
        "accion_sugerida": calculo["accion_sugerida"],
        "desglose_costos": json.dumps(calculo["costos_por_tipo"], ensure_ascii=False),
    }


def generar_rentabilidad(contrato_id, periodo, forzar=False):
    #Calcula la rentabilidad del contrato/periodo y crea el registro en Rentabilidad.
    #Bloquea la creacion (ValueError) si ya existe un registro de rentabilidad para este contrato+periodo,
    #para evitar duplicados. Se puede saltar con forzar=True.
    calculo = calcular_rentabilidad(contrato_id, periodo)

    if not forzar:
        ya_calculado = RentabilidadRepositorio.obtener_por_contrato(contrato_id, periodo)
        if ya_calculado:
            raise ValueError(
                f"El contrato {contrato_id} ya tiene {len(ya_calculado)} registro(s) de rentabilidad "
                f"para el periodo {periodo}. Usa forzar=True para crear otro de todos modos."
            )

    return RentabilidadRepositorio.agregar(**_campos_registro(calculo))


def _limites_periodo(periodo):
    try:
        mes, anio = (int(x) for x in periodo.split("-"))
        if not 1 <= mes <= 12:
            raise ValueError
    except (ValueError, AttributeError):
        raise ErrorDeNegocio("El periodo debe tener el formato MM-AAAA, por ejemplo 03-2026.")
    inicio = datetime(anio, mes, 1)
    fin = datetime(anio, mes, calendar.monthrange(anio, mes)[1], 23, 59, 59)
    return inicio, fin


def contratos_del_periodo(periodo, empresa=None):
    """Contratos a evaluar en el mes: los que estaban vigentes (estado activo y
    fechas que cruzan el mes) y cualquiera que tenga facturas o costos del
    periodo, aunque ya este finalizado. Con 'empresa', solo los de esa empresa
    (ver Servicio/filtro_empresa.py)."""
    inicio, fin = _limites_periodo(periodo)
    empresa = normalizar_empresa(empresa)
    facturas_periodo = FacturacionRepositorio.obtener_por_periodo(periodo)
    ids_con_movimiento = {f.contrato_id for f in facturas_periodo}
    ids_con_movimiento |= {c.contrato_id for c in CostosRepositorio.obtener_por_periodo(periodo)}

    contratos = ContratosRepositorio.obtener_todos()
    ids_empresa = ids_contratos_de_empresa(contratos, facturas_periodo, empresa)

    elegidos = []
    for contrato in contratos:
        if contrato.id not in ids_empresa:
            continue
        activo = (contrato.estado_contrato or "").strip().lower() == "activo"
        vigente = (
            activo
            and (contrato.fecha_inicio is None or contrato.fecha_inicio <= fin)
            and (contrato.fecha_fin is None or contrato.fecha_fin >= inicio)
        )
        if vigente or contrato.id in ids_con_movimiento:
            elegidos.append(contrato)
    return elegidos


def _resumen(calculos, margen_minimo, margen_alto):
    ingreso = round(sum(c["ingreso_total"] for c in calculos), 2)
    costo = round(sum(c["costo_total"] for c in calculos), 2)
    utilidad = round(ingreso - costo, 2)
    por_clasificacion = {nombre: 0 for nombre in CLASIFICACIONES}
    costos_por_tipo = {}
    for c in calculos:
        por_clasificacion[c["clasificacion"]] += 1
        for tipo, valor in c["costos_por_tipo"].items():
            costos_por_tipo[tipo] = round(costos_por_tipo.get(tipo, 0) + valor, 2)
    return {
        "margen_minimo": margen_minimo,
        "margen_alto": margen_alto,
        "total_contratos": len(calculos),
        "ingreso_total": ingreso,
        "costo_total": costo,
        "utilidad_bruta": utilidad,
        "margen": round(utilidad / ingreso * 100, 2) if ingreso else 0,
        "por_clasificacion": por_clasificacion,
        "por_accion": {a: sum(1 for c in calculos if c["accion_sugerida"] == a) for a in ACCIONES},
        "costos_por_tipo": costos_por_tipo,
        "contratos_baja_rentabilidad": por_clasificacion[BAJA] + por_clasificacion[PERDIDA],
        "paginas_bn": sum(c["paginas_bn"] or 0 for c in calculos),
        "paginas_color": sum(c["paginas_color"] or 0 for c in calculos),
        "paginas_adicionales_bn": sum(c["paginas_adicionales_bn"] or 0 for c in calculos),
        "paginas_adicionales_color": sum(c["paginas_adicionales_color"] or 0 for c in calculos),
        "contratos_sin_lectura": sum(1 for c in calculos if c["paginas_producidas"] is None),
    }


def calcular_mes(periodo, guardar=False, recalcular=False, margen_minimo=None, margen_alto=None,
                 empresa=None):
    """Rentabilidad de TODOS los contratos del periodo.

    guardar=False: solo calcula (previsualizacion).
    guardar=True: crea un registro por contrato; si ya existia uno del mismo
    contrato+periodo lo deja igual (omitido), salvo recalcular=True, que lo
    actualiza con los valores nuevos. Todo en una sola transaccion.
    """
    minimo, alto = umbrales(margen_minimo, margen_alto)
    calculos = [
        calcular_rentabilidad(c.id, periodo, minimo, alto)
        for c in contratos_del_periodo(periodo, empresa)
    ]
    calculos.sort(key=lambda c: (c["clasificacion"] == SIN_DATOS, c["margen"]))

    creados = actualizados = omitidos = 0
    if guardar:
        db = SessionLocal()
        try:
            for calculo in calculos:
                existentes = RentabilidadRepositorio.obtener_por_contrato(
                    calculo["contrato_id"], periodo, sesion=db
                )
                campos = _campos_registro(calculo)
                if not existentes:
                    RentabilidadRepositorio.agregar(sesion=db, **campos)
                    creados += 1
                elif recalcular:
                    RentabilidadRepositorio.actualizar(existentes[0].id, sesion=db, **campos)
                    actualizados += 1
                else:
                    omitidos += 1
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    return {
        "periodo": periodo,
        "resumen": _resumen(calculos, minimo, alto),
        "contratos": calculos,
        "guardado": guardar,
        "creados": creados,
        "actualizados": actualizados,
        "omitidos": omitidos,
    }
