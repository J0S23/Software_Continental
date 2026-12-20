from sqlalchemy import Column, DateTime, Enum as SQLEnum, Float, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero
from Modulos.periodo import sincronizar_periodo_num
from Modulos.enums import TipoCosto
from Persistencia.RepuestosRepositorio import RepuestosRepositorio


class Costos(Base):
    
    __tablename__ = "costos"

    id = Column(Integer, primary_key=True, index=True)
    fecha_costo = Column(DateTime)
    periodo = Column(String)
    # AAAAMM, lo llena Modulos/periodo.py al asignar periodo (paso 23).
    periodo_num = Column(Integer, nullable=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    contrato_id = Column(Integer, ForeignKey("contratos.id"))
    equipo_id = Column(Integer, ForeignKey("equipos.id"))
    tipo_costo = Column(SQLEnum(TipoCosto))
    descripcion = Column(String)
    repuesto_id = Column(Integer, ForeignKey("repuestos.id"), nullable=True)
    cantidad = Column(Float, default=1)
    valor_unitario = Column(Dinero(), default=0)
    valor_total = Column(Dinero(), default=0)
    responsable = Column(String)
    soporte = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)
    # Paso 20: costos generados solos desde otro registro. origen vacio = costo
    # digitado a mano. Valores: entrega_toner | correctivo | equipo_respaldo.
    # Un correctivo genera hasta 3 filas (repuesto, mano de obra, desplazamiento):
    # se distinguen por tipo_costo. Ver Servicio/costos_automaticos.py.
    origen = Column(String, nullable=True, index=True)
    origen_id = Column(Integer, nullable=True, index=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @property
    def repuesto(self):
        """Repuesto relacionado (con su nombre y precio), si aplica."""
        if self.repuesto_id is None:
            return None
        return RepuestosRepositorio.obtener_por_id(self.repuesto_id)

    @property
    def generado_desde(self):
        """Texto para la tabla de Costos: de donde salio el costo automatico."""
        if not self.origen:
            return None
        nombres = {
            "entrega_toner": "Entrega de toner",
            "correctivo": "Correctivo",
            "equipo_respaldo": "Equipo de respaldo",
        }
        return f"{nombres.get(self.origen, self.origen)} {self.origen_id}"

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)


sincronizar_periodo_num(Costos)
