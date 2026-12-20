# Reglas de los correctivos (pasos 17 y 18, seccion 13.2): fecha y hora de
# solicitud, atencion y solucion en orden, listas de opciones y costos.
# Sin importaciones de repositorios para que CorrectivosRepositorio la use
# sin importaciones circulares.
from errores import ErrorDeNegocio

CAMPOS_FECHA_CASO = ("fecha_solicitud", "fecha_atencion", "fecha_solucion")
PRIORIDADES = ["alta", "media", "baja"]
MEDIOS_SOLICITUD = ["telefono", "correo", "whatsapp", "portal", "presencial", "otro"]
ESTADOS_CASO = ["abierto", "en_proceso", "cerrado", "pendiente_repuesto", "pendiente_autorizacion"]
ESTADOS_FINALES_EQUIPO = [
    "operativo", "operativo_con_observaciones", "en_reparacion", "requiere_cambio", "fuera_de_servicio",
]
# Paso 20: con el tipo de desplazamiento se toma el costo estandar (seccion 11.3).
TIPOS_DESPLAZAMIENTO = ["ninguno", "local", "fuera_ciudad"]
CAMPOS_COSTO = ("costo_repuestos", "costo_mano_obra", "costo_desplazamiento")
_LISTAS = {
    "prioridad": PRIORIDADES,
    "medio_solicitud": MEDIOS_SOLICITUD,
    "estado_caso": ESTADOS_CASO,
    "estado_final_equipo": ESTADOS_FINALES_EQUIPO,
    "tipo_desplazamiento": TIPOS_DESPLAZAMIENTO,
}
# Valor que deja la importacion de Excel en los textos que vienen vacios.
_VACIOS = (None, "", "N.A")


def validar_fechas_caso(valores):
    """Solicitud <= atencion <= solucion. 'valores' trae los valores finales."""
    solicitud, atencion, solucion = (
        valores.get("fecha_solicitud"), valores.get("fecha_atencion"), valores.get("fecha_solucion"),
    )
    if (atencion or solucion) and not solicitud:
        raise ErrorDeNegocio("Falta la fecha y hora de solicitud del correctivo.")
    if atencion and atencion < solicitud:
        raise ErrorDeNegocio("La fecha de atencion no puede ser anterior a la de solicitud.")
    if solucion and solucion < (atencion or solicitud):
        raise ErrorDeNegocio("La fecha de solucion no puede ser anterior a la de atencion ni a la de solicitud.")
    if solucion and not atencion:
        # Si se soluciono, se atendio: se toma la misma hora de solucion.
        valores["fecha_atencion"] = solucion
    return valores


def validar_y_completar(valores):
    """Valida un correctivo (dict con los valores finales). Modifica y devuelve 'valores'."""
    for campo, opciones in _LISTAS.items():
        if campo not in valores:
            continue
        if valores[campo] in _VACIOS:
            valores[campo] = None
            continue
        valor = str(valores[campo]).strip().lower().replace(" ", "_")
        if valor not in opciones:
            raise ErrorDeNegocio(f"Valor no valido para '{campo}'. Usa: {', '.join(opciones)}")
        valores[campo] = valor

    for campo in CAMPOS_COSTO:
        if (valores.get(campo) or 0) < 0:
            raise ErrorDeNegocio(f"'{campo}' no puede ser negativo.")

    for campo in ("cliente_id", "contrato_id", "equipo_id"):
        if valores.get(campo) is not None:
            valores[campo] = int(valores[campo])

    return validar_fechas_caso(valores)


def costo_total(caso):
    """Costo tecnico del caso (seccion 13.2): repuestos + mano de obra + desplazamiento."""
    return round(sum(getattr(caso, campo, 0) or 0 for campo in CAMPOS_COSTO), 2)
