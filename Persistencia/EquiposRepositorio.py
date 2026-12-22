from base_de_datos import SessionLocal, reservar_turno
from errores import ErrorDeNegocio
from Modulos.Equipos import Equipos
from Servicio.reglas_equipos import CAMPOS_DETALLE, validar_y_completar


class EquiposRepositorio:
    """CRUD de equipos fisicos. actualizar() es el punto usado por otros
    repositorios (ContratoEquipoRepositorio, Servicio/actas_movimientos.py,
    EquiposRespaldoRepositorio) para sincronizar estado_equipo/contrato_id."""

    @staticmethod
    def agregar(numero_serie, tipo_equipo, tecnologia, color, estado_equipo, estado_tecnico,
                recomendacion_tecnica="", modelo="", toner="", rend_orig=None, rend_gen=None,
                contador_inicial_bn=0, contador_inicial_color=0,
                cliente_id=None, contrato_id=None, sesion=None, **detalles):
        # **detalles: columnas del paso 15 (seccion 5), ver reglas_equipos.CAMPOS_DETALLE.
        desconocidos = set(detalles) - CAMPOS_DETALLE
        if desconocidos:
            raise ErrorDeNegocio(f"Campos de equipo desconocidos: {', '.join(sorted(desconocidos))}")
        valores = validar_y_completar({
            **detalles, "numero_serie": numero_serie,
            "contador_inicial_bn": contador_inicial_bn, "contador_inicial_color": contador_inicial_color,
        })
        numero_serie = valores["numero_serie"]
        detalles = {k: v for k, v in valores.items() if k in CAMPOS_DETALLE}
        EquiposRepositorio._verificar_unicos(numero_serie, detalles.get("codigo_interno"), sesion=sesion)
        db = sesion if sesion is not None else SessionLocal()
        try:
            nuevo_equipo = Equipos(
                **detalles,
                numero_serie=numero_serie, tipo_equipo=tipo_equipo, tecnologia=tecnologia,
                color=color, estado_equipo=estado_equipo, estado_tecnico=estado_tecnico,
                recomendacion_tecnica=recomendacion_tecnica, modelo=modelo, toner=toner,
                rend_orig=rend_orig, rend_gen=rend_gen,
                contador_inicial_bn=contador_inicial_bn, contador_inicial_color=contador_inicial_color,
                cliente_id=cliente_id, contrato_id=contrato_id,
            )
            db.add(nuevo_equipo)
            if sesion is None:
                db.commit()
                db.refresh(nuevo_equipo)
            else:
                db.flush()
            return nuevo_equipo
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(Equipos).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(equipo_id):
        db = SessionLocal()
        try:
            return db.query(Equipos).filter(Equipos.id == equipo_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_cliente(cliente_id):
        db = SessionLocal()
        try:
            return db.query(Equipos).filter(Equipos.cliente_id == cliente_id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_contrato(contrato_id):
        db = SessionLocal()
        try:
            return db.query(Equipos).filter(Equipos.contrato_id == contrato_id).all()
        finally:
            db.close()

    @staticmethod
    def actualizar(equipo_id, sesion=None, **valores):
        db = sesion if sesion is not None else SessionLocal()
        try:
            equipo = db.query(Equipos).filter(Equipos.id == equipo_id).first()
            if not equipo:
                return None
            # Se valida con los valores FINALES (lo nuevo encima de lo guardado),
            # pero solo se escriben las claves que llegaron.
            actuales = {c.name: getattr(equipo, c.name) for c in Equipos.__table__.columns}
            valores = {k: v for k, v in validar_y_completar({**actuales, **valores}).items() if k in valores}
            if "numero_serie" in valores or "codigo_interno" in valores:
                EquiposRepositorio._verificar_unicos(
                    valores.get("numero_serie"), valores.get("codigo_interno"), excluir_id=equipo.id, sesion=db,
                )
            for campo, valor in valores.items():
                setattr(equipo, campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(equipo)
            else:
                db.flush()
            return equipo
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def _verificar_unicos(numero_serie, codigo_interno, excluir_id=None, sesion=None):
        """Dos equipos fisicos no pueden tener el mismo serial ni el mismo
        codigo interno (las lecturas y facturas se cruzan por equipo)."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            reservar_turno(db, "equipos_unicos")
            for campo, valor, nombre in (
                (Equipos.numero_serie, numero_serie, "serial"),
                (Equipos.codigo_interno, codigo_interno, "codigo interno"),
            ):
                if not valor:
                    continue
                query = db.query(Equipos.id).filter(campo == valor)
                if excluir_id is not None:
                    query = query.filter(Equipos.id != excluir_id)
                otro = query.first()
                if otro:
                    raise ErrorDeNegocio(f"Ya existe el equipo {otro.id} con el {nombre} '{valor}'.")
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(equipo_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            equipo = db.query(Equipos).filter(Equipos.id == equipo_id).first()
            if equipo:
                db.delete(equipo)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()