from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class Correctivo(Base):
    """Mantenimiento correctivo (seccion 13.2): un caso por falla atendida.
    Antes eran filas de "servicios" con mantenimiento=CORRECTIVO; la migracion
    d4a7b2c5e368 las paso aqui conservando el id. Solo define columnas; acceso
    a datos en Persistencia/CorrectivosRepositorio.py y reglas en
    Servicio/reglas_correctivos.py. El serial sale del equipo."""

    __tablename__ = "correctivos"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True, index=True)
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True, index=True)
    equipo_id = Column(Integer, ForeignKey("equipos.id"), nullable=True, index=True)
    # Fecha Y hora (paso 17): con ellas se miden los tiempos comprometidos.
    fecha_solicitud = Column(DateTime, nullable=True)
    medio_solicitud = Column(String, nullable=True)
    falla_reportada = Column(String, nullable=True)
    prioridad = Column(String, nullable=True)  # alta | media | baja
    tecnico_asignado = Column(String, nullable=True)
    fecha_atencion = Column(DateTime, nullable=True)
    fecha_solucion = Column(DateTime, nullable=True)
    diagnostico = Column(String, nullable=True)
    actividad_realizada = Column(String, nullable=True)
    repuestos_utilizados = Column(String, nullable=True)
    costo_repuestos = Column(Dinero(), nullable=True, default=0)
    costo_mano_obra = Column(Dinero(), nullable=True, default=0)
    costo_desplazamiento = Column(Dinero(), nullable=True, default=0)
    # Paso 20: ninguno | local | fuera_ciudad. Si no se digita el costo de
    # desplazamiento, se toma el estandar segun este tipo (seccion 11.3).
    tipo_desplazamiento = Column(String, nullable=True)
    requiere_respaldo = Column(Boolean, nullable=True)
    estado_final_equipo = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)
    firma_cliente = Column(String, nullable=True)  # nombre de quien firma; la firma escaneada va en Adjuntos
    evidencia = Column(String, nullable=True)
    # abierto | en_proceso | cerrado | pendiente_repuesto | pendiente_autorizacion
    estado_caso = Column(String, nullable=True, default="abierto")
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
