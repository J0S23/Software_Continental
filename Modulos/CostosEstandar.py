from sqlalchemy import Column, DateTime, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class CostoEstandar(Base):
    """Costos estandar de referencia (seccion 11.3, paso 20): una fila por
    clave (visita tecnica, desplazamientos, depreciacion, costo por pagina).
    Los usa Servicio/costos_estandar.py para llenar los costos que no se
    digitan en correctivos y respaldos. La migracion f6d9e4a7b58c crea las
    filas en 0; Subgerencia financiera pone los valores reales."""

    __tablename__ = "costos_estandar"

    id = Column(Integer, primary_key=True, index=True)
    clave = Column(String, unique=True, index=True, nullable=False)
    descripcion = Column(String, nullable=True)
    valor = Column(Dinero(), nullable=False, default=0)
    unidad = Column(String, nullable=True)  # por visita, por mes, por pagina...
    observaciones = Column(String, nullable=True)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
