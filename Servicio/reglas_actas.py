# Reglas de las actas de instalacion, cambio y retiro (paso 19, seccion 7).
# Sin importaciones de repositorios (las usan el repositorio y el servicio).
from datetime import datetime

from errores import ErrorDeNegocio

INSTALACION = "instalacion"
CAMBIO = "cambio"
RETIRO = "retiro"
TIPOS_ACTA = [INSTALACION, CAMBIO, RETIRO]
PREFIJOS = {INSTALACION: "INS", CAMBIO: "CAM", RETIRO: "RET"}

ESTADOS_FISICOS = ["excelente", "bueno", "regular", "malo"]
# Igual que reglas_equipos.RECOMENDACIONES (seccion 5.2).
RECOMENDACIONES = ["mantener_en_renta", "reparar", "vender", "dar_de_baja", "usar_como_respaldo"]

# Estado en que queda el equipo que se retira, segun la recomendacion tecnica.
ESTADO_EQUIPO_POR_RECOMENDACION = {
    "mantener_en_renta": "disponible",
    "reparar": "en_reparacion",
    "vender": "retirado",
    "dar_de_baja": "dado_de_baja",
    "usar_como_respaldo": "de_respaldo",
}
# Sin recomendacion: el retirado de un retiro vuelve a bodega; el de un cambio
# va a mantenimiento (como ya hacia "Cambios y retiros").
ESTADO_EQUIPO_SIN_RECOMENDACION = {RETIRO: "disponible", CAMBIO: "en_mantenimiento"}

CONTADORES = ("contador_bn", "contador_color", "contador_escaner")
CONTADORES_NUEVO = ("contador_nuevo_bn", "contador_nuevo_color", "contador_nuevo_escaner")
REQUERIDOS = {
    INSTALACION: ("contrato_id", "equipo_id", "fecha_acta", "tecnico_responsable", "persona_cliente", "contador_bn"),
    CAMBIO: ("equipo_id", "equipo_nuevo_id", "fecha_acta", "tecnico_responsable", "motivo",
             "contador_bn", "contador_nuevo_bn"),
    RETIRO: ("equipo_id", "fecha_acta", "tecnico_responsable", "motivo", "contador_bn"),
}
# El movimiento ya se hizo con estos datos: no se cambian editando el acta.
CAMPOS_FIJOS = {
    "numero_acta", "tipo_acta", "cliente_id", "contrato_id", "equipo_id", "equipo_nuevo_id", "fecha_acta",
    *CONTADORES, *CONTADORES_NUEVO,
}
CAMPOS_DEL_MOVIMIENTO = {"asignacion_id", "lectura_final_id"}
_VACIOS = (None, "", "N.A")


def _lista(valores, campo, opciones):
    if valores.get(campo) in _VACIOS:
        valores[campo] = None
        return
    valor = str(valores[campo]).strip().lower().replace(" ", "_")
    if valor not in opciones:
        raise ErrorDeNegocio(f"Valor no valido para '{campo}'. Usa: {', '.join(opciones)}")
    valores[campo] = valor


def validar_nueva(valores):
    """Valida un acta nueva. Modifica y devuelve 'valores'."""
    for campo in CAMPOS_DEL_MOVIMIENTO & set(valores):
        raise ErrorDeNegocio(f"'{campo}' lo llena el movimiento, no se digita.")
    _lista(valores, "tipo_acta", TIPOS_ACTA)
    tipo = valores["tipo_acta"]
    if tipo is None:
        raise ErrorDeNegocio(f"Falta el tipo de acta: {', '.join(TIPOS_ACTA)}.")
    for campo in ("estado_fisico", "recomendacion_tecnica"):
        if campo in valores:
            _lista(valores, campo, ESTADOS_FISICOS if campo == "estado_fisico" else RECOMENDACIONES)

    for campo in ("cliente_id", "contrato_id", "equipo_id", "equipo_nuevo_id", *CONTADORES, *CONTADORES_NUEVO):
        if valores.get(campo) is not None:
            valores[campo] = int(valores[campo])
            if campo.startswith("contador") and valores[campo] < 0:
                raise ErrorDeNegocio(f"'{campo}' no puede ser negativo.")

    faltan = [c for c in REQUERIDOS[tipo] if valores.get(c) in _VACIOS]
    if faltan:
        raise ErrorDeNegocio(f"Para un acta de {tipo} falta: {', '.join(faltan)}.")
    if tipo != CAMBIO:
        sobran = [c for c in ("equipo_nuevo_id", *CONTADORES_NUEVO) if valores.get(c) is not None]
        if sobran:
            raise ErrorDeNegocio(f"{', '.join(sobran)} solo aplica a un acta de cambio.")
    if tipo == CAMBIO and valores["equipo_nuevo_id"] == valores["equipo_id"]:
        raise ErrorDeNegocio("En un cambio, el equipo que se instala debe ser distinto del que se retira.")

    if isinstance(valores.get("numero_acta"), str):
        valores["numero_acta"] = valores["numero_acta"].strip().upper() or None
    return valores


def _iguales(actual, nuevo):
    # El formulario manda la fecha y hora sin segundos: se compara al minuto.
    if isinstance(actual, datetime) and isinstance(nuevo, datetime):
        return actual.replace(second=0, microsecond=0) == nuevo.replace(second=0, microsecond=0)
    return actual == nuevo


def validar_edicion(acta, campos):
    """Al editar solo se cambian datos descriptivos (firmas, observaciones...)."""
    for campo in CAMPOS_DEL_MOVIMIENTO & set(campos):
        raise ErrorDeNegocio(f"'{campo}' lo llena el movimiento, no se digita.")
    cambios = {k: v for k, v in campos.items() if not _iguales(getattr(acta, k, None), v)}
    fijos = sorted(CAMPOS_FIJOS & set(cambios))
    if fijos:
        raise ErrorDeNegocio(
            f"No se puede cambiar {', '.join(fijos)} en un acta ya registrada: el movimiento ya se hizo. "
            "Si hubo un error, registra un acta nueva que lo corrija."
        )
    for campo, opciones in (("estado_fisico", ESTADOS_FISICOS), ("recomendacion_tecnica", RECOMENDACIONES)):
        if campo in cambios:
            _lista(cambios, campo, opciones)
    return cambios


def siguiente_numero(tipo, numeros_existentes):
    """Siguiente consecutivo del tipo: INS-000001, INS-000002, ..."""
    prefijo = f"{PREFIJOS[tipo]}-"
    mayor = 0
    for numero in numeros_existentes:
        if numero and numero.startswith(prefijo) and numero[len(prefijo):].isdigit():
            mayor = max(mayor, int(numero[len(prefijo):]))
    return f"{prefijo}{mayor + 1:06d}"


def estado_equipo_retirado(tipo, recomendacion):
    return ESTADO_EQUIPO_POR_RECOMENDACION.get(recomendacion) or ESTADO_EQUIPO_SIN_RECOMENDACION[tipo]
