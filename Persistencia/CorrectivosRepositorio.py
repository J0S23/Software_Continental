from base_de_datos import SessionLocal
from Modulos.Correctivos import Correctivo
from Modulos.Equipos import Equipos
from Servicio.reglas_correctivos import validar_y_completar


class CorrectivosRepositorio:
    """CRUD de mantenimientos correctivos (seccion 13.2). Valida con
    Servicio/reglas_correctivos.py usando los valores FINALES (lo nuevo encima
    de lo guardado) y, si no se digita cliente o contrato, los toma del equipo."""

    @staticmethod
    def _completar_desde_equipo(valores, db):
        equipo_id = valores.get("equipo_id")
        if not equipo_id or (valores.get("cliente_id") and valores.get("contrato_id")):
            return
        equipo = db.query(Equipos).filter(Equipos.id == equipo_id).first()
        if equipo:
            if not valores.get("cliente_id"):
                valores["cliente_id"] = equipo.cliente_id
            if not valores.get("contrato_id"):
                valores["contrato_id"] = equipo.contrato_id

    @staticmethod
    def agregar(sesion=None, **valores):
        valores = validar_y_completar(dict(valores))
        valores.setdefault("estado_caso", None)
        valores["estado_caso"] = valores["estado_caso"] or "abierto"
        db = sesion if sesion is not None else SessionLocal()
        try:
            CorrectivosRepositorio._completar_desde_equipo(valores, db)
            nuevo = Correctivo(**valores)
            db.add(nuevo)
            if sesion is None:
                db.commit()
                db.refresh(nuevo)
            else:
                db.flush()
            return nuevo
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(Correctivo).order_by(Correctivo.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(correctivo_id):
        db = SessionLocal()
        try:
            return db.query(Correctivo).filter(Correctivo.id == correctivo_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_equipo(equipo_id):
        db = SessionLocal()
        try:
            return (
                db.query(Correctivo).filter(Correctivo.equipo_id == equipo_id)
                .order_by(Correctivo.fecha_solicitud, Correctivo.id).all()
            )
        finally:
            db.close()

    @staticmethod
    def actualizar(correctivo_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            caso = db.query(Correctivo).filter(Correctivo.id == correctivo_id).first()
            if not caso:
                return None
            actuales = {c.name: getattr(caso, c.name) for c in Correctivo.__table__.columns}
            finales = validar_y_completar({**actuales, **campos})
            for campo, valor in finales.items():
                if campo in campos or valor != actuales.get(campo):
                    setattr(caso, campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(caso)
            else:
                db.flush()
            return caso
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(correctivo_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            caso = db.query(Correctivo).filter(Correctivo.id == correctivo_id).first()
            if caso:
                db.delete(caso)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()
