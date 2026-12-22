#Requiere un contrato con condiciones económicas configuradas y al menos una lectura del período a facturar
# para alguno de sus equipos activos; de lo contrario, devuelve None

from datetime import datetime

from base_de_datos import SessionLocal
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Servicio.Informes_mensuales import _parse_periodo
from Servicio.calculos_iva import calcular_iva
from Servicio.reglas_contratos import fecha_vencimiento_factura
from Servicio.reglas_lecturas import ESTADOS_FACTURABLES, FACTURADA, adicionales, consumo, normalizar_estado
from Modulos.Contratos import Contratos
from Modulos.enums import EmpresaFacturadora
from Modulos.Facturacion import Facturacion


class _AsignacionLegado:
    #Envoltorio minimo para que un contrato que todavia usa el Contratos.equipo_id viejo (sin fila en contrato_equipos) se pueda
    #procesar con el mismo bucle que las asignaciones reales, mientras se corre migrar_contratos_multiequipo.py una sola vez. Una vez migrado,
    #ContratoEquipoRepositorio.obtener_por_contrato() ya trae resultados y esta clase deja de usarse para ese contrato.

    def __init__(self, equipo_id, equipo):
        self.equipo_id = equipo_id
        self.contador_inicial_bn = equipo.contador_inicial_bn or 0 if equipo else 0
        self.contador_inicial_color = equipo.contador_inicial_color or 0 if equipo else 0
        self.contador_inicial_escaner = equipo.contador_inicial_escaner if equipo else None


def _periodo_de_lectura(lectura):
    #(anio, mes) al que corresponde una lectura. Se usa el campo periodo, que es el mes que la
    #lectura factura. Solo si la lectura no tiene periodo (o esta mal escrito) se cae a la fecha
    #en que se tomo, para no perder lecturas viejas cargadas sin ese dato.
    if lectura.periodo_num:
        # Paso 23: el periodo numerico (AAAAMM) ya viene calculado.
        return divmod(lectura.periodo_num, 100)
    if lectura.periodo:
        try:
            mes, anio = _parse_periodo(lectura.periodo)
            return (anio, mes)
        except ValueError:
            pass
    if lectura.fecha_lectura:
        return (lectura.fecha_lectura.year, lectura.fecha_lectura.month)
    return None


def _lectura_actual_y_anterior(equipo_id, contrato_id, periodo):
    #Lectura del periodo pedido y la ultima lectura de un periodo ANTERIOR, para UN equipo especifico
    #dentro de un contrato. Se filtra por equipo_id y contrato_id porque con multiequipo cada equipo
    #del contrato tiene su propio historial de contadores y no se pueden mezclar entre si.
    #
    #Antes la anterior se buscaba por fecha_lectura (cuando se tomo) y la actual por periodo (que mes
    #factura). Si la lectura de noviembre se tomaba el 2 de diciembre, al facturar diciembre esa lectura
    #no contaba como "anterior" y el consumo se calculaba desde el contador inicial: se cobraba de mas.
    #Ahora las dos se comparan por periodo.
    mes, anio = _parse_periodo(periodo)
    periodo_pedido = (anio, mes)
    lecturas_equipo = LecturasRepositorio.obtener_por_equipo(equipo_id)
    lecturas_contrato = [l for l in lecturas_equipo if l.contrato_id == contrato_id]

    lecturas_periodo = [l for l in lecturas_contrato if _periodo_de_lectura(l) == periodo_pedido]
    anteriores = [
        l for l in lecturas_contrato
        if _periodo_de_lectura(l) is not None and _periodo_de_lectura(l) < periodo_pedido
    ]
    # Orden: primero por periodo y, dentro del mismo periodo, por fecha de toma. Asi la "ultima
    # anterior" es la del periodo mas reciente, aunque se haya digitado despues que otra.
    anteriores.sort(key=lambda l: (_periodo_de_lectura(l), l.fecha_lectura or datetime.min))
    lecturas_periodo.sort(key=lambda l: l.fecha_lectura or datetime.min)

    lectura_actual = lecturas_periodo[-1] if lecturas_periodo else None
    lectura_anterior = anteriores[-1] if anteriores else None
    return lectura_actual, lectura_anterior


def _contador_anterior(lectura_anterior, asignacion):

    #Punto de partida para calcular consumo de un equipo dentro de un contrato:
    #  - si hay lectura anterior de ESE equipo en ESE contrato, se usa su contador (caso normal).
    #  - si NO hay lectura anterior (primera factura del equipo en este contrato), se usa el
    #    contador_inicial_bn/color de la ASIGNACION (contrato_equipos), que es mas preciso que el
    #    contador_inicial del equipo en si -- el equipo pudo haber servido otros contratos antes,
    #    y lo que importa aqui es el punto de partida de ESTE contrato con ESTE equipo.

    if lectura_anterior:
        return lectura_anterior.contador_bn or 0, lectura_anterior.contador_color or 0

    return asignacion.contador_inicial_bn or 0, asignacion.contador_inicial_color or 0


def _contador_anterior_escaner(lectura_anterior, asignacion):
    #Igual que _contador_anterior pero para el escaner, que es opcional: si la lectura anterior no
    #traia escaner, se usa el contador inicial de escaner de la asignacion. Devuelve None si no hay
    #ningun punto de partida: en ese caso la lectura actual queda como base y ese mes no se cobra
    #escaneo (cobrar desde 0 seria cobrarle al cliente toda la vida del equipo).
    if lectura_anterior and lectura_anterior.contador_escaner is not None:
        return lectura_anterior.contador_escaner
    return getattr(asignacion, "contador_inicial_escaner", None)


def _asignaciones_del_contrato(contrato):
    #Equipos activos del contrato segun la tabla contrato_equipos. Si todavia no tiene ninguna fila ahi (contrato no migrado) y el contrato
    #tiene el Contratos.equipo_id viejo poblado, cae al modo de compatibilidad de un solo equipo para no romper la facturacion mientras se migra.

    asignaciones = ContratoEquipoRepositorio.obtener_por_contrato(contrato.id, solo_activos=True)
    if asignaciones:
        return asignaciones

    if contrato.equipo_id:
        equipo_legado = EquiposRepositorio.obtener_por_id(contrato.equipo_id)
        return [_AsignacionLegado(contrato.equipo_id, equipo_legado)]

    return []


def calcular_facturacion(contrato_id, periodo):
    #Calcula consumo, paginas adicionales, valor adicional y subtotal/total (sin IVA) para un
    #contrato en un periodo, sumando el consumo de TODOS sus equipos activos. SIN guardar nada.
    #Devuelve None si:
    #- el contrato no existe.
    #- el contrato no tiene ningun equipo activo asignado (ni en contrato_equipos ni en el
    #  Contratos.equipo_id legado).
    #- ninguno de sus equipos activos tiene lectura registrada para ese periodo.
    #Incluye "inconsistencias" (equipos asignados que ya no existen en Equipos) y
    #"equipos_sin_lectura" (equipos activos del contrato sin lectura de este periodo). Ninguna de
    #las dos bloquea el calculo aqui, pero generar_facturacion() si las revisa antes de guardar.

    contrato = ContratosRepositorio.obtener_por_id(contrato_id)
    if not contrato:
        return None

    asignaciones = _asignaciones_del_contrato(contrato)
    if not asignaciones:
        return None

    consumo_total_bn = 0
    consumo_total_color = 0
    consumo_total_escaner = 0
    detalle_equipos = []
    equipos_sin_lectura = []
    lecturas_sin_validar = []
    inconsistencias = []
    avisos = []

    for asignacion in asignaciones:
        equipo = EquiposRepositorio.obtener_por_id(asignacion.equipo_id)
        if not equipo:
            inconsistencias.append(
                f"El equipo {asignacion.equipo_id} asignado al contrato {contrato_id} "
                "no existe en Equipos."
            )
            continue

        lectura_actual, lectura_anterior = _lectura_actual_y_anterior(
            asignacion.equipo_id, contrato_id, periodo
        )

        if not lectura_actual:
            equipos_sin_lectura.append(asignacion.equipo_id)
            continue

        estado = normalizar_estado(lectura_actual.estado_lectura)
        if estado not in ESTADOS_FACTURABLES:
            # Paso 16: solo se cobra lo validado. El calculo se muestra igual
            # (sirve de preview) pero generar_facturacion() no deja guardar.
            lecturas_sin_validar.append({
                "lectura_id": lectura_actual.id, "equipo_id": asignacion.equipo_id, "estado": estado,
            })

        contador_anterior_bn, contador_anterior_color = _contador_anterior(lectura_anterior, asignacion)
        contador_anterior_escaner = _contador_anterior_escaner(lectura_anterior, asignacion)
        # Un contador que baja es un error de lectura o un cambio de equipo sin
        # registrar: antes daba consumo 0 sin avisar y se dejaban de cobrar paginas.
        for nombre, actual, anterior in (
            ("B/N", lectura_actual.contador_bn or 0, contador_anterior_bn),
            ("color", lectura_actual.contador_color or 0, contador_anterior_color),
        ):
            if actual < anterior:
                inconsistencias.append(
                    f"El contador {nombre} del equipo {asignacion.equipo_id} bajo de {anterior} "
                    f"a {actual}: revisa la lectura o registra el cambio de equipo."
                )
        consumo_bn = max(0, (lectura_actual.contador_bn or 0) - contador_anterior_bn)
        consumo_color = max(0, (lectura_actual.contador_color or 0) - contador_anterior_color)

        # Escaner (seccion 8.1): solo si la lectura trae ese contador.
        consumo_escaner = 0
        if lectura_actual.contador_escaner is not None:
            if contador_anterior_escaner is None:
                avisos.append(
                    f"El equipo {asignacion.equipo_id} no tiene contador de escaner anterior ni inicial: "
                    f"{lectura_actual.contador_escaner} queda como punto de partida y este mes no se cobran escaneos."
                )
            else:
                consumo_escaner, bajo = consumo(lectura_actual.contador_escaner, contador_anterior_escaner)
                if bajo:
                    inconsistencias.append(
                        f"El contador escaner del equipo {asignacion.equipo_id} bajo de {contador_anterior_escaner} "
                        f"a {lectura_actual.contador_escaner}: revisa la lectura o registra el cambio de equipo."
                    )

        consumo_total_bn += consumo_bn
        consumo_total_color += consumo_color
        consumo_total_escaner += consumo_escaner

        detalle_equipos.append({
            "equipo_id": asignacion.equipo_id,
            "lectura_id": lectura_actual.id,
            "estado_lectura": estado,
            "origen_contador_anterior": "lectura_anterior" if lectura_anterior else "contador_inicial_asignacion",
            "contador_anterior_bn": contador_anterior_bn,
            "contador_actual_bn": lectura_actual.contador_bn,
            "consumo_bn": consumo_bn,
            "contador_anterior_color": contador_anterior_color,
            "contador_actual_color": lectura_actual.contador_color,
            "consumo_color": consumo_color,
            "contador_anterior_escaner": contador_anterior_escaner,
            "contador_actual_escaner": lectura_actual.contador_escaner,
            "consumo_escaner": consumo_escaner,
        })

    if not detalle_equipos:
        # Ningun equipo del contrato tiene lectura de este periodo (o ninguno existe ya en Equipos).
        return None

    paginas_bn_incluidas = contrato.paginas_bn_incluidas or 0
    paginas_color_incluidas = contrato.paginas_color_incluidas or 0

    # Las paginas incluidas son una condicion economica del CONTRATO,no de cada equipo por separado: se comparan contra el consumo TOTAL sumado de todos los
    # equipos activos, igual que ya se hacia (de forma implicita) cuando solo habia un equipo.
    adicionales_bn = adicionales(consumo_total_bn, paginas_bn_incluidas)
    adicionales_color = adicionales(consumo_total_color, paginas_color_incluidas)
    # Escaneos incluidos y tarifa de escaneo son del contrato, igual que las paginas.
    escaneos_incluidos = contrato.escaneos_incluidos or 0
    escaneos_adicionales = adicionales(consumo_total_escaner, escaneos_incluidos)

    # Redondeo a centavos: los valores son Float y sin esto aparecian
    # subtotales como 70.30000000000001.
    valor_adicional_bn = round(adicionales_bn * (contrato.valor_pagina_adicional_bn or 0), 2)
    valor_adicional_color = round(adicionales_color * (contrato.valor_pagina_adicional_color or 0), 2)
    valor_adicional_escaneo = round(escaneos_adicionales * (contrato.valor_escaneo_adicional or 0), 2)

    valor_mensual_base = contrato.valor_mensual_base or 0
    otros_cargos = contrato.otros_cargos_mensuales or 0
    # Subtotal en los mismos terminos del contrato: si el contrato dice que sus
    # valores incluyen IVA, este subtotal tambien lo incluye (ver calculos_iva.py).
    # Descuento mensual del contrato (seccion 6.3), en pesos. No deja el subtotal negativo.
    antes_de_descuento = (
        valor_mensual_base + valor_adicional_bn + valor_adicional_color + valor_adicional_escaneo + otros_cargos
    )
    descuento = min(contrato.descuento_mensual or 0, antes_de_descuento)
    subtotal = round(antes_de_descuento - descuento, 2)

    incluye_iva = bool(contrato.incluye_iva)
    porcentaje_iva = contrato.porcentaje_iva if contrato.porcentaje_iva is not None else 0
    base_sin_iva, valor_iva, total_facturado = calcular_iva(subtotal, porcentaje_iva, incluye_iva)

    return {
        "contrato_id": contrato_id,
        "cliente_id": contrato.cliente_id,
        "periodo": periodo,
        "equipos": detalle_equipos,
        "equipos_sin_lectura": equipos_sin_lectura,
        "consumo_bn": consumo_total_bn,
        "paginas_bn_incluidas": paginas_bn_incluidas,
        "paginas_adicionales_bn": adicionales_bn,
        "valor_adicional_bn": valor_adicional_bn,
        "consumo_color": consumo_total_color,
        "paginas_color_incluidas": paginas_color_incluidas,
        "paginas_adicionales_color": adicionales_color,
        "valor_adicional_color": valor_adicional_color,
        "consumo_escaner": consumo_total_escaner,
        "escaneos_incluidos": escaneos_incluidos,
        "escaneos_adicionales": escaneos_adicionales,
        "valor_adicional_escaneo": valor_adicional_escaneo,
        "valor_mensual_base": valor_mensual_base,
        "otros_cargos": otros_cargos,
        "descuento": round(descuento, 2),
        "subtotal": subtotal,
        "incluye_iva": incluye_iva,
        "porcentaje_iva": porcentaje_iva,
        "base_sin_iva": base_sin_iva,
        "valor_iva": valor_iva,
        "total_facturado": total_facturado,
        "empresa_facturadora": contrato.empresa_facturadora.value if contrato.empresa_facturadora else None,
        "dia_maximo_pago": contrato.dia_maximo_pago,
        "inconsistencias": inconsistencias,
        "lecturas_sin_validar": lecturas_sin_validar,
        "avisos": avisos,
    }


def generar_facturacion(
    contrato_id, periodo, numero_factura, fecha_factura,
    estado_factura, empresa_factura=None, fecha_vencimiento=None,
    forzar=False,
):
    #Calcula la facturacion del contrato/periodo (sumando todos sus equipos activos) y crea el
    #registro en Facturacion. Devuelve None (sin crear nada) si calcular_facturacion() no pudo
    #calcular por falta de contrato, equipos o lecturas.
    #Bloquea la creacion (ValueError) si:
    #  - ya existe una factura de este contrato+periodo (evita duplicados).
    #  - se detectaron inconsistencias (equipo asignado que ya no existe en Equipos).
    #  - falta la lectura de este periodo para alguno de los equipos activos del contrato (evita
    #    facturar un consumo incompleto sin que el usuario lo sepa).
    #Los tres bloqueos se pueden saltar con forzar=True, para cuando el usuario ya vio la
    #advertencia y decide facturar de todas formas solo con los equipos que si tienen lectura.
    #Paso 16: ademas bloquea SIEMPRE (forzar no lo salta) si alguna lectura usada no esta validada:
    #validar es un permiso aparte ("Validar lecturas") y no se puede saltar desde facturacion.
    #Al guardar la factura, las lecturas usadas pasan a "facturada" en la misma transaccion.

    calculo = calcular_facturacion(contrato_id, periodo)
    if calculo is None:
        return None

    if calculo["lecturas_sin_validar"]:
        raise ValueError(
            "No se genero la factura: hay lecturas sin validar en este periodo ("
            + ", ".join(
                f"lectura {l['lectura_id']} del equipo {l['equipo_id']} en estado {l['estado']}"
                for l in calculo["lecturas_sin_validar"]
            )
            + "). Validalas primero."
        )

    if not forzar:
        ya_facturado = FacturacionRepositorio.obtener_por_contrato(contrato_id, periodo)
        if ya_facturado:
            raise ValueError(
                f"El contrato {contrato_id} ya tiene {len(ya_facturado)} factura(s) registrada(s) "
                f"para el periodo {periodo}. Usa forzar=True para crear otra de todos modos."
            )

        if calculo["inconsistencias"]:
            raise ValueError(
                "No se genero la factura por inconsistencias en los equipos del contrato: "
                + " | ".join(calculo["inconsistencias"])
            )

        if calculo["equipos_sin_lectura"]:
            raise ValueError(
                "No se genero la factura: faltan lecturas de este periodo para los equipos "
                + ", ".join(str(e) for e in calculo["equipos_sin_lectura"])
                + " del contrato. Usa forzar=True para facturar solo con los equipos que si "
                "tienen lectura."
            )

    # Si no se dio fecha de vencimiento, sale del "dia maximo de pago" del contrato.
    if fecha_vencimiento is None:
        fecha_vencimiento = fecha_vencimiento_factura(fecha_factura, calculo["dia_maximo_pago"])

    # Si al generar no se eligio empresa, se usa la que tiene el contrato.
    if empresa_factura is None and calculo["empresa_facturadora"]:
        empresa_factura = EmpresaFacturadora(calculo["empresa_facturadora"])

    sesion = SessionLocal()
    sesion.expire_on_commit = False
    try:
        # Con el contrato bloqueado se vuelve a mirar si ya se facturo: dos clics
        # (o dos personas) a la vez generaban dos facturas del mismo mes.
        sesion.query(Contratos.id).filter(Contratos.id == contrato_id).with_for_update().one()
        if not forzar and sesion.query(Facturacion.id).filter(
            Facturacion.contrato_id == contrato_id, Facturacion.periodo == periodo,
        ).first():
            raise ValueError(f"El contrato {contrato_id} ya tiene factura para el periodo {periodo}.")
        factura = FacturacionRepositorio.agregar(
            sesion=sesion,
            **_valores_factura(calculo, periodo, contrato_id, numero_factura, fecha_factura,
                               estado_factura, empresa_factura, fecha_vencimiento),
        )
        for detalle in calculo["equipos"]:
            LecturasRepositorio.cambiar_estado(
                detalle["lectura_id"], FACTURADA, sesion=sesion, factura_id=factura.id,
            )
        sesion.commit()
        return factura
    except Exception:
        sesion.rollback()
        raise
    finally:
        sesion.close()


def _valores_factura(calculo, periodo, contrato_id, numero_factura, fecha_factura,
                     estado_factura, empresa_factura, fecha_vencimiento):
    return dict(
        periodo=periodo,
        cliente_id=calculo["cliente_id"],
        contrato_id=contrato_id,
        numero_factura=numero_factura,
        fecha_factura=fecha_factura,
        estado_factura=estado_factura,
        empresa_factura=empresa_factura,
        fecha_vencimiento=fecha_vencimiento,
        valor_mensual_base=calculo["valor_mensual_base"],
        valor_adicionales_bn=calculo["valor_adicional_bn"],
        valor_adicionales_color=calculo["valor_adicional_color"],
        valor_adicionales_escaneo=calculo["valor_adicional_escaneo"],
        otros_cargos=calculo["otros_cargos"],
        subtotal=calculo["subtotal"],
        incluye_iva=calculo["incluye_iva"],
        porcentaje_iva=calculo["porcentaje_iva"],
        valor_iva=calculo["valor_iva"],
        total_facturado=calculo["total_facturado"],
    )