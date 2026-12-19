from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime
from base_de_datos import Base, engine


class Lecturas(Base):
    """Lectura de contadores (blanco/negro, color y escaner) de un equipo en un
    periodo, base para calcular paginas y escaneos adicionales a facturar.
    Solo define columnas; acceso a datos en Persistencia/LecturasRepositorio.py
    y reglas del flujo en Servicio/reglas_lecturas.py."""

    __tablename__ = "lecturas"

    id = Column(Integer, primary_key=True, index=True)
    equipo_id = Column(Integer)
    contrato_id = Column(Integer, nullable=True)
    cliente_id = Column(Integer, nullable=True)
    periodo = Column(String, nullable=True)
    medio_lectura = Column(String)
    # Flujo (seccion 8.1): pendiente -> registrada -> validada -> facturada,
    # con "observada" cuando quien valida encuentra un problema.
    estado_lectura = Column(String, index=True)
    contador_bn = Column(Integer, default=0)
    contador_color = Column(Integer, default=0)
    fecha_lectura = Column(DateTime, default=datetime.utcnow)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    # --- Paso 16 (seccion 8.1). Todos opcionales: las lecturas que ya existen
    # quedan con NULL. NULL en contador_escaner = el equipo no tiene escaner
    # (o no se lee), no se cobra escaneo.
    contador_escaner = Column(Integer, nullable=True)
    responsable_lectura = Column(String, nullable=True)
    evidencia_lectura = Column(String, nullable=True)  # enlace o descripcion; la foto va en Adjuntos
    observaciones = Column(String, nullable=True)
    # Lo llena el flujo de validacion (Servicio/flujo_lecturas.py), no el formulario.
    validada_por_id = Column(Integer, nullable=True)
    fecha_validacion = Column(DateTime, nullable=True)
    motivo_observacion = Column(String, nullable=True)
    factura_id = Column(Integer, nullable=True)  # factura que la cobro (estado facturada)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
