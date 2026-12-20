# Movimiento fisico que hace un acta al registrarse (paso 19, seccion 7).
# Todo corre en la sesion del acta: si algo falla, no queda ni el acta ni el
# movimiento a medias.
#   - Instalacion: crea la asignacion del equipo al contrato con los contadores
#     iniciales del acta y deja el equipo "instalado".
#   - Retiro: cierra la asignacion activa, registra una lectura con el contador
#     final (para cobrar el ultimo periodo) y deja el equipo segun la
#     recomendacion tecnica (por defecto, "disponible").
#   - Cambio: retiro del equipo viejo + instalacion del nuevo en el mismo contrato.
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Equipos import Equipos
from errores import ErrorDeNegocio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Servicio.reglas_actas import CAMBIO, INSTALACION, RETIRO, estado_equipo_retirado

ESTADOS_NO_INSTALABLES = {"en_reparacion", "retirado", "dado_de_baja"}


def _equipo(db, equipo_id):
    equipo = db.query(Equipos).filter(Equipos.id == equipo_id).first()
    if not equipo:
        raise ErrorDeNegocio(f"El equipo {equipo_id} no existe.")
    return equipo


def _instalar(db, valores, equipo_id, contadores, sede):
    equipo = _equipo(db, equipo_id)
    if (equipo.estado_equipo or "").strip().lower() in ESTADOS_NO_INSTALABLES:
        raise ErrorDeNegocio(f"El equipo {equipo_id} esta '{equipo.estado_equipo}': no se puede instalar.")
    asignacion = ContratoEquipoRepositorio.agregar(
        contrato_id=valores["contrato_id"], equipo_id=equipo_id, sede=sede,
        contador_inicial_bn=contadores[0] or 0, contador_inicial_color=contadores[1] or 0,
        contador_inicial_escaner=contadores[2], usuario_responsable=valores.get("persona_cliente"),
        observaciones=f"Acta {valores['numero_acta']}", fecha_instalacion=valores["fecha_acta"],
        actualizar_estado_equipo=False, sesion=db,
    )
    equipo.estado_equipo = "instalado"
    equipo.contrato_id = valores["contrato_id"]
    equipo.cliente_id = valores.get("cliente_id")
    return asignacion


def _verificar_contador_final(asignacion, valores):
    """El contador final no puede ser menor que el inicial de la asignacion ni
    que la ultima lectura del equipo en ese contrato."""
    lecturas = [
        l for l in LecturasRepositorio.obtener_por_equipo(asignacion.equipo_id)
        if l.contrato_id == asignacion.contrato_id
    ]
    for campo, inicial in (("contador_bn", asignacion.contador_inicial_bn),
                           ("contador_color", asignacion.contador_inicial_color),
                           ("contador_escaner", asignacion.contador_inicial_escaner)):
        final = valores.get(campo)
        if final is None:
            continue
        previos = [inicial or 0] + [getattr(l, campo) or 0 for l in lecturas if getattr(l, campo) is not None]
        if final < max(previos):
            raise ErrorDeNegocio(
                f"El {campo.replace('_', ' ')} final ({final}) es menor que el ultimo registrado ({max(previos)})."
            )


def _retirar(db, valores, tipo):
    asignacion = (
        db.query(ContratoEquipo)
        .filter(ContratoEquipo.equipo_id == valores["equipo_id"], ContratoEquipo.estado_actual == "activo")
        .first()
    )
    if not asignacion:
        raise ErrorDeNegocio(f"El equipo {valores['equipo_id']} no esta instalado en ningun contrato.")
    if valores.get("contrato_id") and valores["contrato_id"] != asignacion.contrato_id:
        raise ErrorDeNegocio(
            f"El equipo {valores['equipo_id']} esta instalado en el contrato {asignacion.contrato_id}, "
            f"no en el {valores['contrato_id']}."
        )
    valores["contrato_id"] = asignacion.contrato_id
    _completar_cliente(db, valores)
    _verificar_contador_final(asignacion, valores)

    asignacion.estado_actual = "retirado"
    asignacion.fecha_retiro = valores["fecha_acta"]

    fecha = valores["fecha_acta"]
    lectura = LecturasRepositorio.agregar(
        equipo_id=valores["equipo_id"], medio_lectura="presencial", estado_lectura="registrada",
        contador_bn=valores.get("contador_bn"), contador_color=valores.get("contador_color"),
        contador_escaner=valores.get("contador_escaner"), contrato_id=asignacion.contrato_id,
        cliente_id=valores.get("cliente_id"), periodo=f"{fecha.month:02d}-{fecha.year}", fecha_lectura=fecha,
        responsable_lectura=valores.get("tecnico_responsable"),
        observaciones=f"Lectura final del acta {valores['numero_acta']}", sesion=db,
    )

    equipo = _equipo(db, valores["equipo_id"])
    equipo.estado_equipo = estado_equipo_retirado(tipo, valores.get("recomendacion_tecnica"))
    equipo.contrato_id = None
    equipo.cliente_id = None
    return asignacion, lectura


def _completar_cliente(db, valores):
    contrato = db.query(Contratos).filter(Contratos.id == valores["contrato_id"]).first()
    if not contrato:
        raise ErrorDeNegocio(f"El contrato {valores['contrato_id']} no existe.")
    if not valores.get("cliente_id"):
        valores["cliente_id"] = contrato.cliente_id


def registrar_movimiento(db, valores):
    """Hace el movimiento del acta y llena asignacion_id / lectura_final_id
    (y contrato/cliente si no venian). Modifica y devuelve 'valores'."""
    tipo = valores["tipo_acta"]
    if tipo == INSTALACION:
        _completar_cliente(db, valores)
        contadores = tuple(valores.get(c) for c in ("contador_bn", "contador_color", "contador_escaner"))
        asignacion = _instalar(db, valores, valores["equipo_id"], contadores, valores.get("sede"))
        valores["asignacion_id"] = asignacion.id
    elif tipo == RETIRO:
        asignacion, lectura = _retirar(db, valores, RETIRO)
        valores["asignacion_id"] = asignacion.id
        valores["lectura_final_id"] = lectura.id
        valores["sede"] = valores.get("sede") or asignacion.sede
    elif tipo == CAMBIO:
        vieja, lectura = _retirar(db, valores, CAMBIO)
        db.flush()  # la asignacion vieja ya no esta activa antes de instalar el nuevo
        contadores = tuple(valores.get(c) for c in ("contador_nuevo_bn", "contador_nuevo_color", "contador_nuevo_escaner"))
        nueva = _instalar(db, valores, valores["equipo_nuevo_id"], contadores, valores.get("sede") or vieja.sede)
        valores["asignacion_id"] = nueva.id
        valores["lectura_final_id"] = lectura.id
        valores["sede"] = valores.get("sede") or vieja.sede
    return valores
