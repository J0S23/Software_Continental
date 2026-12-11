# Reglas de cartera compartidas entre Alertas, Informes_mensuales y Dashboard,
# para que todos cuenten la mora con el MISMO criterio.
import unicodedata

# Estados de Cartera.estado que NO son mora. Cualquier otro valor no vacio
# (vencida 1-30/31-60/61-90, mayor a 90 dias, cobro juridico o texto libre)
# se trata como mora. "pagada" tambien es una opcion del formulario
# (catalogo_modelos.py) y obviamente no es mora.
ESTADOS_CARTERA_SIN_MORA = {"al dia", "acuerdo de pago", "pagada"}


def normalizar_texto(texto):
    """Minusculas, sin acentos y sin espacios en los extremos."""
    if not texto:
        return ""
    sin_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sin_acentos.strip().lower()


def esta_en_mora(estado):
    """True si el estado de cartera indica mora."""
    estado_normalizado = normalizar_texto(estado)
    return bool(estado_normalizado) and estado_normalizado not in ESTADOS_CARTERA_SIN_MORA