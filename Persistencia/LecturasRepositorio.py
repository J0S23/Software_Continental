from datetime import datetime

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Lecturas import Lecturas
from Servicio.reglas_lecturas import (
    CAMPOS_DETALLE,
    aplicar_edicion,
    estado_inicial,
    validar_y_completar,
)


class LecturasRepositorio:
    """CRUD de lecturas de contadores de equipos, base para calcular paginas
    y escaneos adicionales a facturar (ver Servicio/FacturacionAutomatica.py).
    agregar()/actualizar() son los que usan el formulario y la importacion:
    aplican las reglas de Servicio/reglas_lecturas.py. Validar, observar y
    facturar pasan por cambiar_estado() (Servicio/flujo_lecturas.py)."""

    @staticmethod
    def agregar(equipo_id, medio_lectura, estado_lectura=None,
        contador_bn=0, contador_color=0,
        contrato_id=None, cliente_id=None, periodo=None,
        fecha_lectura=None, sesion=None, **detalles):
        # **detalles: columnas del paso 16, ver reglas_lecturas.CAMPOS_DETALLE.
        desconocidos = set(detalles) - CAMPOS_DETALLE
        if desconocidos:
            raise ErrorDeNegocio(f"Campos de lectura desconocidos: {', '.join(sorted(desconocidos))}")
        valores = validar_y_completar({
            **detalles,
            "equipo_id": equipo_id, "medio_lectura": medio_lectura,
            "contador_bn": contador_bn or 0, "contador_color": contador_color or 0,
            "contrato_id": contrato_id, "cliente_id": cliente_id, "periodo": periodo,
        })
        valores["estado_lectura"] = estado_inicial(estado_lectura)
        db = sesion if sesion is not None else SessionLocal()
        try:
            nueva_lectura = Lecturas(**valores, fecha_lectura=fecha_lectura or datetime.utcnow())
            db.add(nueva_lectura)
            if sesion is None:
                db.commit()
                db.refresh(nueva_lectura)
            else:
                db.flush()
            return nueva_lectura
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(Lecturas).order_by(Lecturas.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(lectura_id):
        db = SessionLocal()
        try:
            return db.query(Lecturas).filter(Lecturas.id == lectura_id).first()
        finally:
            db.close()

    @staticmethod
    def obtener_por_contrato(contrato_id, periodo=None):
        """La necesita FacturacionAutomatica para traer las lecturas de un
        contrato, opcionalmente filtradas por periodo."""
        db = SessionLocal()
        try:
            query = db.query(Lecturas).filter(Lecturas.contrato_id == contrato_id)
            if periodo:
                query = query.filter(Lecturas.periodo == periodo)
            return query.order_by(Lecturas.fecha_lectura, Lecturas.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_equipo(equipo_id):
        """La necesita Informes_mensuales.informe_por_equipo, que antes
        hacia esta misma query directo con db.query()."""
        db = SessionLocal()
        try:
            return (
                db.query(Lecturas)
                .filter(Lecturas.equipo_id == equipo_id)
                .order_by(Lecturas.fecha_lectura, Lecturas.id)
                .all()
            )
        finally:
            db.close()

    @staticmethod
    def obtener_por_estado(estado_lectura):
        """Lecturas en un estado (p. ej. las 'registrada' que faltan por validar)."""
        db = SessionLocal()
        try:
            return (
                db.query(Lecturas)
                .filter(Lecturas.estado_lectura == estado_lectura)
                .order_by(Lecturas.periodo_num, Lecturas.equipo_id, Lecturas.id)
                .all()
            )
        finally:
            db.close()

    @staticmethod
    def obtener_todos_ordenado_por_equipo():
        """La necesita Alertas._alertas_lecturas: recorre todas las
        lecturas agrupadas por equipo y en orden cronologico para
        comparar cada lectura contra la anterior del mismo equipo."""
        db = SessionLocal()
        try:
            return db.query(Lecturas).order_by(Lecturas.equipo_id, Lecturas.fecha_lectura, Lecturas.id).all()
        finally:
            db.close()

    @staticmethod
    def actualizar(lectura_id, sesion=None, **campos):
        """Edicion desde el formulario o la importacion. Aplica las reglas del
        flujo: no deja validar/facturar a mano, bloquea lecturas facturadas y
        devuelve a 'registrada' una lectura validada si le cambian contadores."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            lectura = db.query(Lecturas).filter(Lecturas.id == lectura_id).first()
            if not lectura:
                return None
            campos = validar_y_completar(dict(campos))
            for nombre_campo, valor in aplicar_edicion(lectura, campos).items():
                setattr(lectura, nombre_campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(lectura)
            else:
                db.flush()
            return lectura
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def cambiar_estado(lectura_id, estado_lectura, sesion=None, **campos_flujo):
        """Uso interno del flujo (validar, observar, facturar): cambia el estado
        sin las restricciones del formulario. Quien llama ya reviso la regla."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            lectura = db.query(Lecturas).filter(Lecturas.id == lectura_id).first()
            if not lectura:
                return None
            lectura.estado_lectura = estado_lectura
            for nombre_campo, valor in campos_flujo.items():
                setattr(lectura, nombre_campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(lectura)
            else:
                db.flush()
            return lectura
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(lectura_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            lectura = db.query(Lecturas).filter(Lecturas.id == lectura_id).first()
            if lectura:
                db.delete(lectura)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()
