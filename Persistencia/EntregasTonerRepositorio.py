from datetime import datetime

from base_de_datos import SessionLocal
from Modulos.Equipos import Equipos
from Modulos.EntregasToner import EntregaToner
from Modulos.TiposInsumo import TipoInsumo
from Persistencia.TiposInsumoRepositorio import TiposInsumoRepositorio
from Servicio.costos_automaticos import ORIGEN_ENTREGA, borrar, periodo_de, sincronizar_entrega
from Servicio.costos_estandar import costo_unitario_toner
from Servicio.reglas_consumibles import validar_entrega

# Campos que se llenan solos: no se toman de lo que llega del formulario.
_CAMPOS_CALCULADOS = ("serial", "referencia", "fecha_entrega_anterior")


class EntregasTonerRepositorio:
    """CRUD de entregas de toner y consumibles (seccion 12.2). En la misma
    transaccion: valida contra el catalogo (Servicio/reglas_consumibles.py),
    completa cliente/contrato desde el equipo, toma el costo del catalogo (o el
    promedio de entregas si el catalogo esta en 0), descuenta el stock y deja
    su costo en Costos (Servicio/costos_automaticos.py)."""

    @staticmethod
    def _completar(db, valores):
        equipo = db.query(Equipos).filter(Equipos.id == valores.get("equipo_id")).first()
        if equipo is not None:
            valores["cliente_id"] = valores.get("cliente_id") or equipo.cliente_id
            valores["contrato_id"] = valores.get("contrato_id") or equipo.contrato_id
        # Bloqueado hasta guardar: dos entregas a la vez no pueden sacar la misma unidad.
        consumible = (db.query(TipoInsumo).filter(TipoInsumo.id == valores.get("tipo_insumo_id"))
                      .populate_existing().with_for_update().first())
        valores["serial"] = equipo.numero_serie if equipo else None
        valores["referencia"] = (consumible.referencia or consumible.nombre) if consumible else None
        anterior = (
            db.query(EntregaToner)
            .filter(
                EntregaToner.equipo_id == valores.get("equipo_id"),
                EntregaToner.fecha_entrega < valores["fecha_entrega"],
                EntregaToner.id != (valores.get("id") or 0),
            )
            .order_by(EntregaToner.fecha_entrega.desc())
            .first()
        )
        valores["fecha_entrega_anterior"] = anterior.fecha_entrega if anterior else None
        return equipo, consumible

    @staticmethod
    def agregar(
        equipo_id, tipo_insumo_id, persona_entrega, cliente_id=None,
        contrato_id=None, cantidad=1, costo_unitario=None, costo_total=None,
        persona_recibe="", motivo="", contador_bn=None, contador_color=None,
        observaciones="", evidencia_recibido=None,
        fecha_entrega=None, periodo=None, sesion=None, **_calculados,
    ):
        fecha_entrega = fecha_entrega or datetime.utcnow()
        valores = {
            "fecha_entrega": fecha_entrega, "periodo": periodo or periodo_de(fecha_entrega),
            "cliente_id": cliente_id, "contrato_id": contrato_id, "equipo_id": equipo_id,
            "tipo_insumo_id": int(tipo_insumo_id) if tipo_insumo_id is not None else None,
            "cantidad": cantidad if cantidad is not None else 1,
            "persona_entrega": persona_entrega, "persona_recibe": persona_recibe,
            "motivo": motivo, "contador_bn": contador_bn, "contador_color": contador_color,
            "observaciones": observaciones, "evidencia_recibido": evidencia_recibido,
        }
        db = sesion if sesion is not None else SessionLocal()
        try:
            equipo, consumible = EntregasTonerRepositorio._completar(db, valores)
            validar_entrega(consumible, equipo, valores["cantidad"])
            if costo_unitario is None:
                costo_unitario = costo_unitario_toner(db, consumible)
            valores["costo_unitario"] = costo_unitario
            valores["costo_total"] = costo_total if costo_total is not None else round(valores["cantidad"] * costo_unitario, 2)

            nueva_entrega = EntregaToner(**valores)
            db.add(nueva_entrega)
            db.flush()
            TiposInsumoRepositorio.descontar_stock(db, consumible.id, valores["cantidad"])
            sincronizar_entrega(db, nueva_entrega)
            if sesion is None:
                db.commit()
                db.refresh(nueva_entrega)
            return nueva_entrega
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
            return db.query(EntregaToner).all()
        finally:
            db.close()

    @staticmethod
    def obtener_todos_ordenado_por_equipo():
        #La necesita Alertas._alertas_toner: recorre todas las entregas agrupadas por equipo y en orden cronologico para comparar cada
        #entrega contra la anterior del mismo equipo.
        db = SessionLocal()
        try:
            return db.query(EntregaToner).order_by(EntregaToner.equipo_id, EntregaToner.fecha_entrega).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(entrega_id):
        db = SessionLocal()
        try:
            return db.query(EntregaToner).filter(EntregaToner.id == entrega_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_periodo(periodo):
        """La usan Informes_mensuales y Dashboard: filtrar en SQL, no
        traer todo a Python y filtrar despues."""
        db = SessionLocal()
        try:
            return db.query(EntregaToner).filter(EntregaToner.periodo == periodo).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_cliente(cliente_id, periodo=None):
        db = SessionLocal()
        try:
            query = db.query(EntregaToner).filter(EntregaToner.cliente_id == cliente_id)
            if periodo:
                query = query.filter(EntregaToner.periodo == periodo)
            return query.order_by(EntregaToner.fecha_entrega).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_equipo(equipo_id):
        db = SessionLocal()
        try:
            return (
                db.query(EntregaToner)
                .filter(EntregaToner.equipo_id == equipo_id)
                .order_by(EntregaToner.fecha_entrega)
                .all()
            )
        finally:
            db.close()

    @staticmethod
    def obtener_ultima_entrega(equipo_id, antes_de=None):
        #Sirve para 'ultima entrega anterior' y para que Alertas compare frecuencia entre entregas mas adelante.
        db = SessionLocal()
        try:
            query = db.query(EntregaToner).filter(EntregaToner.equipo_id == equipo_id)
            if antes_de:
                query = query.filter(EntregaToner.fecha_entrega < antes_de)
            return query.order_by(EntregaToner.fecha_entrega.desc()).first()
        finally:
            db.close()

    @staticmethod
    def actualizar(entrega_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            entrega = db.query(EntregaToner).filter(EntregaToner.id == entrega_id).first()
            if not entrega:
                return None
            actuales = {c.name: getattr(entrega, c.name) for c in EntregaToner.__table__.columns}
            campos = {k: v for k, v in campos.items() if k not in _CAMPOS_CALCULADOS}
            if "tipo_insumo_id" in campos and campos["tipo_insumo_id"] is not None:
                campos["tipo_insumo_id"] = int(campos["tipo_insumo_id"])
            finales = {**actuales, **campos}
            if finales.get("fecha_entrega") != actuales.get("fecha_entrega") and campos.get("periodo") in (None, actuales.get("periodo")):
                finales["periodo"] = periodo_de(finales["fecha_entrega"])

            # El stock que habia descontado esta entrega vuelve antes de validar la nueva cantidad.
            TiposInsumoRepositorio.descontar_stock(db, actuales["tipo_insumo_id"], -(actuales["cantidad"] or 0))
            equipo, consumible = EntregasTonerRepositorio._completar(db, finales)
            validar_entrega(consumible, equipo, finales.get("cantidad"))

            if finales.get("costo_unitario") is None:
                finales["costo_unitario"] = costo_unitario_toner(db, consumible)
            total_digitado = "costo_total" in campos and campos["costo_total"] != actuales.get("costo_total")
            if not total_digitado:
                finales["costo_total"] = round((finales["cantidad"] or 0) * (finales["costo_unitario"] or 0), 2)

            for nombre_campo, valor in finales.items():
                if nombre_campo != "id" and valor != actuales.get(nombre_campo):
                    setattr(entrega, nombre_campo, valor)
            db.flush()
            TiposInsumoRepositorio.descontar_stock(db, consumible.id, finales["cantidad"])
            sincronizar_entrega(db, entrega)
            if sesion is None:
                db.commit()
                db.refresh(entrega)
            return entrega
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(entrega_id, sesion=None):
        """Borra la entrega, devuelve su cantidad al stock y borra su costo."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            entrega = db.query(EntregaToner).filter(EntregaToner.id == entrega_id).first()
            if entrega:
                TiposInsumoRepositorio.descontar_stock(db, entrega.tipo_insumo_id, -(entrega.cantidad or 0))
                borrar(db, ORIGEN_ENTREGA, entrega.id)
                db.delete(entrega)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()
