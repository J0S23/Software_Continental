# Reglas de lecturas (paso 16, seccion 8 del documento).
#
# Flujo de estados:
#   pendiente  -> registrada        al digitar los contadores (formulario o Excel)
#   registrada -> validada          "Validar lecturas" (Servicio/flujo_lecturas.py)
#   registrada -> observada         quien valida encuentra un problema
#   validada   -> observada         se reabre una lectura ya validada
#   observada  -> registrada        al corregir los contadores
#   validada   -> facturada         solo la facturacion automatica
# Desde el formulario o la importacion solo se puede dejar una lectura en
# "pendiente" o "registrada": validar/observar/facturar tienen su propio
# endpoint y permiso, para que nadie se salte la validacion editando el estado.
from errores import ErrorDeNegocio

PENDIENTE = "pendiente"
REGISTRADA = "registrada"
VALIDADA = "validada"
OBSERVADA = "observada"
FACTURADA = "facturada"

ESTADOS_LECTURA = [PENDIENTE, REGISTRADA, VALIDADA, OBSERVADA, FACTURADA]
# Los unicos que se pueden poner a mano (formulario / Excel).
ESTADOS_MANUALES = [PENDIENTE, REGISTRADA]
# Estados con los que una lectura ya se puede cobrar.
ESTADOS_FACTURABLES = {VALIDADA, FACTURADA}
MEDIOS_LECTURA = ["presencial", "remota", "reporte_cliente", "sistema", "foto"]

CONTADORES = ("contador_bn", "contador_color", "contador_escaner")
# Si cambia alguno de estos en una lectura validada u observada, vuelve a
# "registrada" y hay que validarla otra vez.
CAMPOS_QUE_REABREN = set(CONTADORES) | {"equipo_id", "contrato_id", "periodo"}
# Lo unico que se deja tocar en una lectura ya facturada.
CAMPOS_EDITABLES_FACTURADA = {"observaciones", "evidencia_lectura"}
# Los llena el flujo, nunca el formulario.
CAMPOS_DEL_FLUJO = {"validada_por_id", "fecha_validacion", "motivo_observacion", "factura_id"}
# Columnas del paso 16 que el repositorio acepta como **detalles.
CAMPOS_DETALLE = {"contador_escaner", "responsable_lectura", "evidencia_lectura", "observaciones"}

# Valor que deja la importacion de Excel en los textos que vienen vacios.
_VACIOS = (None, "", "N.A")


def normalizar_estado(estado):
    if estado in _VACIOS:
        return REGISTRADA
    return str(estado).strip().lower()


def normalizar_periodo(periodo):
    """Acepta 'MM-YYYY', 'M-YYYY', 'YYYY-MM' o con '/'; guarda 'MM-YYYY'."""
    if periodo in _VACIOS:
        return None
    partes = str(periodo).strip().replace("/", "-").split("-")
    try:
        if len(partes) != 2:
            raise ValueError
        primero, segundo = int(partes[0]), int(partes[1])
    except ValueError:
        raise ErrorDeNegocio(f"Periodo invalido: '{periodo}'. Usa el formato MM-YYYY.") from None
    mes, anio = (segundo, primero) if primero > 12 else (primero, segundo)
    if not 1 <= mes <= 12 or not 2000 <= anio <= 2100:
        raise ErrorDeNegocio(f"Periodo invalido: '{periodo}'. Usa el formato MM-YYYY.")
    return f"{mes:02d}-{anio}"


def validar_y_completar(valores):
    """Valida una lectura (dict con los valores que llegan). Modifica y
    devuelve 'valores'. No decide transiciones: eso es aplicar_edicion()."""
    for campo in CONTADORES:
        if campo in valores and valores[campo] is not None:
            valores[campo] = int(valores[campo])
            if valores[campo] < 0:
                raise ErrorDeNegocio(f"'{campo}' no puede ser negativo.")

    for campo in ("equipo_id", "contrato_id", "cliente_id"):
        if valores.get(campo) is not None:
            valores[campo] = int(valores[campo])

    if "periodo" in valores:
        valores["periodo"] = normalizar_periodo(valores["periodo"])

    if "medio_lectura" in valores and valores["medio_lectura"] not in _VACIOS:
        medio = str(valores["medio_lectura"]).strip().lower()
        if medio not in MEDIOS_LECTURA:
            raise ErrorDeNegocio(f"Medio de lectura no valido. Usa: {', '.join(MEDIOS_LECTURA)}")
        valores["medio_lectura"] = medio

    for campo in ("responsable_lectura", "evidencia_lectura", "observaciones"):
        if isinstance(valores.get(campo), str):
            valores[campo] = valores[campo].strip() or None
    return valores


def estado_inicial(estado):
    """Estado con el que se crea una lectura."""
    estado = normalizar_estado(estado)
    if estado not in ESTADOS_MANUALES:
        raise ErrorDeNegocio(
            f"Una lectura nueva solo puede quedar 'pendiente' o 'registrada' (llego '{estado}'). "
            "Validala despues con la accion Validar."
        )
    return estado


def aplicar_edicion(lectura, campos):
    """Decide que se guarda al editar 'lectura' con 'campos' (formulario o
    Excel). Devuelve el dict final a guardar o lanza ErrorDeNegocio."""
    for campo in CAMPOS_DEL_FLUJO & set(campos):
        raise ErrorDeNegocio(f"'{campo}' lo llena el flujo de validacion, no se edita a mano.")

    estado_actual = normalizar_estado(lectura.estado_lectura)
    cambios = {k: v for k, v in campos.items() if getattr(lectura, k, None) != v}

    estado_pedido = cambios.pop("estado_lectura", None)
    if estado_pedido is not None:
        estado_pedido = normalizar_estado(estado_pedido)
        if estado_pedido == estado_actual:
            estado_pedido = None

    if estado_actual == FACTURADA:
        prohibidos = set(cambios) - CAMPOS_EDITABLES_FACTURADA
        if prohibidos or estado_pedido:
            raise ErrorDeNegocio(
                "La lectura ya fue facturada: solo se pueden cambiar observaciones y evidencia. "
                "Si el contador estaba mal, anula la factura y registra una lectura de ajuste."
            )
        return cambios

    if estado_pedido is not None and estado_pedido not in ESTADOS_MANUALES:
        raise ErrorDeNegocio(
            f"No se puede pasar una lectura a '{estado_pedido}' editandola. "
            "Usa las acciones Validar u Observar."
        )

    reabre = bool(CAMPOS_QUE_REABREN & set(cambios))
    if estado_actual in (VALIDADA, OBSERVADA) and (reabre or estado_pedido):
        # Cambio de contadores (o se pidio volver a registrada/pendiente):
        # la validacion anterior ya no vale.
        cambios["estado_lectura"] = estado_pedido or REGISTRADA
        cambios["validada_por_id"] = None
        cambios["fecha_validacion"] = None
        if estado_actual == VALIDADA:
            cambios["motivo_observacion"] = None
    elif estado_pedido is not None:
        cambios["estado_lectura"] = estado_pedido
    elif estado_actual == PENDIENTE and set(CONTADORES) & set(cambios):
        # Se digitaron los contadores de una lectura que estaba pendiente.
        cambios["estado_lectura"] = REGISTRADA
    return cambios


def consumo(actual, anterior):
    """(consumo, inconsistente). Consumo = actual - anterior, nunca negativo;
    inconsistente si el contador bajo. None si la lectura no trae ese contador."""
    if actual is None:
        return None, False
    anterior = anterior or 0
    return max(0, actual - anterior), actual < anterior


def adicionales(consumo_total, incluidos):
    """Seccion 8.2: si el consumo no pasa lo incluido, los adicionales son 0."""
    return max(0, (consumo_total or 0) - (incluidos or 0))
