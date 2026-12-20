from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class Equipos(Base):
    """Equipo fisico (impresora/multifuncional/etc). cliente_id/contrato_id son cache
    de la asignacion activa actual (ver Modulos/ContratoEquipo.py para el historial).
    Solo define columnas; acceso a datos en Persistencia/EquiposRepositorio.py."""

    __tablename__ = "equipos"

    id = Column(Integer, primary_key=True, index=True)
    numero_serie = Column(String)
    tipo_equipo = Column(String)
    tecnologia = Column(String)
    color = Column(String)
    estado_equipo = Column(String)
    estado_tecnico = Column(String)
    recomendacion_tecnica = Column(String, nullable=True)
    modelo = Column(String, nullable=True)
    toner = Column(String, nullable=True)
    rend_orig = Column(Float, nullable=True)
    rend_gen = Column(Float, nullable=True)
    contador_inicial_bn = Column(Integer, default=0)
    contador_inicial_color = Column(Integer, default=0)
    # Paso 16: NULL = el equipo no tiene contador de escaner.
    contador_inicial_escaner = Column(Integer, nullable=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    # --- Paso 15 (seccion 5 del documento). Todos opcionales: los equipos que
    # ya existen quedan con NULL. Las listas de opciones se guardan como texto.
    # 5.1 Informacion general
    codigo_interno = Column(String, nullable=True, index=True)
    marca = Column(String, nullable=True)
    funciones = Column(String, nullable=True)  # separadas por coma: impresion, copia, escaneo...
    velocidad_ppm = Column(Integer, nullable=True)
    tamano_papel = Column(String, nullable=True)
    capacidad_mensual = Column(Integer, nullable=True)  # paginas recomendadas al mes
    anio_fabricacion = Column(Integer, nullable=True)
    fecha_ingreso = Column(DateTime, nullable=True)  # compra o ingreso al inventario
    proveedor = Column(String, nullable=True)
    valor_adquisicion = Column(Dinero(), nullable=True)
    valor_estimado_actual = Column(Dinero(), nullable=True)
    vida_util_meses = Column(Integer, nullable=True)
    ubicacion_actual = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)
    # 5.2 Informacion tecnica (contador actual, ultima lectura, mantenimientos
    # y fallas NO se guardan: se calculan en Servicio/resumen_equipo.py)
    unidad_imagen = Column(String, nullable=True)
    observaciones_tecnicas = Column(String, nullable=True)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)