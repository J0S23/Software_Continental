from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.CostosEstandar import CostoEstandar

# Claves de la seccion 11.3. El "costo promedio de toner por referencia" no
# es una fila: se calcula de las entregas (Servicio/costos_estandar.py).
CLAVES_COSTO_ESTANDAR = {
    "visita_tecnica": ("Costo promedio por visita tecnica (mano de obra)", "por visita"),
    "desplazamiento_local": ("Costo promedio por desplazamiento local", "por desplazamiento"),
    "desplazamiento_fuera_ciudad": ("Costo promedio por desplazamiento fuera de ciudad", "por desplazamiento"),
    "depreciacion_mensual_equipo": ("Costo mensual estimado de depreciacion del equipo", "por equipo al mes"),
    "costo_por_pagina": ("Costo estimado por pagina (referencia)", "por pagina"),
}


def _validar(valores):
    clave = valores.get("clave")
    if clave is not None:
        clave = str(clave).strip().lower().replace(" ", "_")
        if clave not in CLAVES_COSTO_ESTANDAR:
            raise ErrorDeNegocio(f"Clave no valida. Usa: {', '.join(CLAVES_COSTO_ESTANDAR)}")
        valores["clave"] = clave
        descripcion, unidad = CLAVES_COSTO_ESTANDAR[clave]
        valores["descripcion"] = valores.get("descripcion") or descripcion
        valores["unidad"] = valores.get("unidad") or unidad
    if (valores.get("valor") or 0) < 0:
        raise ErrorDeNegocio("El costo estandar no puede ser negativo.")
    return valores


class CostosEstandarRepositorio:
    """CRUD de los costos estandar (seccion 11.3). Una sola fila por clave."""

    @staticmethod
    def agregar(clave, valor=0, sesion=None, **otros):
        valores = _validar({"clave": clave, "valor": valor or 0, **otros})
        db = sesion if sesion is not None else SessionLocal()
        try:
            if db.query(CostoEstandar).filter(CostoEstandar.clave == valores["clave"]).first():
                raise ErrorDeNegocio(f"Ya existe el costo estandar '{valores['clave']}': editalo.")
            nuevo = CostoEstandar(**valores)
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
            return db.query(CostoEstandar).order_by(CostoEstandar.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(costo_id):
        db = SessionLocal()
        try:
            return db.query(CostoEstandar).filter(CostoEstandar.id == costo_id).first()
        finally:
            db.close()

    @staticmethod
    def valores(db=None):
        """{clave: valor} con todas las claves (0 si falta la fila)."""
        propia = db is None
        db = db or SessionLocal()
        try:
            filas = {f.clave: f.valor or 0 for f in db.query(CostoEstandar).all()}
        finally:
            if propia:
                db.close()
        return {clave: filas.get(clave, 0) for clave in CLAVES_COSTO_ESTANDAR}

    @staticmethod
    def actualizar(costo_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            fila = db.query(CostoEstandar).filter(CostoEstandar.id == costo_id).first()
            if not fila:
                return None
            if "clave" in campos and campos["clave"] != fila.clave:
                raise ErrorDeNegocio("La clave de un costo estandar no se cambia; edita solo el valor.")
            campos = _validar({**campos, "clave": fila.clave})
            for nombre_campo, valor in campos.items():
                setattr(fila, nombre_campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(fila)
            else:
                db.flush()
            return fila
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(costo_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            fila = db.query(CostoEstandar).filter(CostoEstandar.id == costo_id).first()
            if fila:
                db.delete(fila)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()
