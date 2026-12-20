from base_de_datos import SessionLocal
from Modulos.Correctivos import Correctivo
from Modulos.Equipos import Equipos
from Servicio import costos_estandar
from Servicio.costos_automaticos import ORIGEN_CORRECTIVO, borrar, sincronizar_correctivo
from Servicio.reglas_correctivos import validar_y_completar


class CorrectivosRepositorio:
    """CRUD de mantenimientos correctivos (seccion 13.2). Valida con
    Servicio/reglas_correctivos.py usando los valores FINALES (lo nuevo encima
    de lo guardado) y, si no se digita cliente o contrato, los toma del equipo.

    Paso 20: si no se digita la mano de obra o el desplazamiento, se toma el
    costo estandar (visita tecnica; desplazamiento local o fuera de ciudad
    segun tipo_desplazamiento). Sus costos quedan en Costos, en la misma
    transaccion (Servicio/costos_automaticos.py)."""

    @staticmethod
    def _costos_estandar(valores, db, anteriores=None, campos=None):
        """Llena con el estandar lo que no se digito. Al editar, si cambia el
        tipo de desplazamiento y el costo de desplazamiento no se toco, se
        recalcula con el nuevo tipo."""
        estandar = costos_estandar.valores(db)
        if valores.get("costo_mano_obra") is None:
            valores["costo_mano_obra"] = estandar["visita_tecnica"]
        cambio_tipo = (
            anteriores is not None
            and valores.get("tipo_desplazamiento") != anteriores.get("tipo_desplazamiento")
            and (campos or {}).get("costo_desplazamiento", anteriores.get("costo_desplazamiento"))
            == anteriores.get("costo_desplazamiento")
        )
        if valores.get("costo_desplazamiento") is None or cambio_tipo:
            valores["costo_desplazamiento"] = costos_estandar.costo_desplazamiento(
                valores.get("tipo_desplazamiento"), estandar
            )
        return valores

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
            CorrectivosRepositorio._costos_estandar(valores, db)
            nuevo = Correctivo(**valores)
            db.add(nuevo)
            db.flush()
            sincronizar_correctivo(db, nuevo)
            if sesion is None:
                db.commit()
                db.refresh(nuevo)
            return nuevo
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
            CorrectivosRepositorio._costos_estandar(finales, db, anteriores=actuales, campos=campos)
            for campo, valor in finales.items():
                if campo in campos or valor != actuales.get(campo):
                    setattr(caso, campo, valor)
            db.flush()
            sincronizar_correctivo(db, caso)
            if sesion is None:
                db.commit()
                db.refresh(caso)
            return caso
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(correctivo_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            caso = db.query(Correctivo).filter(Correctivo.id == correctivo_id).first()
            if caso:
                borrar(db, ORIGEN_CORRECTIVO, caso.id)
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
