from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine


class Acta(Base):
    """Acta de instalacion, cambio o retiro de un equipo (seccion 7). Una sola
    tabla para los tres tipos (tipo_acta); los campos que no aplican quedan
    NULL. Crear un acta hace el movimiento (Servicio/actas_movimientos.py):
    asigna o retira el equipo del contrato y registra la lectura final.
    Solo define columnas; acceso a datos en Persistencia/ActasRepositorio.py."""

    __tablename__ = "actas"

    id = Column(Integer, primary_key=True, index=True)
    numero_acta = Column(String, nullable=False, unique=True, index=True)  # INS-000001, CAM-..., RET-...
    tipo_acta = Column(String, nullable=False, index=True)  # instalacion | cambio | retiro
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True, index=True)
    # Instalacion: el equipo instalado. Cambio y retiro: el equipo que se retira.
    equipo_id = Column(Integer, ForeignKey("equipos.id"), nullable=False, index=True)
    equipo_nuevo_id = Column(Integer, ForeignKey("equipos.id"), nullable=True)  # solo cambio: el que se instala
    sede = Column(String, nullable=True)
    direccion = Column(String, nullable=True)
    fecha_acta = Column(DateTime, nullable=False)  # fecha y hora del movimiento
    tecnico_responsable = Column(String, nullable=True)
    persona_cliente = Column(String, nullable=True)  # quien recibe (instalacion/cambio) o entrega (retiro)
    cargo_persona_cliente = Column(String, nullable=True)
    # Instalacion: contadores iniciales. Cambio y retiro: contadores finales del equipo retirado.
    contador_bn = Column(Integer, nullable=True)
    contador_color = Column(Integer, nullable=True)
    contador_escaner = Column(Integer, nullable=True)
    # Solo cambio: contadores iniciales del equipo nuevo.
    contador_nuevo_bn = Column(Integer, nullable=True)
    contador_nuevo_color = Column(Integer, nullable=True)
    contador_nuevo_escaner = Column(Integer, nullable=True)
    accesorios = Column(String, nullable=True)  # entregados (instalacion) o recibidos (retiro)
    toner_consumibles = Column(String, nullable=True)  # entregado (instalacion) o recibido (retiro)
    estado_fisico = Column(String, nullable=True)
    pruebas_realizadas = Column(String, nullable=True)
    capacitacion_realizada = Column(Boolean, nullable=True)
    motivo = Column(String, nullable=True)
    recomendacion_tecnica = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)
    firma_cliente = Column(String, nullable=True)  # nombre de quien firma; el acta firmada va en Adjuntos
    firma_tecnico = Column(String, nullable=True)
    evidencia = Column(String, nullable=True)
    # Lo llena el movimiento, no el formulario.
    asignacion_id = Column(Integer, ForeignKey("contrato_equipos.id", ondelete="SET NULL"), nullable=True)  # asignacion creada (instalacion/cambio) o cerrada (retiro)
    lectura_final_id = Column(Integer, ForeignKey("lecturas.id", ondelete="SET NULL"), nullable=True)  # lectura que se registro con el contador final
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
