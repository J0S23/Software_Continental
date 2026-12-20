# Reglas del catalogo de consumibles y de las entregas de toner (paso 20,
# secciones 12.1 y 12.2). Sin importaciones de repositorios para que los
# repositorios la usen sin importaciones circulares.
import re

from errores import ErrorDeNegocio

TIPOS_CONSUMIBLE = ["toner", "unidad_imagen", "tambor", "fusor", "rodillo", "otro"]
COLORES_CONSUMIBLE = ["negro", "cyan", "magenta", "yellow", "otro"]
ESTADOS_CONSUMIBLE = ["activo", "agotado", "descontinuado"]
MOTIVOS_ENTREGA = ["programada", "agotado", "correctivo", "respaldo", "otro"]

_LISTAS = {
    "tipo_consumible": TIPOS_CONSUMIBLE,
    "color": COLORES_CONSUMIBLE,
    "estado": ESTADOS_CONSUMIBLE,
}
# Valor que deja la importacion de Excel en los textos que vienen vacios.
_VACIOS = (None, "", "N.A")


def _opcion(valor, opciones, campo):
    if valor in _VACIOS:
        return None
    normalizado = str(valor).strip().lower().replace(" ", "_")
    if normalizado not in opciones:
        raise ErrorDeNegocio(f"Valor no valido para '{campo}'. Usa: {', '.join(opciones)}")
    return normalizado


def validar_consumible(valores):
    """Valida un consumible (dict con los valores finales). Modifica y devuelve 'valores'.
    El estado sigue al stock: sin stock pasa a 'agotado' y, si vuelve a haber,
    regresa a 'activo'. Un consumible 'descontinuado' se queda asi."""
    for campo, opciones in _LISTAS.items():
        if campo in valores:
            valores[campo] = _opcion(valores[campo], opciones, campo)

    for campo in ("costo_unitario", "stock_disponible", "stock_minimo"):
        if (valores.get(campo) or 0) < 0:
            raise ErrorDeNegocio(f"'{campo}' no puede ser negativo.")

    for campo in ("codigo", "referencia", "marca", "proveedor", "modelos_compatibles"):
        if valores.get(campo) in _VACIOS:
            valores[campo] = None
        elif isinstance(valores.get(campo), str):
            valores[campo] = valores[campo].strip()

    return ajustar_estado_por_stock(valores)


def ajustar_estado_por_stock(valores):
    estado = valores.get("estado") or "activo"
    stock = valores.get("stock_disponible") or 0
    if estado != "descontinuado":
        estado = "agotado" if stock <= 0 else "activo"
    valores["estado"] = estado
    return valores


def _normalizar_modelo(texto):
    """'MX-611 dhe' y 'mx611DHE' son el mismo modelo: sin espacios, guiones ni mayusculas."""
    return re.sub(r"[\s\-_./]", "", str(texto or "")).lower()


def es_compatible(modelos_compatibles, modelo_equipo):
    """True si el consumible no tiene modelos definidos, si el equipo no tiene
    modelo o si el modelo del equipo esta en la lista (sin distinguir espacios,
    guiones ni mayusculas)."""
    if not modelos_compatibles or not modelo_equipo:
        return True
    modelo = _normalizar_modelo(modelo_equipo)
    return any(_normalizar_modelo(m) == modelo for m in str(modelos_compatibles).split(",") if m.strip())


def validar_entrega(consumible, equipo, cantidad, stock_que_vuelve=0):
    """Reglas de una entrega (seccion 12.2) contra el catalogo:
      - el consumible existe y no esta descontinuado;
      - es compatible con el modelo del equipo;
      - la cantidad es positiva y hay stock (stock_que_vuelve es lo que la
        misma entrega ya habia descontado, al editarla)."""
    if consumible is None:
        raise ErrorDeNegocio("El consumible entregado no existe en el catalogo.")
    if (consumible.estado or "") == "descontinuado":
        raise ErrorDeNegocio(f"El consumible '{consumible.nombre}' esta descontinuado.")
    if equipo is not None and not es_compatible(consumible.modelos_compatibles, equipo.modelo):
        raise ErrorDeNegocio(
            f"El consumible '{consumible.nombre}' no es compatible con el modelo {equipo.modelo} "
            f"(compatible con: {consumible.modelos_compatibles})."
        )
    if cantidad is None or cantidad <= 0:
        raise ErrorDeNegocio("La cantidad entregada debe ser mayor que 0.")
    disponible = (consumible.stock_disponible or 0) + stock_que_vuelve
    if cantidad > disponible:
        raise ErrorDeNegocio(
            f"No hay stock suficiente de '{consumible.nombre}': hay {disponible:g} y se quieren entregar {cantidad:g}. "
            "Carga primero la entrada en el catalogo de consumibles."
        )
