from sqlalchemy import Boolean, Column, DateTime, Enum as SQLEnum, Integer, String, false
from sqlalchemy.orm import validates
from datetime import datetime
from base_de_datos import Base, engine
from Modulos.enums import RolUsuario, EstadoAprobacion


class Usuarios(Base):
    """Solo define columnas. Acceso a datos en Persistencia/UsuariosRepositorio.py."""

    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    nombre_usuario = Column(String)
    # Siempre en minusculas (ver _normalizar_email) y unico: "Ana@x.com" y
    # "ana@x.com" son la misma cuenta.
    email = Column(String, unique=True, index=True)
    password_hash = Column(String)
    rol = Column(SQLEnum(RolUsuario))
    estado = Column(String)  # Activo | Inactivo
    # Cada cookie lleva este numero: al subirlo (cerrar sesion, cambiar la clave)
    # todas las sesiones abiertas de ese usuario dejan de servir.
    version_sesion = Column(Integer, nullable=False, default=0, server_default="0")
    # True despues de que un administrador le da una clave temporal.
    debe_cambiar_contrasena = Column(Boolean, nullable=False, default=False, server_default=false())
    estado_aprobacion = Column(SQLEnum(EstadoAprobacion), default=EstadoAprobacion.PENDIENTE)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    fecha_registro = Column(DateTime, default=datetime.utcnow)

    @validates("email")
    def _normalizar_email(self, _campo, valor):
        return valor.strip().lower() if isinstance(valor, str) else valor

    @property
    def activo(self):
        return (self.estado or "").strip().lower() == "activo"

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)