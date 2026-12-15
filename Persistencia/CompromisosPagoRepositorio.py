from datetime import datetime

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.CompromisosPago import CompromisoPago
from Modulos.Facturacion import Facturacion


def _validar(db, cliente_id, factura_id, valor_comprometido, fecha_acuerdo, fecha_compromiso):
    if valor_comprometido is None or valor_comprometido <= 0:
        raise ErrorDeNegocio("El valor comprometido debe ser mayor que cero.")
    if fecha_compromiso and fecha_acuerdo and fecha_compromiso < fecha_acuerdo:
        raise ErrorDeNegocio("La fecha de compromiso no puede ser anterior a la fecha del acuerdo.")
    if factura_id is not None:
        factura = db.query(Facturacion).filter(Facturacion.id == int(factura_id)).first()
        if not factura:
            raise ErrorDeNegocio(f"La factura {int(factura_id)} no existe.")
        if cliente_id is not None and factura.cliente_id != int(cliente_id):
            raise ErrorDeNegocio(
                f"La factura {factura.numero_factura} no pertenece al cliente {int(cliente_id)}."
            )
        return factura.cliente_id
    if cliente_id is None:
        raise ErrorDeNegocio("Indica el cliente o la factura del compromiso.")
    return int(cliente_id)


class CompromisosPagoRepositorio:
    """CRUD de compromisos de pago."""

    @staticmethod
    def agregar(valor_comprometido, fecha_compromiso, cliente_id=None, factura_id=None,
                fecha_acuerdo=None, responsable_seguimiento=None, cancelado="No",
                observaciones=None, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            fecha_acuerdo = fecha_acuerdo or datetime.utcnow()
            cliente_id = _validar(db, cliente_id, factura_id, valor_comprometido, fecha_acuerdo, fecha_compromiso)
            compromiso = CompromisoPago(
                cliente_id=cliente_id,
                factura_id=int(factura_id) if factura_id is not None else None,
                valor_comprometido=valor_comprometido,
                fecha_acuerdo=fecha_acuerdo,
                fecha_compromiso=fecha_compromiso,
                responsable_seguimiento=responsable_seguimiento,
                cancelado=cancelado,
                observaciones=observaciones,
            )
            db.add(compromiso)
            if sesion is None:
                db.commit()
                db.refresh(compromiso)
            else:
                db.flush()
            return compromiso
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(CompromisoPago).order_by(CompromisoPago.fecha_compromiso).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(compromiso_id):
        db = SessionLocal()
        try:
            return db.query(CompromisoPago).filter(CompromisoPago.id == compromiso_id).first()
        finally:
            db.close()

    @staticmethod
    def actualizar(compromiso_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            compromiso = db.query(CompromisoPago).filter(CompromisoPago.id == compromiso_id).first()
            if not compromiso:
                return None
            cliente_id = _validar(
                db,
                campos.get("cliente_id", compromiso.cliente_id),
                campos.get("factura_id", compromiso.factura_id),
                campos.get("valor_comprometido", compromiso.valor_comprometido),
                campos.get("fecha_acuerdo", compromiso.fecha_acuerdo),
                campos.get("fecha_compromiso", compromiso.fecha_compromiso),
            )
            for nombre_campo, valor in campos.items():
                setattr(compromiso, nombre_campo, valor)
            compromiso.cliente_id = cliente_id
            if compromiso.factura_id is not None:
                compromiso.factura_id = int(compromiso.factura_id)
            if sesion is None:
                db.commit()
                db.refresh(compromiso)
            else:
                db.flush()
            return compromiso
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(compromiso_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            compromiso = db.query(CompromisoPago).filter(CompromisoPago.id == compromiso_id).first()
            if not compromiso:
                return False
            db.delete(compromiso)
            if sesion is None:
                db.commit()
            else:
                db.flush()
            return True
        finally:
            if sesion is None:
                db.close()
