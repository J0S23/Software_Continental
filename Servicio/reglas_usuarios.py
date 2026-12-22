# Reglas de usuarios compartidas por el registro (routers/auth.py) y por
# crear_admin_inicial.py, para que las dos vias exijan la misma contraseña.
import re


def errores_contrasena(valor):
    """Lista de lo que le falta a la contraseña; vacia si cumple."""
    reglas = (
        (len(valor) >= 8, "al menos 8 caracteres"),
        (re.search(r"[A-Z]", valor), "al menos una mayuscula"),
        (re.search(r"[a-z]", valor), "al menos una minuscula"),
        (re.search(r"\d", valor), "al menos un numero"),
        (re.search(r"[^\w\s]", valor), "al menos un caracter especial (ej. ! @ # $ %)"),
    )
    return [mensaje for cumple, mensaje in reglas if not cumple]
