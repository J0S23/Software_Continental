# Bloqueo tras varios intentos fallidos de inicio de sesion.
#
# Dos contadores: por correo+IP (5 fallos) y por correo (20 fallos desde donde
# sea). Con solo el del correo, cualquiera podia dejar por fuera a un companero
# fallando 5 veces a proposito; con solo el de correo+IP, bastaba cambiar de IP.
from datetime import datetime, timedelta

from base_de_datos import SessionLocal, logger
from Modulos.IntentosAcceso import IntentoAcceso

MAX_FALLOS_CORREO_IP = 5
MAX_FALLOS_CORREO = 20
VENTANA = timedelta(minutes=15)


def _claves(email, ip):
    return {f"{email}|{ip}": MAX_FALLOS_CORREO_IP, email: MAX_FALLOS_CORREO}


def minutos_bloqueado(email, ip):
    """Minutos que faltan para poder intentar de nuevo; 0 si no esta bloqueado."""
    ahora = datetime.utcnow()
    with SessionLocal() as db:
        fechas = [
            fecha for (fecha,) in
            db.query(IntentoAcceso.bloqueado_hasta).filter(IntentoAcceso.clave.in_(_claves(email, ip)))
            if fecha and fecha > ahora
        ]
    return int((max(fechas) - ahora).total_seconds() // 60) + 1 if fechas else 0


def registrar_fallo(email, ip):
    ahora = datetime.utcnow()
    with SessionLocal() as db:
        # De paso se limpia lo viejo, para que la tabla no crezca sin fin.
        db.query(IntentoAcceso).filter(IntentoAcceso.ultimo < ahora - timedelta(days=1)).delete()
        for clave, maximo in _claves(email, ip).items():
            intento = db.query(IntentoAcceso).filter(IntentoAcceso.clave == clave).with_for_update().first()
            if intento is None:
                intento = IntentoAcceso(clave=clave, conteo=0)
                db.add(intento)
            elif ahora - intento.ultimo > VENTANA:
                intento.conteo = 0
            intento.conteo += 1
            intento.ultimo = ahora
            if intento.conteo >= maximo:
                intento.bloqueado_hasta = ahora + VENTANA
                intento.conteo = 0
                logger.warning("Acceso bloqueado %s min para %s", VENTANA.seconds // 60, clave)
        db.commit()


def limpiar(email, ip):
    with SessionLocal() as db:
        db.query(IntentoAcceso).filter(IntentoAcceso.clave.in_(_claves(email, ip))).delete()
        db.commit()
