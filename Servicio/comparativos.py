# Comparativos mes a mes y rankings (paso 21, seccion 17 del documento).
#
# comparativo(periodo): los indicadores de la seccion 17 del mes, del mes
# anterior y acumulados del año, con su variacion. Hay tres clases:
#   - flujo (facturado, costos, paginas, correctivos...): el acumulado es la
#     suma de enero al mes, y se compara con la misma suma del año anterior;
#   - saldo (cartera, contratos activos, equipos instalados): no se suman; el
#     acumulado compara el cierre del mes con el cierre del año anterior
#     (diciembre);
#   - margen: el del acumulado sale de utilidad y ingreso acumulados, y las
#     variaciones van en puntos porcentuales, no en %.
# Todo se calcula "como estaba en ese mes": la cartera al cierre del mes
# (facturas emitidas hasta ese dia menos pagos hasta ese dia), los contratos
# vigentes en el mes y los equipos asignados al cierre.
#
# rankings(periodo, alcance): clientes y equipos mas y menos rentables y
# equipos con mas fallas, del mes o del año hasta el mes. La rentabilidad por
# cliente suma la de sus contratos (Servicio/RentabilidadAutomatica.py). La
# de cada equipo reparte la del contrato: el ingreso segun las paginas de cada
# equipo (en partes iguales si no hay lecturas), los costos con equipo van a
# ese equipo y los del contrato sin equipo se reparten en partes iguales.
#
# Con 'empresa' se filtra lo financiero igual que en informe_general (ver
# Servicio/filtro_empresa.py); equipos, toner y mantenimientos son operativos
# y no se filtran.
import calendar
from datetime import datetime

from Modulos.enums import EstadoFactura
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.EntregasTonerRepositorio import EntregasTonerRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Servicio import costos_estandar
from Servicio.calculos_iva import ingreso_sin_iva
from Servicio.filtro_empresa import factura_es_de, ids_contratos_de_empresa, normalizar_empresa
from Servicio.Informes_mensuales import _parse_periodo
from Servicio.tiempos_servicio import correctivos as todos_los_correctivos

FLUJO, SALDO, MARGEN = "flujo", "saldo", "margen"
DINERO, CANTIDAD, PORCENTAJE = "dinero", "cantidad", "porcentaje"

# (clave, etiqueta, clase, unidad, mas_es_mejor)
INDICADORES = [
    ("facturado", "Facturación mensual", FLUJO, DINERO, True),
    ("recaudado", "Recaudo mensual", FLUJO, DINERO, True),
    ("cartera", "Cartera al cierre del mes", SALDO, DINERO, False),
    ("costos", "Costos mensuales", FLUJO, DINERO, False),
    ("utilidad", "Utilidad mensual", FLUJO, DINERO, True),
    ("margen", "Margen de rentabilidad", MARGEN, PORCENTAJE, True),
    ("contratos_activos", "Contratos activos", SALDO, CANTIDAD, True),
    ("equipos_instalados", "Equipos instalados", SALDO, CANTIDAD, True),
    ("paginas_producidas", "Páginas producidas", FLUJO, CANTIDAD, True),
    ("paginas_adicionales", "Páginas adicionales facturadas", FLUJO, CANTIDAD, True),
    ("toneres_entregados", "Tóneres entregados", FLUJO, CANTIDAD, False),
    ("correctivos_atendidos", "Correctivos atendidos", FLUJO, CANTIDAD, False),
    ("preventivos_realizados", "Preventivos realizados", FLUJO, CANTIDAD, True),
]
# Estados de contrato que nunca estuvieron en ejecucion.
_ESTADOS_SIN_EJECUCION = {"prospecto", "en_aprobacion", "cancelado"}
ALCANCES = ("mes", "anio")
TOP = 5


def _periodo(mes, anio):
    return f"{mes:02d}-{anio}"


def _anterior(mes, anio):
    return (12, anio - 1) if mes == 1 else (mes - 1, anio)


def _limites(mes, anio):
    return datetime(anio, mes, 1), datetime(anio, mes, calendar.monthrange(anio, mes)[1], 23, 59, 59)


def _en_mes(fecha, mes, anio):
    return fecha is not None and fecha.month == mes and fecha.year == anio


def _texto(valor):
    return (valor or "").strip().lower()


def variacion_pct(actual, anterior):
    """% de cambio; None si no hay base para comparar (anterior en 0 o sin dato)."""
    if actual is None or not anterior:
        return None
    return round((actual - anterior) / abs(anterior) * 100, 2)


def variacion_puntos(actual, anterior):
    if actual is None or anterior is None:
        return None
    return round(actual - anterior, 2)


class _Datos:
    """Todo lo que se necesita, leido una sola vez; cada mes se calcula filtrando
    en memoria y queda guardado para no repetirlo."""

    def __init__(self, empresa):
        self.empresa = normalizar_empresa(empresa)
        self.facturas = [
            f for f in FacturacionRepositorio.obtener_todos()
            if f.estado_factura != EstadoFactura.ANULADA and factura_es_de(f, self.empresa)
        ]
        ids_facturas = {f.id for f in self.facturas}
        self.pagos = [p for p in PagosRepositorio.obtener_todos() if p.factura_id in ids_facturas]
        self.contratos = ContratosRepositorio.obtener_todos()
        self.asignaciones = ContratoEquipoRepositorio.obtener_todos()
        self.costos = CostosRepositorio.obtener_todos()
        self.entregas = EntregasTonerRepositorio.obtener_todos()
        self.correctivos = todos_los_correctivos()
        self.preventivos = MantenimientosPreventivosRepositorio.obtener_todos()
        self.lecturas = LecturasRepositorio.obtener_todos()
        self.equipos_por_id = {e.id: e for e in EquiposRepositorio.obtener_todos()}
        self.estandar = costos_estandar.valores()
        self._meses = {}
        self._rentabilidad = {}
        self._facturacion = {}

    def ids_contratos(self, periodo):
        facturas_periodo = [f for f in self.facturas if f.periodo == periodo]
        return ids_contratos_de_empresa(self.contratos, facturas_periodo, self.empresa)

    def contratos_con_lectura(self, periodo):
        return {l.contrato_id for l in self.lecturas if l.periodo == periodo and l.contrato_id}

    def facturacion(self, contrato_id, periodo):
        """calcular_facturacion del contrato (consumo por equipo), guardado."""
        clave = (contrato_id, periodo)
        if clave not in self._facturacion:
            from Servicio.FacturacionAutomatica import calcular_facturacion
            try:
                self._facturacion[clave] = calcular_facturacion(contrato_id, periodo) or {}
            except ValueError:
                self._facturacion[clave] = {}
        return self._facturacion[clave]

    def paginas(self, periodo):
        """Paginas producidas y adicionales del periodo, solo de los contratos
        que tienen lecturas (los demas no aportan paginas)."""
        ids = self.contratos_con_lectura(periodo) & self.ids_contratos(periodo)
        producidas = adicionales = 0
        for contrato_id in ids:
            f = self.facturacion(contrato_id, periodo)
            producidas += (f.get("consumo_bn") or 0) + (f.get("consumo_color") or 0)
            adicionales += (f.get("paginas_adicionales_bn") or 0) + (f.get("paginas_adicionales_color") or 0)
        return producidas, adicionales

    def _puede_depreciar(self, contrato_id, periodo):
        if self.estandar.get("depreciacion_mensual_equipo"):
            return True
        return any(
            (getattr(self.equipos_por_id.get(e), "valor_adquisicion", 0) or 0) > 0
            and (getattr(self.equipos_por_id.get(e), "vida_util_meses", 0) or 0) > 0
            for e in _equipos_del_contrato(self, contrato_id, periodo)
        )

    def rentabilidad(self, periodo):
        """Rentabilidad (calcular_rentabilidad) de los contratos del periodo que
        pueden tener ingreso o costo: con facturas, costos o lecturas del mes, o
        con depreciacion que estimar. Los demas darian todo en 0."""
        if periodo not in self._rentabilidad:
            # Import local por el ciclo RentabilidadAutomatica -> Informes_mensuales.
            from Servicio.RentabilidadAutomatica import calcular_rentabilidad, contratos_del_periodo
            con_movimiento = (
                {f.contrato_id for f in self.facturas if f.periodo == periodo}
                | {c.contrato_id for c in self.costos if c.periodo == periodo}
                | self.contratos_con_lectura(periodo)
            )
            self._rentabilidad[periodo] = [
                calcular_rentabilidad(c.id, periodo)
                for c in contratos_del_periodo(periodo, self.empresa)
                if c.id in con_movimiento or self._puede_depreciar(c.id, periodo)
            ]
        return self._rentabilidad[periodo]

    def mes(self, mes, anio):
        clave = (mes, anio)
        if clave not in self._meses:
            self._meses[clave] = self._calcular_mes(mes, anio)
        return self._meses[clave]

    def _calcular_mes(self, mes, anio):
        periodo = _periodo(mes, anio)
        inicio, fin = _limites(mes, anio)
        ids_contratos = self.ids_contratos(periodo)

        facturas = [f for f in self.facturas if f.periodo == periodo]
        facturado = round(sum(f.total_facturado or 0 for f in facturas), 2)
        ingreso = round(sum(ingreso_sin_iva(f) for f in facturas), 2)
        recaudado = round(sum(p.valor or 0 for p in self.pagos if _en_mes(p.fecha_pago, mes, anio)), 2)
        costos = round(sum(
            c.valor_total or 0 for c in self.costos
            if c.periodo == periodo and (self.empresa is None or c.contrato_id in ids_contratos)
        ), 2)
        utilidad = round(ingreso - costos, 2)

        # Cartera al cierre: lo facturado hasta ese dia menos lo pagado hasta ese dia.
        pagado = {}
        for p in self.pagos:
            if p.fecha_pago and p.fecha_pago <= fin:
                pagado[p.factura_id] = pagado.get(p.factura_id, 0) + (p.valor or 0)
        cartera = round(sum(
            max((f.total_facturado or 0) - pagado.get(f.id, 0), 0)
            for f in self.facturas if f.fecha_factura and f.fecha_factura <= fin
        ), 2)

        contratos_activos = sum(
            1 for c in self.contratos
            if c.id in ids_contratos
            and _texto(c.estado_contrato) not in _ESTADOS_SIN_EJECUCION
            and c.fecha_inicio is not None and c.fecha_inicio <= fin
            and (c.fecha_fin is None or c.fecha_fin >= inicio)
        )
        equipos_instalados = len({
            a.equipo_id for a in self.asignaciones
            if (a.fecha_instalacion is None or a.fecha_instalacion <= fin)
            and (a.fecha_retiro is None or a.fecha_retiro > fin)
        })

        paginas_producidas, paginas_adicionales = self.paginas(periodo)
        return {
            "periodo": periodo,
            "facturado": facturado,
            "ingreso_sin_iva": ingreso,
            "recaudado": recaudado,
            "cartera": cartera,
            "costos": costos,
            "utilidad": utilidad,
            # Sin ingreso no hay margen que comparar (None, no 0).
            "margen": round(utilidad / ingreso * 100, 2) if ingreso else None,
            "contratos_activos": contratos_activos,
            "equipos_instalados": equipos_instalados,
            "paginas_producidas": paginas_producidas,
            "paginas_adicionales": paginas_adicionales,
            "toneres_entregados": sum(e.cantidad or 0 for e in self.entregas if e.periodo == periodo),
            "correctivos_atendidos": sum(
                1 for c in self.correctivos if _en_mes(c.fecha_atencion or c.fecha_solucion, mes, anio)
            ),
            "preventivos_realizados": sum(
                1 for p in self.preventivos
                if _texto(p.estado) == "realizado" and _en_mes(p.fecha_realizada, mes, anio)
            ),
        }

    def acumulado(self, mes, anio):
        """Suma de enero al mes de los indicadores de flujo, y el margen acumulado."""
        meses = [self.mes(m, anio) for m in range(1, mes + 1)]
        total = {clave: round(sum(d[clave] for d in meses), 2)
                 for clave, _, clase, _, _ in INDICADORES if clase == FLUJO}
        ingreso = sum(d["ingreso_sin_iva"] for d in meses)
        total["margen"] = round(total["utilidad"] / ingreso * 100, 2) if ingreso else None
        return total


def comparativo(periodo, empresa=None):
    mes, anio = _parse_periodo(periodo)
    datos = _Datos(empresa)
    actual = datos.mes(mes, anio)
    anterior = datos.mes(*_anterior(mes, anio))
    acumulado = datos.acumulado(mes, anio)
    acumulado_anterior = datos.acumulado(mes, anio - 1)
    cierre_anio_anterior = datos.mes(12, anio - 1)

    filas = []
    for clave, etiqueta, clase, unidad, mas_es_mejor in INDICADORES:
        fila = {
            "clave": clave, "etiqueta": etiqueta, "clase": clase, "unidad": unidad,
            "mas_es_mejor": mas_es_mejor,
            "actual": actual[clave], "mes_anterior": anterior[clave],
        }
        if clase == MARGEN:
            fila.update({
                "variacion_mes": variacion_puntos(actual[clave], anterior[clave]),
                "acumulado_anio": acumulado[clave],
                "base_acumulada": acumulado_anterior[clave],
                "variacion_acumulada": variacion_puntos(acumulado[clave], acumulado_anterior[clave]),
                "variacion_en": "puntos",
            })
        elif clase == SALDO:
            fila.update({
                "variacion_mes": variacion_pct(actual[clave], anterior[clave]),
                "acumulado_anio": None,
                "base_acumulada": cierre_anio_anterior[clave],
                "variacion_acumulada": variacion_pct(actual[clave], cierre_anio_anterior[clave]),
                "variacion_en": "porcentaje",
            })
        else:
            fila.update({
                "variacion_mes": variacion_pct(actual[clave], anterior[clave]),
                "acumulado_anio": acumulado[clave],
                "base_acumulada": acumulado_anterior[clave],
                "variacion_acumulada": variacion_pct(acumulado[clave], acumulado_anterior[clave]),
                "variacion_en": "porcentaje",
            })
        filas.append(fila)

    return {
        "periodo": periodo,
        "periodo_anterior": anterior["periodo"],
        "anio": anio,
        "empresa": datos.empresa.value if datos.empresa else None,
        "indicadores": filas,
        # Serie de enero al mes, para graficar el año.
        "serie_anio": [datos.mes(m, anio) for m in range(1, mes + 1)],
    }


# ------------------------------- rankings -------------------------------

def _periodos_alcance(mes, anio, alcance):
    if alcance not in ALCANCES:
        raise ValueError(f"Alcance no valido: '{alcance}'. Usa: {', '.join(ALCANCES)}")
    return [_periodo(m, anio) for m in (range(1, mes + 1) if alcance == "anio" else [mes])]


def _sumar(destino, clave, ingreso, costo):
    fila = destino.setdefault(clave, {"ingreso": 0, "costo": 0})
    fila["ingreso"] += ingreso
    fila["costo"] += costo


def _cerrar(filas, extra):
    """Agrega utilidad y margen, quita los que no tuvieron movimiento."""
    salida = []
    for clave, f in filas.items():
        if not f["ingreso"] and not f["costo"]:
            continue
        utilidad = round(f["ingreso"] - f["costo"], 2)
        salida.append({
            **extra(clave),
            "ingreso": round(f["ingreso"], 2),
            "costo": round(f["costo"], 2),
            "utilidad": utilidad,
            "margen": round(utilidad / f["ingreso"] * 100, 2) if f["ingreso"] else None,
        })
    return salida


def _equipos_del_contrato(datos, contrato_id, periodo):
    mes, anio = _parse_periodo(periodo)
    inicio, fin = _limites(mes, anio)
    return {
        a.equipo_id for a in datos.asignaciones
        if a.contrato_id == contrato_id
        and (a.fecha_instalacion is None or a.fecha_instalacion <= fin)
        and (a.fecha_retiro is None or a.fecha_retiro >= inicio)
    }


def paginas_por_cliente(periodos):
    """[{cliente_id: paginas B/N + color}] de cada periodo, con el mismo consumo
    que factura el sistema (seccion 18.2)."""
    datos = _Datos(None)
    serie = []
    for periodo in periodos:
        por_cliente = {}
        for contrato_id in datos.contratos_con_lectura(periodo):
            f = datos.facturacion(contrato_id, periodo)
            paginas = (f.get("consumo_bn") or 0) + (f.get("consumo_color") or 0)
            if paginas:
                por_cliente[f["cliente_id"]] = por_cliente.get(f["cliente_id"], 0) + paginas
        serie.append(por_cliente)
    return serie


def rentabilidad_de_equipo(periodo, equipo_id):
    """{"ingreso", "costo", "utilidad", "margen"} de UN equipo en el mes, con el
    mismo reparto que los rankings. None si no estuvo en ningun contrato."""
    from Servicio.RentabilidadAutomatica import calcular_rentabilidad
    datos = _Datos(None)
    ids_contratos = {
        a.contrato_id for a in datos.asignaciones
        if a.equipo_id == equipo_id and equipo_id in _equipos_del_contrato(datos, a.contrato_id, periodo)
    } | {c.contrato_id for c in datos.costos if c.equipo_id == equipo_id and c.periodo == periodo and c.contrato_id}
    if not ids_contratos:
        return None
    calculos = [calcular_rentabilidad(c, periodo) for c in sorted(ids_contratos)]
    fila = _rentabilidad_por_equipo(datos, periodo, calculos).get(equipo_id, {"ingreso": 0, "costo": 0})
    ingreso, costo = round(fila["ingreso"], 2), round(fila["costo"], 2)
    utilidad = round(ingreso - costo, 2)
    return {"ingreso": ingreso, "costo": costo, "utilidad": utilidad,
            "margen": round(utilidad / ingreso * 100, 2) if ingreso else None}


def _rentabilidad_por_equipo(datos, periodo, calculos=None):
    """{equipo_id: {"ingreso", "costo"}} del periodo, repartiendo cada contrato
    entre sus equipos (ver el comentario del inicio del modulo). Con 'calculos'
    solo reparte esos contratos."""
    por_equipo = {}
    for calculo in datos.rentabilidad(periodo) if calculos is None else calculos:
        contrato_id = calculo["contrato_id"]
        costos = [c for c in datos.costos if c.contrato_id == contrato_id and c.periodo == periodo]
        equipos = _equipos_del_contrato(datos, contrato_id, periodo)
        equipos |= {c.equipo_id for c in costos if c.equipo_id}
        if not equipos:
            continue

        facturacion = datos.facturacion(contrato_id, periodo)
        paginas = {
            d["equipo_id"]: (d.get("consumo_bn") or 0) + (d.get("consumo_color") or 0)
            for d in facturacion.get("equipos", [])
        }
        total_paginas = sum(paginas.get(e, 0) for e in equipos)

        costo_sin_equipo = sum(c.valor_total or 0 for c in costos if c.equipo_id not in equipos)
        for equipo_id in equipos:
            parte = paginas.get(equipo_id, 0) / total_paginas if total_paginas else 1 / len(equipos)
            costo = sum(c.valor_total or 0 for c in costos if c.equipo_id == equipo_id)
            costo += costo_sin_equipo / len(equipos)
            if calculo.get("depreciacion_estimada"):
                costo += costos_estandar.depreciacion_mensual(datos.equipos_por_id.get(equipo_id), datos.estandar)
            _sumar(por_equipo, equipo_id, calculo["ingreso_total"] * parte, costo)
    return por_equipo


def rankings(periodo, alcance="mes", empresa=None, top=TOP):
    mes, anio = _parse_periodo(periodo)
    periodos = _periodos_alcance(mes, anio, alcance)
    datos = _Datos(empresa)
    nombres = {c.id: c.nombre for c in ClientesRepositorio.obtener_todos()}
    equipos_por_id = datos.equipos_por_id

    por_cliente, por_equipo = {}, {}
    for p in periodos:
        for calculo in datos.rentabilidad(p):
            _sumar(por_cliente, calculo["cliente_id"], calculo["ingreso_total"], calculo["costo_total"])
        for equipo_id, f in _rentabilidad_por_equipo(datos, p).items():
            _sumar(por_equipo, equipo_id, f["ingreso"], f["costo"])

    clientes = _cerrar(por_cliente, lambda k: {"cliente_id": k, "nombre": nombres.get(k)})
    equipos = _cerrar(por_equipo, lambda k: {
        "equipo_id": k,
        "serial": getattr(equipos_por_id.get(k), "numero_serie", None),
        "modelo": getattr(equipos_por_id.get(k), "modelo", None),
    })

    fallas = {}
    for c in datos.correctivos:
        fecha = c.fecha_solicitud or c.fecha_creacion
        if c.equipo_id and fecha and _periodo(fecha.month, fecha.year) in periodos:
            fallas[c.equipo_id] = fallas.get(c.equipo_id, 0) + 1

    def mas(filas):
        return sorted(filas, key=lambda f: (-f["utilidad"], f.get("cliente_id") or f.get("equipo_id") or 0))[:top]

    def menos(filas):
        return sorted(filas, key=lambda f: (f["utilidad"], f.get("cliente_id") or f.get("equipo_id") or 0))[:top]

    return {
        "periodo": periodo,
        "alcance": alcance,
        "periodos": periodos,
        "empresa": datos.empresa.value if datos.empresa else None,
        "clientes_mas_rentables": mas(clientes),
        "clientes_menos_rentables": menos(clientes),
        "equipos_mas_rentables": mas(equipos),
        "equipos_menos_rentables": menos(equipos),
        "equipos_mas_fallas": [
            {"equipo_id": k, "serial": getattr(equipos_por_id.get(k), "numero_serie", None), "correctivos": n}
            for k, n in sorted(fallas.items(), key=lambda i: (-i[1], i[0]))[:top]
        ],
    }
