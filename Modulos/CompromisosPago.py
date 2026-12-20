from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class CompromisoPago(Base):
    """Acuerdo con un cliente para pagar un valor antes de una fecha (seccion 10.1:
    compromiso de pago, fecha de compromiso, estado del compromiso y responsable
    de seguimiento). Puede ir atado a una factura o al saldo general del cliente.

    El estado 'cumplido' / 'incumplido' NO se escribe a mano: lo calcula
    Servicio/compromisos_pago.py con los pagos registrados. A mano solo se marca
    'cancelado' (cuando el acuerdo se deja sin efecto).
    Solo define columnas; acceso a datos en Persistencia/CompromisosPagoRepositorio.py."""

    __tablename__ = "compromisos_pago"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    factura_id = Column(Integer, ForeignKey("facturacion.id"), nullable=True, index=True)
    valor_comprometido = Column(Dinero(), nullable=False)
    fecha_acuerdo = Column(DateTime, default=datetime.utcnow)  # cuando se hizo el acuerdo
    fecha_compromiso = Column(DateTime, nullable=False)        # fecha limite para pagar
    responsable_seguimiento = Column(String, nullable=True)
    cancelado = Column(String, default="No")                   # "Si" | "No"
    observaciones = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
