# Flujo de validacion de lecturas y calculo por lectura (paso 16, seccion 8).
#   - detalle_lectura(): seccion 8.1/8.2 para UNA lectura: contador anterior,
#     actual y consumo de B/N, color y escaner, mas lo que impide validarla.
#   - validar_lectura() / observar_lectura() / validar_lote(): cambian el
#     estado y dejan rastro en el historial. El permiso ("Validar lecturas",
#     Modulos/Permisos.py) lo revisa el router antes de llamar aqui.
# El paso a "facturada" lo hace FacturacionAutomatica.generar_facturacion().
from datetime import datetime

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Servicio.FacturacionAutomatica import _periodo_de_lectura
from Servicio.reglas_lecturas import (
    FACTURADA,
    OBSERVADA,
    PENDIENTE,
    REGISTRADA,
    VALIDADA,
    consumo,
    normalizar_estado,
)


def _texto(valor):
    return valor.isoformat() if isinstance(valor, datetime) else valor


def _orden(lectura):
    return (_periodo_de_lectura(lectura) or (0, 0), lectura.fecha_lectura or datetime.min, lectura.id)


def _lectura_anterior(lectura):
    """Ultima lectura del MISMO equipo y contrato de un periodo anterior (misma
    regla que la facturacion: se compara por periodo, no por fecha de toma)."""
    periodo = _periodo_de_lectura(lectura)
    if periodo is None:
        return None
    anteriores = [
        l for l in LecturasRepositorio.obtener_por_equipo(lectura.equipo_id)
        if l.id != lectura.id and l.contrato_id == lectura.contrato_id
        and _periodo_de_lectura(l) is not None and _periodo_de_lectura(l) < periodo
    ]
    return max(anteriores, key=_orden) if anteriores else None


def _contadores_iniciales(lectura):
    """Punto de partida si no hay lectura anterior: la asignacion del equipo en
    ese contrato y, si no hay, el contador inicial del equipo."""
    if lectura.contrato_id:
        for asignacion in ContratoEquipoRepositorio.obtener_por_contrato(lectura.contrato_id, solo_activos=False):
            if asignacion.equipo_id == lectura.equipo_id:
                return (asignacion.contador_inicial_bn or 0, asignacion.contador_inicial_color or 0,
                        asignacion.contador_inicial_escaner, "contador_inicial_asignacion")
    equipo = EquiposRepositorio.obtener_por_id(lectura.equipo_id)
    if equipo:
        return (equipo.contador_inicial_bn or 0, equipo.contador_inicial_color or 0,
                equipo.contador_inicial_escaner, "contador_inicial_equipo")
    return 0, 0, None, "sin_punto_de_partida"


def calcular_consumos(lectura):
    """Contador anterior, actual y consumo por tipo de contador, e
    inconsistencias (contador que bajo)."""
    anterior = _lectura_anterior(lectura)
    if anterior:
        base = (anterior.contador_bn or 0, anterior.contador_color or 0, anterior.contador_escaner, "lectura_anterior")
    else:
        base = _contadores_iniciales(lectura)
    anterior_bn, anterior_color, anterior_escaner, origen = base
    if anterior and anterior_escaner is None:
        # La lectura anterior no traia escaner: se intenta con el inicial.
        anterior_escaner = _contadores_iniciales(lectura)[2]

    filas = {}
    inconsistencias = []
    for nombre, etiqueta, actual, previo in (
        ("bn", "B/N", lectura.contador_bn, anterior_bn),
        ("color", "color", lectura.contador_color, anterior_color),
        ("escaner", "escaner", lectura.contador_escaner, anterior_escaner),
    ):
        if nombre == "escaner" and (actual is None or previo is None):
            # Sin contador de escaner, o primera lectura de escaner (queda de base).
            filas[nombre] = {"anterior": previo, "actual": actual, "consumo": None if actual is None else 0}
            continue
        valor, bajo = consumo(actual or 0, previo)
        if bajo:
            inconsistencias.append(f"El contador {etiqueta} bajo de {previo} a {actual}.")
        filas[nombre] = {"anterior": previo, "actual": actual, "consumo": valor}

    return {
        "lectura_anterior_id": anterior.id if anterior else None,
        "origen_contador_anterior": origen,
        "contadores": filas,
        "inconsistencias": inconsistencias,
    }


def detalle_lectura(lectura_id):
    lectura = LecturasRepositorio.obtener_por_id(lectura_id)
    if lectura is None:
        return None
    equipo = EquiposRepositorio.obtener_por_id(lectura.equipo_id)
    calculo = calcular_consumos(lectura)
    estado = normalizar_estado(lectura.estado_lectura)
    return {
        "lectura": {
            "id": lectura.id,
            "equipo_id": lectura.equipo_id,
            "serial": equipo.numero_serie if equipo else None,
            "contrato_id": lectura.contrato_id,
            "cliente_id": lectura.cliente_id,
            "periodo": lectura.periodo,
            "medio_lectura": lectura.medio_lectura,
            "responsable_lectura": lectura.responsable_lectura,
            "evidencia_lectura": lectura.evidencia_lectura,
            "observaciones": lectura.observaciones,
            "fecha_lectura": _texto(lectura.fecha_lectura),
            "estado_lectura": estado,
            "validada_por_id": lectura.validada_por_id,
            "fecha_validacion": _texto(lectura.fecha_validacion),
            "motivo_observacion": lectura.motivo_observacion,
            "factura_id": lectura.factura_id,
        },
        **calculo,
        "puede_validarse": estado in (REGISTRADA, OBSERVADA) and not calculo["inconsistencias"],
    }


def _registrar_historial(sesion, lectura_id, accion, usuario_id, anterior, nuevo, motivo=None):
    HistorialRepositorio.registrar(
        tipo_entidad="lecturas", entidad_id=lectura_id, accion=accion, usuario_id=usuario_id,
        campo="estado_lectura", valor_anterior=anterior, valor_nuevo=nuevo, motivo=motivo, sesion=sesion,
    )


def _obtener(lectura_id):
    lectura = LecturasRepositorio.obtener_por_id(lectura_id)
    if lectura is None:
        raise LookupError(f"La lectura {lectura_id} no existe.")
    return lectura


def validar_lectura(lectura_id, usuario_id):
    """registrada/observada -> validada. No valida si el contador bajo."""
    lectura = _obtener(lectura_id)
    estado = normalizar_estado(lectura.estado_lectura)
    if estado == PENDIENTE:
        raise ErrorDeNegocio(f"La lectura {lectura_id} esta pendiente: registra los contadores antes de validarla.")
    if estado == VALIDADA:
        raise ErrorDeNegocio(f"La lectura {lectura_id} ya esta validada.")
    if estado == FACTURADA:
        raise ErrorDeNegocio(f"La lectura {lectura_id} ya fue facturada.")

    inconsistencias = calcular_consumos(lectura)["inconsistencias"]
    if inconsistencias:
        raise ErrorDeNegocio(
            f"No se puede validar la lectura {lectura_id}: " + " ".join(inconsistencias)
            + " Corrige el contador u observala."
        )

    sesion = SessionLocal()
    sesion.expire_on_commit = False
    try:
        actualizada = LecturasRepositorio.cambiar_estado(
            lectura_id, VALIDADA, sesion=sesion,
            validada_por_id=usuario_id, fecha_validacion=datetime.utcnow(),
        )
        _registrar_historial(sesion, lectura_id, "validar", usuario_id, estado, VALIDADA)
        sesion.commit()
        return actualizada
    except Exception:
        sesion.rollback()
        raise
    finally:
        sesion.close()


def observar_lectura(lectura_id, usuario_id, motivo):
    """registrada/validada -> observada, con el motivo (que corregir)."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise ErrorDeNegocio("Escribe el motivo de la observacion (que hay que corregir).")
    lectura = _obtener(lectura_id)
    estado = normalizar_estado(lectura.estado_lectura)
    if estado == FACTURADA:
        raise ErrorDeNegocio(f"La lectura {lectura_id} ya fue facturada: no se puede observar.")
    if estado == PENDIENTE:
        raise ErrorDeNegocio(f"La lectura {lectura_id} esta pendiente: todavia no hay contadores que observar.")

    sesion = SessionLocal()
    sesion.expire_on_commit = False
    try:
        actualizada = LecturasRepositorio.cambiar_estado(
            lectura_id, OBSERVADA, sesion=sesion,
            motivo_observacion=motivo, validada_por_id=None, fecha_validacion=None,
        )
        _registrar_historial(sesion, lectura_id, "observar", usuario_id, estado, OBSERVADA, motivo)
        sesion.commit()
        return actualizada
    except Exception:
        sesion.rollback()
        raise
    finally:
        sesion.close()


def validar_lote(lectura_ids, usuario_id):
    """Valida varias lecturas (p. ej. todas las del mes). Cada una por su
    cuenta: una que falle no frena a las demas."""
    validadas, errores = [], []
    for lectura_id in dict.fromkeys(lectura_ids):  # sin repetidos, en orden
        try:
            validar_lectura(lectura_id, usuario_id)
            validadas.append(lectura_id)
        except (ErrorDeNegocio, LookupError) as exc:
            errores.append({"lectura_id": lectura_id, "error": str(exc)})
    return {"validadas": validadas, "errores": errores}
