from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine
from Modulos.periodo import sincronizar_periodo_num


class MantenimientoPreventivo(Base):

    #Distinto de Contratos.mantenimiento (que solo indica si el CONTRATO incluye preventivo, un flag fijo, sin historial).
    #Esta tabla es el registro real de cada visita: uno por evento, no uno por contrato. Solo define columnas

    __tablename__ = "mantenimientos_preventivos"

    id = Column(Integer, primary_key=True, index=True)
    equipo_id = Column(Integer, ForeignKey("equipos.id"), nullable=False)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True)
    periodo = Column(String, nullable=True)  # "MM-YYYY", igual patron que EntregaToner
    # AAAAMM, lo llena Modulos/periodo.py al asignar periodo (paso 23).
    periodo_num = Column(Integer, nullable=True, index=True)
    fecha_programada = Column(DateTime, nullable=False)
    fecha_realizada = Column(DateTime, nullable=True)
    tecnico_asignado = Column(String, nullable=True)
    actividades_realizadas = Column(String, nullable=True)
    repuestos_utilizados = Column(String, nullable=True)
    contador_bn = Column(Integer, nullable=True)
    contador_color = Column(Integer, nullable=True)
    frecuencia_preventivo = Column(String, nullable=True)
    # programado | realizado | pendiente | reprogramado | cancelado
    estado = Column(String, default="programado")
    # Seccion 13.1: como quedo el equipo y quien recibio la visita.
    toner_revisado = Column(Boolean, nullable=True)
    estado_equipo_despues = Column(String, nullable=True)
    recomendaciones_tecnicas = Column(String, nullable=True)
    firma_cliente = Column(String, nullable=True)  # nombre de quien firma; la firma escaneada va en Adjuntos
    evidencia = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)


sincronizar_periodo_num(MantenimientoPreventivo)
