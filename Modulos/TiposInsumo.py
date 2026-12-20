from sqlalchemy import Column, Integer, String, Float, DateTime
from datetime import datetime
from base_de_datos import Base, engine


class TipoInsumo(Base):
    """Catalogo de consumibles (seccion 12.1, paso 20). La tabla conserva su
    nombre ("tipos_insumo") para no romper EntregaToner.tipo_insumo_id; en
    pantalla se llama "Consumibles". Solo define columnas: acceso a datos en
    Persistencia/TiposInsumoRepositorio.py y reglas en Servicio/reglas_consumibles.py.

    El stock vive aqui (stock_disponible): cada entrega de toner lo descuenta
    y borrar la entrega lo devuelve. La tabla "insumos" (una fila por unidad)
    sale del menu en este paso y se borra en el paso 23.
    """

    __tablename__ = "tipos_insumo"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True, index=True)  # descripcion corta
    codigo = Column(String, nullable=True, index=True)
    referencia = Column(String, nullable=True, index=True)
    marca = Column(String, nullable=True)
    # Modelos de equipo separados por coma; vacio = no se valida compatibilidad.
    modelos_compatibles = Column(String, nullable=True)
    # toner | unidad_imagen | tambor | fusor | rodillo | otro
    tipo_consumible = Column(String, nullable=True)
    # negro | cyan | magenta | yellow | otro
    color = Column(String, nullable=True)
    # Costo unitario (la columna se sigue llamando "precio"; se renombra en el paso 23).
    precio = Column(Float, default=0)
    stock_disponible = Column(Float, nullable=True, default=0)
    # Por debajo de este valor sale la alerta "stock_bajo" (0 o vacio = sin alerta).
    stock_minimo = Column(Float, nullable=True, default=0)
    proveedor = Column(String, nullable=True)
    # activo | agotado | descontinuado
    estado = Column(String, nullable=True, default="activo")
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
