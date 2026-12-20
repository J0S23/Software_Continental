from Modulos.enums import TipoMantenimiento
from sqlalchemy import Column, DateTime, Enum as SQLEnum, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class Servicio(Base):

    #Servicios ofrecidos a un cliente/equipo (catalogo de prestaciones). Los
    #casos de mantenimiento correctivo viven en "correctivos" desde el paso 18;
    #sus columnas viejas de esta tabla se borraron en el paso 23.

    __tablename__ = "servicios"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    equipo_id = Column(Integer, ForeignKey("equipos.id"), nullable=True)
    nombre_servicio = Column(String)
    descripcion = Column(String, nullable=True)
    precio = Column(Dinero(), default=0)
    mantenimiento = Column(SQLEnum(TipoMantenimiento), default=TipoMantenimiento.CORRECTIVO, nullable=False)
    descripcion_mantenimiento = Column(String, nullable=True)
    repuestos_incluidos = Column(String, default="No")
    toner_incluido = Column(String, default="No")
    toner_respaldo_sitio = Column(String, default="No")
    equipo_respaldo_incluido = Column(String, default="No")
    estado = Column(String, default="Activo")
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)