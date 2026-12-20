from datetime import datetime

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Actas import Acta
from Servicio.actas_movimientos import registrar_movimiento
from Servicio.reglas_actas import siguiente_numero, validar_edicion, validar_nueva


class ActasRepositorio:
    """Actas de instalacion, cambio y retiro (seccion 7). agregar() valida,
    numera (si no se digita numero) y hace el movimiento del equipo en la
    misma transaccion. actualizar() solo deja cambiar datos descriptivos."""

    @staticmethod
    def agregar(sesion=None, **valores):
        valores = validar_nueva(dict(valores))
        db = sesion if sesion is not None else SessionLocal()
        try:
            if valores.get("numero_acta"):
                if db.query(Acta.id).filter(Acta.numero_acta == valores["numero_acta"]).first():
                    raise ErrorDeNegocio(f"Ya existe el acta {valores['numero_acta']}.")
            else:
                numeros = [n for (n,) in db.query(Acta.numero_acta).filter(Acta.tipo_acta == valores["tipo_acta"])]
                valores["numero_acta"] = siguiente_numero(valores["tipo_acta"], numeros)
            valores["fecha_acta"] = valores.get("fecha_acta") or datetime.utcnow()

            registrar_movimiento(db, valores)
            acta = Acta(**valores)
            db.add(acta)
            if sesion is None:
                db.commit()
                db.refresh(acta)
            else:
                db.flush()
            return acta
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
            return db.query(Acta).order_by(Acta.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(acta_id):
        db = SessionLocal()
        try:
            return db.query(Acta).filter(Acta.id == acta_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_equipo(equipo_id):
        """Actas donde el equipo se instalo, se cambio o se retiro."""
        db = SessionLocal()
        try:
            return (
                db.query(Acta)
                .filter((Acta.equipo_id == equipo_id) | (Acta.equipo_nuevo_id == equipo_id))
                .order_by(Acta.fecha_acta, Acta.id)
                .all()
            )
        finally:
            db.close()

    @staticmethod
    def actualizar(acta_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            acta = db.query(Acta).filter(Acta.id == acta_id).first()
            if not acta:
                return None
            for campo, valor in validar_edicion(acta, campos).items():
                setattr(acta, campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(acta)
            else:
                db.flush()
            return acta
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(acta_id, sesion=None):
        """Borra el registro del acta. No deshace el movimiento del equipo."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            acta = db.query(Acta).filter(Acta.id == acta_id).first()
            if acta:
                db.delete(acta)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()
