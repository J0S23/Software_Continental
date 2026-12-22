from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class EquipoRespaldo(Base):
    
    #Asignaciones temporales de equipos de respaldo

    __tablename__ = "equipos_respaldo"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True)
    equipo_principal_id = Column(Integer, ForeignKey("equipos.id"))
    equipo_respaldo_id = Column(Integer, ForeignKey("equipos.id"))
    motivo = Column(String)
    tecnico_responsable = Column(String)
    contador_inicial_respaldo = Column(Integer, nullable=True)
    contador_final_respaldo = Column(Integer, nullable=True)
    fecha_instalacion = Column(DateTime, default=datetime.utcnow)
    fecha_estimada_retiro = Column(DateTime, nullable=True)
    fecha_real_retiro = Column(DateTime, nullable=True)
    # Ciclo de vida de la asignacion, no del equipo fisico (ese usa
    # Equipos.estado_equipo, via EquiposRepositorio). Valores: "activo" | "devuelto"
    estado_asignacion = Column(String, default="activo")
    costo_asociado = Column(Dinero(), default=0)
    # Paso 20: True si costo_asociado lo calculo el sistema (depreciacion del
    # equipo de respaldo prorrateada por dias); se recalcula al editar o al
    # finalizar. False si lo digito alguien: no se toca.
    costo_estimado = Column(Boolean, nullable=True, default=False)
    # Seccion 14: como quedo cada equipo al cerrar la asignacion.
    estado_equipo_principal = Column(String, nullable=True)
    estado_respaldo_retiro = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)