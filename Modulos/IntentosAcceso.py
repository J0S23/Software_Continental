from sqlalchemy import Column, DateTime, Integer, String

from base_de_datos import Base


class IntentoAcceso(Base):
    """Intentos fallidos de inicio de sesion (ver Servicio/bloqueo_acceso.py).
    En la base y no en memoria: sobrevive a un reinicio y lo comparten todos
    los procesos del servidor."""

    __tablename__ = "intentos_acceso"

    clave = Column(String, primary_key=True)  # "correo" o "correo|ip"
    conteo = Column(Integer, nullable=False, default=0)
    bloqueado_hasta = Column(DateTime, nullable=True)
    ultimo = Column(DateTime, nullable=False)
