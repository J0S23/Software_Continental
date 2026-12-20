"""Periodo numerico (paso 23).

El periodo se sigue mostrando y recibiendo como texto "MM-YYYY" (asi lo usan
los formularios, la importacion de Excel y las rutas /api/informes/{periodo}),
pero como texto no se ordena bien: "02-2026" queda antes que "11-2025". Por
eso cada tabla con periodo guarda tambien periodo_num = AAAAMM (202602), que
si se ordena y se compara, y es el que usan las consultas por rango.

periodo_num lo llena este modulo solo, cada vez que se asigna "periodo" (al
crear o al editar), asi que nadie tiene que acordarse de mantenerlo."""
from sqlalchemy import event

from errores import ErrorDeNegocio

_VACIOS = (None, "", "N.A", "N/A")


def partes_periodo(texto):
    """(mes, anio) de un periodo escrito como 'MM-YYYY', 'M-YYYY', 'YYYY-MM'
    o con '/'. Lanza ErrorDeNegocio si no se puede leer."""
    partes = str(texto).strip().replace("/", "-").split("-")
    try:
        if len(partes) != 2:
            raise ValueError
        primero, segundo = int(partes[0]), int(partes[1])
    except ValueError:
        raise ErrorDeNegocio(f"Periodo invalido: '{texto}'. Usa el formato MM-YYYY.") from None
    mes, anio = (segundo, primero) if primero > 12 else (primero, segundo)
    if not 1 <= mes <= 12 or not 2000 <= anio <= 2100:
        raise ErrorDeNegocio(f"Periodo invalido: '{texto}'. Usa el formato MM-YYYY.")
    return mes, anio


def numero_periodo(texto):
    """AAAAMM del periodo, o None si viene vacio."""
    if texto in _VACIOS:
        return None
    mes, anio = partes_periodo(texto)
    return anio * 100 + mes


def texto_periodo(numero):
    """'MM-YYYY' a partir de AAAAMM."""
    if numero is None:
        return None
    return f"{numero % 100:02d}-{numero // 100}"


def sincronizar_periodo_num(modelo):
    """Engancha el modelo: al asignar periodo se normaliza a 'MM-YYYY' y se
    calcula periodo_num. Un periodo mal escrito se rechaza."""

    @event.listens_for(modelo.periodo, "set", retval=True)
    def _al_asignar(objetivo, valor, _anterior, _iniciador):
        numero = numero_periodo(valor)
        objetivo.periodo_num = numero
        return texto_periodo(numero)

    return modelo
