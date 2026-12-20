from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero


class Pago(Base):
    """Pago (abono o pago total) recibido sobre una factura (seccion 10).
    cliente_id y contrato_id se copian de la factura al registrar el pago,
    para poder consultar por cliente o contrato sin cruzar tablas.
    Solo define columnas; acceso a datos en Persistencia/PagosRepositorio.py."""

    __tablename__ = "pagos"

    id = Column(Integer, primary_key=True, index=True)
    factura_id = Column(Integer, ForeignKey("facturacion.id"), nullable=False, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True, index=True)
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True)
    fecha_pago = Column(DateTime, nullable=False)
    valor = Column(Dinero(), nullable=False)
    medio_pago = Column(String, nullable=True)   # transferencia, consignacion, cheque, efectivo...
    referencia = Column(String, nullable=True)   # numero de comprobante o transaccion
    observaciones = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)
