# Script de linea de comandos (no se importa desde app.py) para crear el primer
# usuario Administrador general, ya aprobado, cuando la tabla de usuarios esta vacia
# de administradores. Se ejecuta manualmente: python crear_admin_inicial.py
#
# Si el administrador olvido su clave y no hay otro que se la restablezca:
#   python crear_admin_inicial.py --restablecer
import getpass
import sys

from Modulos.enums import RolUsuario, EstadoAprobacion
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.reglas_usuarios import errores_contrasena, hash_contrasena


def pedir_contrasena():
    """Pide la contraseña dos veces y repite hasta que cumpla las reglas y coincidan."""
    print("Al escribir la contraseña no se ve nada en pantalla: es normal.")
    while True:
        password = getpass.getpass("Contraseña del administrador: ")
        errores = errores_contrasena(password)
        if errores:
            print(f"No sirve. Debe tener {', '.join(errores)}.")
            continue
        if getpass.getpass("Repite la contraseña: ") != password:
            print("Las contraseñas no coinciden. Intenta de nuevo.")
            continue
        return password


def restablecer():
    usuario = UsuariosRepositorio.obtener_por_email(input("Correo del administrador: "))
    if usuario is None or usuario.rol != RolUsuario.ADMINISTRADOR_GENERAL:
        print("No hay un Administrador general con ese correo.")
        return
    UsuariosRepositorio.actualizar(
        usuario.id, password_hash=hash_contrasena(pedir_contrasena()), debe_cambiar_contrasena=False,
        estado="Activo", estado_aprobacion=EstadoAprobacion.APROBADO, version_sesion=usuario.version_sesion + 1,
    )
    print(f"Contraseña cambiada: {usuario.email}. Sus sesiones abiertas se cerraron.")


def main():
    # Evita crear un segundo administrador general por accidente.
    usuarios = UsuariosRepositorio.obtener_todos()
    if any(u.rol == RolUsuario.ADMINISTRADOR_GENERAL for u in usuarios):
        print("Ya existe un usuario con rol Administrador general. No se crea ninguno.")
        return

    email = input("Correo del administrador: ").strip()
    if not email:
        print("El correo no puede quedar vacio. No se crea ninguno.")
        return
    password = pedir_contrasena()

    password_hash = hash_contrasena(password)

    # Se crea con estado_aprobacion=APROBADO para que pueda iniciar sesion de inmediato,
    # sin pasar por el flujo normal de aprobacion de registros.
    UsuariosRepositorio.agregar(
        nombre_usuario=email,
        email=email,
        rol=RolUsuario.ADMINISTRADOR_GENERAL,
        estado="Activo",
        password_hash=password_hash,
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    print(f"Administrador general creado: {email}")


if __name__ == "__main__":
    restablecer() if "--restablecer" in sys.argv[1:] else main()
