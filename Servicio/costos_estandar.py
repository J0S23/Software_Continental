# Costos estandar (seccion 11.3, paso 20): de donde salen los valores que se
# usan cuando un costo no se digita.
#   - visita tecnica -> mano de obra del correctivo;
#   - desplazamiento local / fuera de ciudad -> desplazamiento del correctivo;
#   - depreciacion mensual -> costo del equipo de respaldo (prorrateado por dias)
#     y depreciacion estimada en la rentabilidad. Si el equipo tiene valor de
#     adquisicion y vida util, se usa la suya en vez del estandar;
#   - costo por pagina -> referencia en la rentabilidad;
#   - toner por referencia -> promedio de lo entregado de cada consumible.
from sqlalchemy import func

from base_de_datos import SessionLocal
from Modulos.EntregasToner import EntregaToner
from Modulos.TiposInsumo import TipoInsumo
from Persistencia.CostosEstandarRepositorio import CLAVES_COSTO_ESTANDAR, CostosEstandarRepositorio

_CLAVE_DESPLAZAMIENTO = {"local": "desplazamiento_local", "fuera_ciudad": "desplazamiento_fuera_ciudad"}


def valores(db=None):
    """{clave: valor} de los costos estandar (0 si no se han definido)."""
    return CostosEstandarRepositorio.valores(db)


def costo_desplazamiento(tipo_desplazamiento, estandar):
    clave = _CLAVE_DESPLAZAMIENTO.get(tipo_desplazamiento or "")
    return estandar.get(clave, 0) if clave else 0


def depreciacion_mensual(equipo, estandar):
    """Depreciacion del equipo al mes: valor de adquisicion / vida util si el
    equipo los tiene; si no, el estandar."""
    if equipo is not None and (equipo.valor_adquisicion or 0) > 0 and (equipo.vida_util_meses or 0) > 0:
        return round(equipo.valor_adquisicion / equipo.vida_util_meses, 2)
    return estandar.get("depreciacion_mensual_equipo", 0)


def promedio_toner(db, tipo_insumo_id):
    """Costo unitario promedio de lo entregado de ese consumible (ponderado por
    cantidad), o None si no tiene entregas con costo."""
    total, cantidad = db.query(
        func.sum(EntregaToner.costo_unitario * EntregaToner.cantidad), func.sum(EntregaToner.cantidad),
    ).filter(EntregaToner.tipo_insumo_id == tipo_insumo_id, EntregaToner.costo_unitario > 0).one()
    return round(total / cantidad, 2) if total and cantidad else None


def costo_unitario_toner(db, consumible):
    """Costo de una unidad al entregarla: el del catalogo; si esta en 0, el
    promedio de las entregas anteriores del mismo consumible."""
    if consumible is None:
        return 0
    if (consumible.costo_unitario or 0) > 0:
        return consumible.costo_unitario
    return promedio_toner(db, consumible.id) or 0


def toner_promedio_por_referencia(db=None):
    propia = db is None
    db = db or SessionLocal()
    try:
        filas = []
        for c in db.query(TipoInsumo).order_by(TipoInsumo.id).all():
            filas.append({
                "tipo_insumo_id": c.id,
                "nombre": c.nombre,
                "referencia": c.referencia,
                "costo_catalogo": c.costo_unitario or 0,
                "costo_promedio_entregas": promedio_toner(db, c.id),
            })
        return filas
    finally:
        if propia:
            db.close()


def resumen():
    """Lo que devuelve /api/costos/estandar: los valores con su descripcion y
    el promedio de toner por referencia."""
    db = SessionLocal()
    try:
        actuales = valores(db)
        return {
            "costos_estandar": [
                {"clave": clave, "descripcion": desc, "unidad": unidad, "valor": actuales[clave]}
                for clave, (desc, unidad) in CLAVES_COSTO_ESTANDAR.items()
            ],
            "toner_por_referencia": toner_promedio_por_referencia(db),
        }
    finally:
        db.close()
