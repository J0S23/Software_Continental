# Reglas y calculos de contratos (paso 14, seccion 6 del documento).
import calendar
from datetime import datetime, timedelta

from errores import ErrorDeNegocio

# Opciones de la seccion 6.1 / 6.4. Valores en minuscula y sin tildes porque el
# resto del sistema compara estado_contrato == "activo".
ESTADOS_CONTRATO = [
    "prospecto", "en_aprobacion", "activo", "suspendido", "vencido", "renovado", "finalizado", "cancelado",
]
TIPOS_CONTRATO = [
    "renta_mensual", "bolsa_de_paginas", "outsourcing", "comodato_con_consumo",
    "contrato_publico", "contrato_privado", "otro",
]
FORMAS_LEGALIZACION = [
    "contrato_firmado", "orden_de_compra", "aceptacion_por_correo", "adjudicacion", "otro",
]
FRECUENCIAS_PREVENTIVO = ["mensual", "bimestral", "trimestral", "semestral", "anual"]
FORMAS_PAGO = ["transferencia", "consignacion", "cheque", "efectivo", "otra"]
MONEDA = "COP"

# Columnas nuevas del paso 14 que el repositorio acepta como **detalles.
CAMPOS_DETALLE = {
    "sede_id", "ejecutivo_comercial", "responsable_operativo", "duracion_meses",
    "numero_orden_compra", "fecha_aprobacion", "fecha_instalacion", "fecha_proxima_renovacion",
    "observaciones_contractuales", "descuento_mensual", "forma_pago", "dia_corte",
    "dia_facturacion", "dia_maximo_pago", "retenciones_aplicables", "observaciones_economicas",
    "tiempo_respuesta_horas", "tiempo_solucion_horas", "horario_atencion", "preventivo_incluido",
    "frecuencia_preventivo", "correctivo_incluido", "repuestos_incluidos", "toner_incluido",
    "toner_respaldo_en_sitio", "equipo_respaldo_incluido", "condiciones_equipo_respaldo",
    "servicios_excluidos", "condiciones_electricas", "penalidades", "observaciones_servicio",
}
CAMPOS_ENTEROS = {
    "sede_id", "duracion_meses", "dia_corte", "dia_facturacion", "dia_maximo_pago",
    "tiempo_respuesta_horas", "tiempo_solucion_horas",
}


def meses_entre(inicio, fin):
    """Duracion en meses de un contrato: 01-ene a 31-dic = 12; 15-ene a
    14-ene del ano siguiente = 12. Un mes empezado cuenta completo."""
    if not inicio or not fin:
        return None
    meses = (fin.year - inicio.year) * 12 + (fin.month - inicio.month)
    if fin.day >= inicio.day:
        meses += 1
    return max(meses, 0)


def validar_y_completar(valores):
    """Valida un contrato (dict con los valores finales, nuevos o ya guardados)
    y completa lo calculable. Modifica y devuelve 'valores'."""
    for campo in CAMPOS_ENTEROS:
        if valores.get(campo) is not None:
            valores[campo] = int(valores[campo])

    for campo in ("dia_corte", "dia_facturacion", "dia_maximo_pago"):
        dia = valores.get(campo)
        if dia is not None and not 1 <= dia <= 31:
            raise ErrorDeNegocio(f"'{campo}' debe ser un dia del mes entre 1 y 31.")

    for campo in ("descuento_mensual", "tiempo_respuesta_horas", "tiempo_solucion_horas", "duracion_meses"):
        if (valores.get(campo) or 0) < 0:
            raise ErrorDeNegocio(f"'{campo}' no puede ser negativo.")

    # Seccion 6.4: la solucion no puede comprometerse antes que la respuesta.
    respuesta, solucion = valores.get("tiempo_respuesta_horas"), valores.get("tiempo_solucion_horas")
    if respuesta and solucion and solucion < respuesta:
        raise ErrorDeNegocio("El tiempo de solucion comprometido no puede ser menor que el de respuesta.")

    inicio, fin = valores.get("fecha_inicio"), valores.get("fecha_fin")
    if inicio and fin and fin < inicio:
        raise ErrorDeNegocio("La fecha de finalizacion no puede ser anterior a la de inicio.")

    descuento = valores.get("descuento_mensual") or 0
    if descuento and descuento > (valores.get("valor_mensual_base") or 0) + (valores.get("otros_cargos_mensuales") or 0):
        raise ErrorDeNegocio("El descuento no puede ser mayor que la mensualidad mas los otros cargos.")

    if valores.get("duracion_meses") is None and inicio and fin:
        valores["duracion_meses"] = meses_entre(inicio, fin)
    return valores


def dias_para_vencer(contrato, hoy=None):
    """Dias que faltan para fecha_fin (negativo si ya vencio). None sin fecha."""
    if not contrato.fecha_fin:
        return None
    hoy = hoy or datetime.utcnow()
    return (contrato.fecha_fin.date() - hoy.date()).days


def fecha_vencimiento_factura(fecha_factura, dia_maximo_pago):
    """Primera fecha con ese dia del mes DESPUES de la fecha de la factura
    (si el mes no tiene ese dia, el ultimo dia del mes)."""
    if not fecha_factura or not dia_maximo_pago:
        return None
    anio, mes = fecha_factura.year, fecha_factura.month
    for _ in range(2):
        dia = min(dia_maximo_pago, calendar.monthrange(anio, mes)[1])
        candidata = fecha_factura.replace(year=anio, month=mes, day=dia)
        if candidata > fecha_factura:
            return candidata
        mes, anio = (1, anio + 1) if mes == 12 else (mes + 1, anio)
    return fecha_factura + timedelta(days=30)
