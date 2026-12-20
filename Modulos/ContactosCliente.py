from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine

# Tipos de contacto de la seccion 3.2. Se guarda como texto (no Enum de la
# base) para que agregar un tipo nuevo no exija un ALTER TYPE en Postgres.
TIPOS_CONTACTO = [
    "administrativo", "financiero", "tecnico", "usuario_final", "compras", "representante_legal",
]


class ContactoCliente(Base):
    """Contacto de un cliente (seccion 3.2: varios contactos por cliente, uno
    de ellos el principal). Solo define columnas; acceso a datos en
    Persistencia/ContactosClienteRepositorio.py."""

    __tablename__ = "contactos_cliente"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    nombre = Column(String, nullable=False)
    cargo = Column(String, nullable=True)
    area = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    celular = Column(String, nullable=True)
    correo = Column(String, nullable=True)
    tipo_contacto = Column(String, nullable=True)
    contacto_principal = Column(Boolean, default=False, nullable=False)
    observaciones = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
