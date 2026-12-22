# Reglas de usuarios compartidas por el registro (routers/auth.py) y por
# crear_admin_inicial.py, para que las dos vias exijan la misma contraseña.
import re
import secrets

from passlib.context import CryptContext

contexto_password = CryptContext(schemes=["bcrypt"], deprecated="auto")
# bcrypt solo mira los primeros 72 bytes: lo que pase de ahi se ignoraria en silencio.
MAX_BYTES_CONTRASENA = 72
# Para gastar el mismo tiempo cuando el correo no existe (ver verificar_contrasena).
_HASH_SENUELO = contexto_password.hash(secrets.token_urlsafe(16))


def errores_contrasena(valor):
    """Lista de lo que le falta a la contraseña; vacia si cumple."""
    reglas = (
        (len(valor) >= 8, "al menos 8 caracteres"),
        (len(valor.encode("utf-8", "replace")) <= MAX_BYTES_CONTRASENA, "maximo 72 caracteres"),
        (re.search(r"[A-Z]", valor), "al menos una mayuscula"),
        (re.search(r"[a-z]", valor), "al menos una minuscula"),
        (re.search(r"\d", valor), "al menos un numero"),
        (re.search(r"[^\w\s]", valor), "al menos un caracter especial (ej. ! @ # $ %)"),
        ("\x00" not in valor, "solo caracteres imprimibles"),
    )
    return [mensaje for cumple, mensaje in reglas if not cumple]


def hash_contrasena(valor):
    return contexto_password.hash(valor)


def verificar_contrasena(valor, usuario):
    """Compara la contraseña. Si el usuario no existe igual hace el calculo:
    si respondiera mas rapido, se sabria que correos tienen cuenta."""
    if "\x00" in valor or len(valor.encode("utf-8", "replace")) > MAX_BYTES_CONTRASENA:
        valor, usuario = "", None
    guardado = usuario.password_hash if usuario and usuario.password_hash else None
    correcta = contexto_password.verify(valor, guardado or _HASH_SENUELO)
    return bool(guardado) and correcta


def contrasena_temporal():
    """Clave al azar que cumple las reglas; el usuario la cambia al entrar."""
    return f"{secrets.token_urlsafe(9)}aA7!"
