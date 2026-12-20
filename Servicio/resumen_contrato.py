# Ficha de un contrato (seccion 6 del documento): datos generales, equipos
# asociados (6.2), condiciones economicas con el valor mensual antes de IVA,
# IVA y total (6.3) y condiciones de servicio (6.4). Lo calculado no se guarda.
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.SedesRepositorio import SedesRepositorio
from Servicio.calculos_iva import calcular_iva
from Servicio.reglas_contratos import CAMPOS_DETALLE, MONEDA, dias_para_vencer, meses_entre
from Servicio.tiempos_servicio import cumplimiento_contrato

CAMPOS_BASE = [
    "id", "numero_contrato", "cliente_id", "estado_contrato", "tipo_contrato", "forma_legalizacion",
    "poliza_contrato", "poliza_seriedad", "fecha_inicio", "fecha_fin", "valor_mensual_base",
    "paginas_bn_incluidas", "paginas_color_incluidas", "valor_pagina_adicional_bn",
    "valor_pagina_adicional_color", "escaneos_incluidos", "valor_escaneo_adicional",
    "otros_cargos_mensuales", "incluye_iva", "porcentaje_iva",
]


def _valor(objeto, campo):
    valor = getattr(objeto, campo, None)
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    if hasattr(valor, "value"):  # Enum
        return valor.value
    return valor


def valor_mensual_contrato(contrato):
    """Mensualidad fija (sin paginas adicionales): base + otros cargos - descuento,
    separada en antes de IVA / IVA / total con la misma regla de la factura."""
    base = contrato.valor_mensual_base or 0
    otros = contrato.otros_cargos_mensuales or 0
    descuento = min(contrato.descuento_mensual or 0, base + otros)
    porcentaje = contrato.porcentaje_iva if contrato.porcentaje_iva is not None else 0
    antes_iva, iva, total = calcular_iva(base + otros - descuento, porcentaje, bool(contrato.incluye_iva))
    return {
        "moneda": MONEDA,
        "valor_mensual_base": round(base, 2),
        "otros_cargos_mensuales": round(otros, 2),
        "descuento_mensual": round(descuento, 2),
        "valor_antes_iva": antes_iva,
        "porcentaje_iva": porcentaje,
        "valor_iva": iva,
        "valor_total": total,
    }


def detalle_contrato(contrato_id, hoy=None):
    contrato = ContratosRepositorio.obtener_por_id(contrato_id)
    if not contrato:
        return None

    datos = {campo: _valor(contrato, campo) for campo in CAMPOS_BASE}
    datos.update({campo: _valor(contrato, campo) for campo in sorted(CAMPOS_DETALLE)})
    if contrato.empresa_facturadora is not None:
        datos["empresa_facturadora"] = _valor(contrato, "empresa_facturadora")

    cliente = ClientesRepositorio.obtener_por_id(contrato.cliente_id) if contrato.cliente_id else None
    sede = SedesRepositorio.obtener_por_id(contrato.sede_id) if contrato.sede_id else None

    equipos = []
    for asignacion in ContratoEquipoRepositorio.obtener_por_contrato(contrato.id, solo_activos=True):
        equipo = EquiposRepositorio.obtener_por_id(asignacion.equipo_id)
        equipos.append({
            "asignacion_id": asignacion.id,
            "equipo_id": asignacion.equipo_id,
            "numero_serie": equipo.numero_serie if equipo else None,
            "modelo": equipo.modelo if equipo else None,
            "tipo_equipo": equipo.tipo_equipo if equipo else None,
            "sede": asignacion.sede,
            "area_uso": asignacion.area_uso,
            "contador_inicial_bn": asignacion.contador_inicial_bn,
            "contador_inicial_color": asignacion.contador_inicial_color,
            "fecha_instalacion": _valor(asignacion, "fecha_instalacion"),
        })

    return {
        "contrato": datos,
        "cliente": {"id": cliente.id, "nombre": cliente.nombre} if cliente else None,
        "sede_principal": {"id": sede.id, "nombre_sede": sede.nombre_sede} if sede else None,
        "duracion_meses": contrato.duracion_meses or meses_entre(contrato.fecha_inicio, contrato.fecha_fin),
        "dias_para_vencer": dias_para_vencer(contrato, hoy),
        "valor_mensual": valor_mensual_contrato(contrato),
        "equipos": equipos,
        "cantidad_equipos": len(equipos),
        # Paso 17: tiempos de respuesta/solucion comprometidos y como se han cumplido.
        "cumplimiento_servicio": cumplimiento_contrato(contrato),
    }
