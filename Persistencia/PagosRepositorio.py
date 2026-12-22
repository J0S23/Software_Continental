import math
from datetime import datetime

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.enums import EstadoFactura
from Modulos.Facturacion import Facturacion
from Modulos.Pagos import Pago

# Tolerancia para comparar pesos guardados como Float (evita que un saldo de
# 0.0000001 por redondeo deje una factura como "no pagada").
TOLERANCIA_PESOS = 0.01


def _total_pagado(db, factura_id, excluir_pago_id=None):
    query = db.query(Pago).filter(Pago.factura_id == factura_id)
    if excluir_pago_id is not None:
        query = query.filter(Pago.id != excluir_pago_id)
    return sum(p.valor or 0 for p in query.all())


def _validar_pago(db, factura_id, valor, excluir_pago_id=None):
    """Revisa que la factura exista y no este anulada, y que el valor sea
    positivo y no supere el saldo. Devuelve la factura.

    La factura queda bloqueada hasta guardar: sin eso, dos pagos a la vez veian
    el mismo saldo y se cobraba dos veces."""
    factura = db.query(Facturacion).filter(Facturacion.id == factura_id).with_for_update().first()
    if not factura:
        raise ErrorDeNegocio(f"La factura {factura_id} no existe.")
    if factura.estado_factura == EstadoFactura.ANULADA:
        raise ErrorDeNegocio(f"La factura {factura.numero_factura} esta anulada y no recibe pagos.")
    if valor is None or not math.isfinite(valor) or valor <= 0:
        raise ErrorDeNegocio("El valor del pago debe ser mayor que cero.")

    saldo = (factura.total_facturado or 0) - _total_pagado(db, factura_id, excluir_pago_id)
    if valor > saldo + TOLERANCIA_PESOS:
        raise ErrorDeNegocio(
            f"El pago ({valor:,.0f}) supera el saldo pendiente de la factura "
            f"{factura.numero_factura} ({saldo:,.0f})."
        )
    return factura


def _sincronizar_estado_factura(db, factura_id):
    """Marca la factura como PAGADA cuando el saldo llega a cero, y la regresa
    a PENDIENTE si se borra o reduce un pago y vuelve a quedar saldo.
    No toca facturas anuladas ni en reclamacion (esos estados los decide una persona)."""
    factura = db.query(Facturacion).filter(Facturacion.id == factura_id).first()
    if not factura or factura.estado_factura in (EstadoFactura.ANULADA, EstadoFactura.EN_RECLAMACION):
        return

    saldo = (factura.total_facturado or 0) - _total_pagado(db, factura_id)
    if saldo <= TOLERANCIA_PESOS:
        factura.estado_factura = EstadoFactura.PAGADA
    elif factura.estado_factura == EstadoFactura.PAGADA:
        factura.estado_factura = EstadoFactura.PENDIENTE


class PagosRepositorio:
    """CRUD de pagos sobre facturas. Cada operacion deja la factura en el
    estado correcto (pagada / pendiente) dentro de la misma transaccion."""

    @staticmethod
    def agregar(factura_id, valor, fecha_pago=None, medio_pago=None,
                referencia=None, observaciones=None, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            factura = _validar_pago(db, int(factura_id), valor)
            nuevo_pago = Pago(
                factura_id=factura.id,
                cliente_id=factura.cliente_id,
                contrato_id=factura.contrato_id,
                fecha_pago=fecha_pago or datetime.utcnow(),
                valor=valor,
                medio_pago=medio_pago,
                referencia=referencia,
                observaciones=observaciones,
            )
            db.add(nuevo_pago)
            db.flush()
            _sincronizar_estado_factura(db, factura.id)
            if sesion is None:
                db.commit()
                db.refresh(nuevo_pago)
            return nuevo_pago
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(Pago).order_by(Pago.fecha_pago).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(pago_id):
        db = SessionLocal()
        try:
            return db.query(Pago).filter(Pago.id == pago_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_factura(factura_id):
        db = SessionLocal()
        try:
            return db.query(Pago).filter(Pago.factura_id == factura_id).order_by(Pago.fecha_pago).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_mes(mes, anio):
        """Pagos RECIBIDOS en un mes (por fecha de pago): es el recaudo del mes,
        sin importar de que periodo sea la factura que se pago."""
        db = SessionLocal()
        try:
            inicio = datetime(anio, mes, 1)
            fin = datetime(anio + 1, 1, 1) if mes == 12 else datetime(anio, mes + 1, 1)
            return (
                db.query(Pago)
                .filter(Pago.fecha_pago >= inicio, Pago.fecha_pago < fin)
                .all()
            )
        finally:
            db.close()

    @staticmethod
    def actualizar(pago_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            pago = db.query(Pago).filter(Pago.id == pago_id).first()
            if not pago:
                return None

            factura_anterior = pago.factura_id
            factura_nueva = int(campos.get("factura_id", pago.factura_id))
            valor_nuevo = campos.get("valor", pago.valor)
            factura = _validar_pago(db, factura_nueva, valor_nuevo, excluir_pago_id=pago.id)

            for nombre_campo, valor in campos.items():
                setattr(pago, nombre_campo, valor)
            pago.factura_id = factura.id
            pago.cliente_id = factura.cliente_id
            pago.contrato_id = factura.contrato_id
            db.flush()

            _sincronizar_estado_factura(db, factura.id)
            if factura_anterior != factura.id:
                _sincronizar_estado_factura(db, factura_anterior)

            if sesion is None:
                db.commit()
                db.refresh(pago)
            return pago
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(pago_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            pago = db.query(Pago).filter(Pago.id == pago_id).first()
            if not pago:
                return False
            factura_id = pago.factura_id
            db.delete(pago)
            db.flush()
            _sincronizar_estado_factura(db, factura_id)
            if sesion is None:
                db.commit()
            return True
        finally:
            if sesion is None:
                db.close()
