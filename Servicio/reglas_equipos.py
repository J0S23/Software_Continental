# Reglas de equipos (paso 15, seccion 5 del documento).
from datetime import datetime

from errores import ErrorDeNegocio
from Modulos.enums import EstadoEquipo, TipoEquipo

# Opciones de la seccion 5.1 / 5.2. En minuscula y con guion bajo porque el
# resto del sistema compara estado_equipo == "instalado", "disponible", etc.
# Tipos y estados salen de los Enum que ya existian en Modulos/enums.py (la
# columna sigue siendo texto, el Enum solo da la lista).
TIPOS_EQUIPO = [t.value for t in TipoEquipo]
TECNOLOGIAS = ["laser", "inyeccion", "tinta", "otro"]
COLOR = ["Si", "No"]
FUNCIONES = ["impresion", "copia", "escaneo", "fax", "duplex", "red", "alimentador_automatico"]
ESTADOS_EQUIPO = [e.value for e in EstadoEquipo]
ESTADOS_TECNICOS = ["optimo", "bueno", "regular", "critico", "no_apto_para_renta"]
RECOMENDACIONES = ["mantener_en_renta", "reparar", "vender", "dar_de_baja", "usar_como_respaldo"]

# Columnas nuevas del paso 15 que el repositorio acepta como **detalles.
CAMPOS_DETALLE = {
    "codigo_interno", "marca", "funciones", "velocidad_ppm", "tamano_papel", "capacidad_mensual",
    "anio_fabricacion", "fecha_ingreso", "proveedor", "valor_adquisicion", "valor_estimado_actual",
    "vida_util_meses", "ubicacion_actual", "observaciones", "unidad_imagen", "observaciones_tecnicas",
    "contador_inicial_escaner",  # paso 16
}
CAMPOS_ENTEROS = {
    "velocidad_ppm", "capacidad_mensual", "anio_fabricacion", "vida_util_meses", "contador_inicial_escaner",
}
CAMPOS_NO_NEGATIVOS = CAMPOS_ENTEROS | {
    "valor_adquisicion", "valor_estimado_actual", "contador_inicial_bn", "contador_inicial_color",
}


def normalizar_funciones(funciones):
    """Acepta lista o texto separado por comas; devuelve texto limpio sin
    repetidos, o error si trae una funcion que no esta en la lista."""
    if funciones in (None, ""):
        return None
    partes = funciones if isinstance(funciones, (list, tuple)) else str(funciones).split(",")
    limpias = []
    for parte in partes:
        nombre = str(parte).strip().lower().replace(" ", "_")
        if not nombre:
            continue
        if nombre not in FUNCIONES:
            raise ErrorDeNegocio(f"Funcion '{parte}' no valida. Usa: {', '.join(FUNCIONES)}")
        if nombre not in limpias:
            limpias.append(nombre)
    return ", ".join(limpias) or None


def validar_y_completar(valores, hoy=None):
    """Valida un equipo (dict con los valores finales). Modifica y devuelve 'valores'."""
    for campo in CAMPOS_ENTEROS:
        if valores.get(campo) is not None:
            valores[campo] = int(valores[campo])

    for campo in CAMPOS_NO_NEGATIVOS:
        if (valores.get(campo) or 0) < 0:
            raise ErrorDeNegocio(f"'{campo}' no puede ser negativo.")

    anio = valores.get("anio_fabricacion")
    anio_actual = (hoy or datetime.utcnow()).year
    if anio is not None and not 1980 <= anio <= anio_actual + 1:
        raise ErrorDeNegocio(f"El ano de fabricacion debe estar entre 1980 y {anio_actual + 1}.")

    if "funciones" in valores:
        valores["funciones"] = normalizar_funciones(valores["funciones"])

    for campo in ("numero_serie", "codigo_interno"):
        if isinstance(valores.get(campo), str):
            valores[campo] = valores[campo].strip() or None
    return valores


def depreciacion_mensual(equipo):
    """Costo mensual estimado de depreciacion (seccion 11): valor de
    adquisicion repartido en la vida util. None si falta alguno."""
    if not equipo.valor_adquisicion or not equipo.vida_util_meses:
        return None
    return round(equipo.valor_adquisicion / equipo.vida_util_meses, 2)


def meses_de_uso(equipo, hoy=None):
    """Meses desde que entro al inventario (o se creo el registro)."""
    inicio = equipo.fecha_ingreso or equipo.fecha_creacion
    if not inicio:
        return None
    hoy = hoy or datetime.utcnow()
    return max((hoy.year - inicio.year) * 12 + (hoy.month - inicio.month), 0)
