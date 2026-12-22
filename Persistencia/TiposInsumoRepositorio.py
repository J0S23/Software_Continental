from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.EntregasToner import EntregaToner
from Modulos.TiposInsumo import TipoInsumo
from Servicio.reglas_consumibles import ajustar_estado_por_stock, validar_consumible


class TiposInsumoRepositorio:
    """CRUD del catalogo de consumibles (seccion 12.1). Valida con
    Servicio/reglas_consumibles.py usando los valores FINALES (lo nuevo encima
    de lo guardado). El codigo, si se digita, no se puede repetir.
    EntregasTonerRepositorio mueve el stock con descontar_stock()."""

    @staticmethod
    def _validar_codigo_unico(db, codigo, excluir_id=None):
        if not codigo:
            return
        query = db.query(TipoInsumo).filter(TipoInsumo.codigo == codigo)
        if excluir_id is not None:
            query = query.filter(TipoInsumo.id != excluir_id)
        if query.first():
            raise ErrorDeNegocio(f"Ya existe un consumible con el codigo {codigo}.")

    @staticmethod
    def agregar(nombre, costo_unitario=0, stock_minimo=0, sesion=None, **otros):
        valores = validar_consumible({
            "nombre": nombre, "costo_unitario": costo_unitario or 0, "stock_minimo": stock_minimo or 0,
            "stock_disponible": otros.pop("stock_disponible", 0) or 0, **otros,
        })
        db = sesion if sesion is not None else SessionLocal()
        try:
            TiposInsumoRepositorio._validar_codigo_unico(db, valores.get("codigo"))
            nuevo_tipo = TipoInsumo(**valores)
            db.add(nuevo_tipo)
            if sesion is None:
                db.commit()
                db.refresh(nuevo_tipo)
            else:
                db.flush()
            return nuevo_tipo
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(TipoInsumo).order_by(TipoInsumo.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(tipo_insumo_id):
        db = SessionLocal()
        try:
            return db.query(TipoInsumo).filter(TipoInsumo.id == tipo_insumo_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_nombre(nombre):
        db = SessionLocal()
        try:
            return db.query(TipoInsumo).filter(TipoInsumo.nombre == nombre).first()
        finally:
            db.close()

    @staticmethod
    def actualizar(tipo_insumo_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            tipo = db.query(TipoInsumo).filter(TipoInsumo.id == tipo_insumo_id).first()
            if not tipo:
                return None
            actuales = {c.name: getattr(tipo, c.name) for c in TipoInsumo.__table__.columns}
            finales = validar_consumible({**actuales, **campos})
            TiposInsumoRepositorio._validar_codigo_unico(db, finales.get("codigo"), excluir_id=tipo.id)
            for nombre_campo, valor in finales.items():
                if nombre_campo != "id" and valor != actuales.get(nombre_campo):
                    setattr(tipo, nombre_campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(tipo)
            else:
                db.flush()
            return tipo
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def descontar_stock(db, tipo_insumo_id, cantidad):
        """Resta 'cantidad' del stock (negativa = devolver) y ajusta el estado.
        Va en la sesion de la entrega para que todo quede en la misma transaccion."""
        # Bloqueado hasta guardar, para que dos entregas a la vez descuenten las dos.
        tipo = (db.query(TipoInsumo).filter(TipoInsumo.id == tipo_insumo_id)
                .populate_existing().with_for_update().first())
        if tipo is None:
            return None
        tipo.stock_disponible = round((tipo.stock_disponible or 0) - (cantidad or 0), 4)
        tipo.estado = ajustar_estado_por_stock(
            {"estado": tipo.estado, "stock_disponible": tipo.stock_disponible}
        )["estado"]
        db.flush()
        return tipo

    @staticmethod
    def eliminar(tipo_insumo_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            tipo = db.query(TipoInsumo).filter(TipoInsumo.id == tipo_insumo_id).first()
            if tipo:
                if db.query(EntregaToner).filter(EntregaToner.tipo_insumo_id == tipo.id).first():
                    raise ErrorDeNegocio(
                        f"El consumible '{tipo.nombre}' tiene entregas registradas: "
                        "marcalo como descontinuado en vez de borrarlo."
                    )
                db.delete(tipo)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()
