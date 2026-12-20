# Reglas de los correctivos (paso 17, seccion 13.2): fecha y hora de
# solicitud, atencion y solucion en orden. Aparte de tiempos_servicio.py para
# que ServicioRepositorio la pueda usar sin importaciones circulares.
from errores import ErrorDeNegocio

CAMPOS_FECHA_CASO = ("fecha_solicitud", "fecha_atencion", "fecha_solucion")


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
