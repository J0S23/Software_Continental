# Registro, login, sesion y administracion de cuentas.
#
# La sesion va en una cookie firmada (no cifrada) con el id del usuario y su
# version_sesion. En cada peticion se revisa contra la base que la cuenta siga
# activa y aprobada y que la version coincida: por eso desactivar, rechazar,
# cambiar la clave o cerrar sesion surten efecto de inmediato.
#
# Las rutas que calculan bcrypt son "def" y no "async def": el calculo tarda
# ~0,2 s y asi corre en un hilo aparte sin frenar a los demas usuarios.
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, EmailStr, Field, field_validator
from slowapi.util import get_remote_address
from sqlalchemy.exc import IntegrityError

from base_de_datos import logger
from configuracion import PRODUCCION, SECRET_KEY, limiter
from Modulos.enums import EstadoAprobacion, RolUsuario
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio import bloqueo_acceso
from Servicio.reglas_usuarios import (
    contrasena_temporal,
    errores_contrasena,
    hash_contrasena,
    verificar_contrasena,
)

router = APIRouter(prefix="/auth", tags=["auth"])

serializador_sesion = URLSafeTimedSerializer(SECRET_KEY, salt="sesion-usuario")

NOMBRE_COOKIE_SESION = "session"
DURACION_SESION_SEGUNDOS = 60 * 60 * 8
MENSAJE_REGISTRO = "Registro recibido, pendiente de aprobación"


def _validar_contrasena_nueva(valor):
    errores = errores_contrasena(valor)
    if errores:
        raise ValueError(f"La contraseña debe tener {', '.join(errores)}")
    return valor


class RegistroRequest(BaseModel):
    email: EmailStr
    contrasena: str = Field(max_length=200)
    rol: RolUsuario

    _contrasena = field_validator("contrasena")(_validar_contrasena_nueva)

    @field_validator("rol")
    @classmethod
    def rol_solicitable(cls, valor):
        # El administrador si puede dar este rol al aprobar; que no llegue ya
        # marcado evita aprobarlo por descuido.
        if valor == RolUsuario.ADMINISTRADOR_GENERAL:
            raise ValueError("El rol Administrador general no se puede solicitar: lo asigna otro administrador")
        return valor


class LoginRequest(BaseModel):
    email: EmailStr
    contrasena: str = Field(max_length=200)


class CambiarContrasenaRequest(BaseModel):
    actual: str = Field(max_length=200)
    nueva: str = Field(max_length=200)

    _nueva = field_validator("nueva")(_validar_contrasena_nueva)


class AprobarRequest(BaseModel):
    rol: RolUsuario


class EstadoCuentaRequest(BaseModel):
    activo: bool


# ------------------------------- sesion -------------------------------

def _poner_cookie(request, response, usuario):
    token = serializador_sesion.dumps({"usuario_id": usuario.id, "v": usuario.version_sesion})
    response.set_cookie(
        key=NOMBRE_COOKIE_SESION, value=token, httponly=True, samesite="lax",
        secure=PRODUCCION or request.url.scheme == "https", max_age=DURACION_SESION_SEGUNDOS,
    )


def leer_sesion(token_sesion: str):
    # Devuelve None si el token fue alterado o si excede max_age (sesion expirada).
    try:
        datos = serializador_sesion.loads(token_sesion, max_age=DURACION_SESION_SEGUNDOS)
    except BadSignature:
        return None
    return datos if isinstance(datos, dict) and "usuario_id" in datos else None


def _usuario_de_sesion(request):
    token_sesion = request.cookies.get(NOMBRE_COOKIE_SESION)
    if not token_sesion:
        raise HTTPException(status_code=401, detail="No has iniciado sesión")
    datos = leer_sesion(token_sesion)
    usuario = UsuariosRepositorio.obtener_por_id(datos["usuario_id"]) if datos else None
    if (
        usuario is None or not usuario.activo
        or usuario.estado_aprobacion != EstadoAprobacion.APROBADO
        or datos.get("v") != usuario.version_sesion
    ):
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada")
    return usuario


def get_sesion_basica(request: Request):
    """Sesion valida, aunque el usuario todavia deba cambiar su clave temporal.
    Solo para ver la propia sesion, cambiar la clave y salir."""
    return _usuario_de_sesion(request)


def get_current_user(request: Request):
    """Dependencia de FastAPI para cualquier endpoint que exija sesion: 401 si
    no hay una valida; 403 si entro con una clave temporal y no la ha cambiado."""
    usuario = _usuario_de_sesion(request)
    if usuario.debe_cambiar_contrasena:
        raise HTTPException(status_code=403, detail="Debes cambiar tu contraseña temporal antes de continuar")
    return usuario


def requerir_administrador(usuario=Depends(get_current_user)):
    """Dependencia que ademas exige rol Administrador general. Usarla en vez
    de get_current_user cuando el endpoint es de administracion."""
    if usuario.rol != RolUsuario.ADMINISTRADOR_GENERAL:
        raise HTTPException(status_code=403, detail="Requiere rol Administrador general")
    return usuario


def _serializar_usuario(usuario):
    # No incluye password_hash: este endpoint lo consume el admin, no hace falta exponerlo.
    return {
        "id": usuario.id,
        "nombre_usuario": usuario.nombre_usuario,
        "email": usuario.email,
        "rol": usuario.rol.value if usuario.rol else None,
        "estado": usuario.estado,
        "activo": usuario.activo,
        "estado_aprobacion": usuario.estado_aprobacion.value if usuario.estado_aprobacion else None,
        "debe_cambiar_contrasena": bool(usuario.debe_cambiar_contrasena),
    }


def _permisos(usuario):
    # Import local: catalogo_modelos importa todos los repositorios.
    from catalogo_modelos import obtener_tipos
    from Modulos.Permisos import permisos_de
    return permisos_de(usuario, obtener_tipos())


# ------------------------- entrar, salir, registro -------------------------

@router.post("/registro")
@limiter.limit("5/minute;30/hour")
def registro(request: Request, datos: RegistroRequest):
    # Queda con estado_aprobacion=PENDIENTE: no puede iniciar sesion hasta que
    # un administrador lo apruebe (ver UsuariosRepositorio.obtener_pendientes).
    # Si el correo ya tiene cuenta se responde lo mismo: decirlo permitiria
    # averiguar quien usa el sistema.
    password_hash = hash_contrasena(datos.contrasena)
    if UsuariosRepositorio.obtener_por_email(datos.email):
        logger.warning("Registro repetido para %s", datos.email.lower())
        return {"success": True, "message": MENSAJE_REGISTRO}
    try:
        UsuariosRepositorio.agregar(
            nombre_usuario=datos.email,
            email=datos.email,
            rol=datos.rol,
            estado="Activo",
            password_hash=password_hash,
            estado_aprobacion=EstadoAprobacion.PENDIENTE,
        )
    except IntegrityError:
        logger.warning("Registro simultaneo para %s", datos.email.lower())
    return {"success": True, "message": MENSAJE_REGISTRO}


@router.post("/login")
@limiter.limit("10/minute")
def login(request: Request, datos: LoginRequest, response: Response):
    email, ip = datos.email.strip().lower(), get_remote_address(request)
    minutos = bloqueo_acceso.minutos_bloqueado(email, ip)
    if minutos:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiados intentos fallidos para este correo. Intenta de nuevo en {minutos} minuto(s).",
        )

    usuario = UsuariosRepositorio.obtener_por_email(email)
    if not verificar_contrasena(datos.contrasena, usuario):
        logger.warning("Intento de login fallido para %s desde %s", email, ip)
        bloqueo_acceso.registrar_fallo(email, ip)
        raise HTTPException(status_code=401, detail="Credenciales inválidas")

    if usuario.estado_aprobacion == EstadoAprobacion.RECHAZADO:
        raise HTTPException(status_code=403, detail="Tu registro fue rechazado. Contacta a un administrador.")
    if usuario.estado_aprobacion != EstadoAprobacion.APROBADO:
        raise HTTPException(status_code=403, detail="Tu registro aún está pendiente de aprobación.")
    if not usuario.activo:
        raise HTTPException(status_code=403, detail="Tu cuenta está desactivada. Contacta a un administrador.")

    bloqueo_acceso.limpiar(email, ip)
    logger.info("Sesion iniciada por %s desde %s", email, ip)
    _poner_cookie(request, response, usuario)
    return {
        "success": True, "message": "Sesión iniciada", "email": usuario.email, "rol": usuario.rol.value,
        "debe_cambiar_contrasena": bool(usuario.debe_cambiar_contrasena), "permisos": _permisos(usuario),
    }


@router.get("/me")
async def obtener_sesion(usuario=Depends(get_sesion_basica)):
    # Paso 22: "permisos" le dice al frontend que mostrar; el backend los vuelve a exigir.
    return {"success": True, "usuario": _serializar_usuario(usuario), "permisos": _permisos(usuario)}


@router.post("/logout")
async def logout(request: Request, response: Response):
    """Cierra la sesion en todos los dispositivos del usuario: borrar solo la
    cookie dejaria valida cualquier copia de ella."""
    try:
        UsuariosRepositorio.cerrar_sesiones(_usuario_de_sesion(request).id)
    except HTTPException:
        pass  # la sesion ya no servia: solo se borra la cookie
    response.delete_cookie(key=NOMBRE_COOKIE_SESION, samesite="lax", httponly=True,
                           secure=PRODUCCION or request.url.scheme == "https")
    return {"success": True, "message": "Sesion cerrada"}


@router.post("/contrasena")
@limiter.limit("5/minute")
def cambiar_contrasena(
    request: Request, datos: CambiarContrasenaRequest, response: Response, usuario=Depends(get_sesion_basica)
):
    """Cambia la propia contraseña y cierra las demas sesiones abiertas."""
    if not verificar_contrasena(datos.actual, usuario):
        raise HTTPException(status_code=400, detail="La contraseña actual no es correcta")
    if datos.nueva == datos.actual:
        raise HTTPException(status_code=400, detail="La contraseña nueva debe ser distinta de la actual")
    actualizado = UsuariosRepositorio.actualizar(
        usuario.id, password_hash=hash_contrasena(datos.nueva), debe_cambiar_contrasena=False,
        version_sesion=usuario.version_sesion + 1,
    )
    _auditar(usuario.id, usuario.id, "cambiar_contrasena")
    _poner_cookie(request, response, actualizado)
    return {"success": True, "message": "Contraseña actualizada"}


# ---------------------- administracion de cuentas ----------------------

def _auditar(usuario_id, autor_id, accion, campo=None, anterior=None, nuevo=None):
    HistorialRepositorio.registrar("usuarios", usuario_id, accion, autor_id, campo=campo,
                                   valor_anterior=anterior, valor_nuevo=nuevo)


def _buscar_cuenta(usuario_id):
    usuario = UsuariosRepositorio.obtener_por_id(usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return usuario


@router.get("/usuarios")
async def listar_cuentas(admin=Depends(requerir_administrador)):
    usuarios = sorted(UsuariosRepositorio.obtener_todos(), key=lambda u: u.email or "")
    return {"success": True, "usuarios": [_serializar_usuario(u) for u in usuarios]}


@router.get("/pendientes")
async def obtener_pendientes(admin=Depends(requerir_administrador)):
    pendientes = UsuariosRepositorio.obtener_pendientes()
    return {"success": True, "usuarios": [_serializar_usuario(u) for u in pendientes]}


@router.post("/{usuario_id}/aprobar")
async def aprobar_usuario(usuario_id: int, datos: AprobarRequest, admin=Depends(requerir_administrador)):
    # El admin decide el rol final al aprobar (puede diferir del que el
    # usuario pidio en el registro). Tambien sirve para cambiar el rol despues.
    anterior = _buscar_cuenta(usuario_id)
    usuario = UsuariosRepositorio.actualizar(
        usuario_id, rol=datos.rol, estado_aprobacion=EstadoAprobacion.APROBADO
    )
    _auditar(usuario_id, admin.id, "aprobar", "rol", anterior.rol.value if anterior.rol else None, datos.rol.value)
    return {"success": True, "message": "Usuario aprobado", "usuario": _serializar_usuario(usuario)}


@router.post("/{usuario_id}/rechazar")
async def rechazar_usuario(usuario_id: int, admin=Depends(requerir_administrador)):
    _buscar_cuenta(usuario_id)
    usuario = UsuariosRepositorio.actualizar(usuario_id, estado_aprobacion=EstadoAprobacion.RECHAZADO)
    _auditar(usuario_id, admin.id, "rechazar")
    return {"success": True, "message": "Usuario rechazado", "usuario": _serializar_usuario(usuario)}


@router.post("/{usuario_id}/estado")
async def cambiar_estado_cuenta(usuario_id: int, datos: EstadoCuentaRequest, admin=Depends(requerir_administrador)):
    """Activa o desactiva una cuenta. Desactivar corta su sesion de inmediato."""
    anterior = _buscar_cuenta(usuario_id)
    nuevo = "Activo" if datos.activo else "Inactivo"
    usuario = UsuariosRepositorio.actualizar(usuario_id, estado=nuevo)
    _auditar(usuario_id, admin.id, "actualizar", "estado", anterior.estado, nuevo)
    return {"success": True, "message": f"Cuenta {'activada' if datos.activo else 'desactivada'}",
            "usuario": _serializar_usuario(usuario)}


@router.post("/{usuario_id}/restablecer")
@limiter.limit("10/minute")
def restablecer_contrasena(request: Request, usuario_id: int, admin=Depends(requerir_administrador)):
    """Da una clave temporal (se muestra una sola vez) que el usuario debe
    cambiar al entrar, y cierra sus sesiones."""
    anterior = _buscar_cuenta(usuario_id)
    if usuario_id == admin.id:
        raise HTTPException(status_code=400, detail="Para tu propia cuenta usa 'Cambiar contraseña'")
    temporal = contrasena_temporal()
    UsuariosRepositorio.actualizar(
        usuario_id, password_hash=hash_contrasena(temporal), debe_cambiar_contrasena=True,
        version_sesion=anterior.version_sesion + 1,
    )
    _auditar(usuario_id, admin.id, "restablecer_contrasena")
    return {"success": True, "message": "Contraseña temporal creada", "contrasena_temporal": temporal}
