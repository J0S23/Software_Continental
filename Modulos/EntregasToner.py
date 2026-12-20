from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero
from Modulos.periodo import sincronizar_periodo_num


class EntregaToner(Base):
    """Entrega de toner o consumible (seccion 12.2). Al guardarla
    (Persistencia/EntregasTonerRepositorio.py) se descuenta el stock del
    catalogo y se genera su costo en Costos (Servicio/costos_automaticos.py).
    serial, referencia y fecha_entrega_anterior se llenan solos (paso 20) y
    quedan como foto del momento de la entrega."""

    __tablename__ = "entregas_toner"

    id = Column(Integer, primary_key=True, index=True)
    fecha_entrega = Column(DateTime, default=datetime.utcnow)
    periodo = Column(String)
    # AAAAMM, lo llena Modulos/periodo.py al asignar periodo (paso 23).
    periodo_num = Column(Integer, nullable=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True)
    equipo_id = Column(Integer, ForeignKey("equipos.id"))
    tipo_insumo_id = Column(Integer, ForeignKey("tipos_insumo.id"))
    serial = Column(String, nullable=True)
    referencia = Column(String, nullable=True)
    fecha_entrega_anterior = Column(DateTime, nullable=True)
    cantidad = Column(Float, default=1)
    costo_unitario = Column(Dinero(), default=0)
    costo_total = Column(Dinero(), default=0)
    persona_entrega = Column(String)
    persona_recibe = Column(String, nullable=True)
    motivo = Column(String, nullable=True)
    contador_bn = Column(Integer, nullable=True)
    contador_color = Column(Integer, nullable=True)
    observaciones = Column(String, nullable=True)
    evidencia_recibido = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        # Se deja por consistencia con el resto de Modulos/*.py, aunque crear_tablas() en base_de_datos.py
        # ya crea todas las tablas registradas en Base.metadata (esta incluida por herencia).
        Base.metadata.create_all(bind=engine)


sincronizar_periodo_num(EntregaToner)
