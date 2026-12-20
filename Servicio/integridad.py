"""Mensajes claros para las llaves foraneas (paso 23).

La base ya no deja guardar un registro que apunte a algo que no existe ni
borrar uno que otros usan. Sin este modulo el usuario veria un error interno
(IntegrityError); con el, ve que dato falta o que registros lo usan.

Lo usan servicios_datos.py (CRUD generico e importacion) antes de escribir.
Si algo se escapa (por ejemplo un servicio que escribe directo con un
repositorio), app.py convierte el IntegrityError en un 400 generico."""
from sqlalchemy import func, select

from base_de_datos import Base
from errores import ErrorDeNegocio

# Como se nombra un registro de cada tabla en los mensajes.
NOMBRES = {
    "clientes": "el cliente", "contratos": "el contrato", "equipos": "el equipo",
    "facturacion": "la factura", "sedes": "la sede", "tipos_insumo": "el consumible",
    "repuestos": "el repuesto", "contrato_equipos": "la asignacion", "lecturas": "la lectura",
    "usuarios": "el usuario",
}


def _nombre(tabla):
    return NOMBRES.get(tabla, f"el registro de {tabla}")


def _etiqueta(tabla):
    from catalogo_modelos import CATALOGO_DATOS
    return CATALOGO_DATOS.get(tabla, {}).get("etiqueta", tabla)


def validar_referencias(sesion, tabla, valores):
    """Revisa que cada *_id con llave foranea que viene en 'valores' exista."""
    tabla_sql = Base.metadata.tables.get(tabla)
    if tabla_sql is None:
        return
    for columna in tabla_sql.columns:
        valor = valores.get(columna.name)
        if valor in (None, "") or not columna.foreign_keys:
            continue
        for llave in columna.foreign_keys:
            destino = llave.column
            existe = sesion.execute(select(destino).where(destino == valor).limit(1)).first()
            if existe is None:
                raise ErrorDeNegocio(f"No existe {_nombre(destino.table.name)} con id {valor} ({columna.name}).")


def dependientes(sesion, tabla, registro_id):
    """{etiqueta: cantidad} de registros que apuntan a este y le impiden
    borrarse (las llaves con ON DELETE SET NULL no cuentan)."""
    encontrados = {}
    for otra in Base.metadata.sorted_tables:
        for llave in otra.foreign_keys:
            if llave.column.table.name != tabla or (llave.ondelete or "").upper() == "SET NULL":
                continue
            cantidad = sesion.execute(
                select(func.count()).select_from(otra).where(llave.parent == registro_id)
            ).scalar()
            if cantidad:
                etiqueta = _etiqueta(otra.name)
                encontrados[etiqueta] = encontrados.get(etiqueta, 0) + cantidad
    return encontrados


def verificar_sin_dependientes(sesion, tabla, registro_id):
    usados = dependientes(sesion, tabla, registro_id)
    if usados:
        detalle = ", ".join(f"{cantidad} en {etiqueta}" for etiqueta, cantidad in sorted(usados.items()))
        raise ErrorDeNegocio(
            f"No se puede eliminar {_nombre(tabla)} #{registro_id}: lo usan otros registros ({detalle}). "
            "Borra o cambia esos registros primero, o marcalo como inactivo."
        )
