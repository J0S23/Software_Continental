# Pruebas de los calculos de dinero (Etapa B, paso 12): facturacion, IVA,
# pagos, cartera y rentabilidad, con casos de borde y redondeo.
import random
from datetime import datetime, timedelta

import pytest

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Equipos import Equipos
from Modulos.Facturacion import Facturacion
from Modulos.Lecturas import Lecturas
from Modulos.enums import EstadoFactura, TipoCosto
from Modulos.Costos import Costos
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Servicio.calculos_iva import calcular_iva, ingreso_sin_iva
from Servicio.cartera_calculada import cartera_por_factura, estado_por_dias_mora
from Servicio.FacturacionAutomatica import calcular_facturacion, generar_facturacion
from Servicio.RentabilidadAutomatica import calcular_rentabilidad
from tests.conftest import asegurar_referencias, asegurar_referencias_de

PERIODO = "04-2036"


def _guardar(*objetos):
    asegurar_referencias_de(*objetos)
    db = SessionLocal()
    try:
        for o in objetos:
            db.add(o)
        db.commit()
        for o in objetos:
            db.refresh(o)
        return objetos
    finally:
        db.close()


def _contrato(numero, equipos=1, **condiciones):
    datos = dict(
        numero_contrato=numero, cliente_id=960, estado_contrato="activo",
        fecha_inicio=datetime(2026, 1, 1), valor_mensual_base=0, porcentaje_iva=0,
    )
    datos.update(condiciones)
    (contrato,) = _guardar(Contratos(**datos))
    lista = []
    for i in range(equipos):
        (equipo,) = _guardar(Equipos(numero_serie=f"SER-{numero}-{i}", estado_equipo="instalado"))
        _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id,
                                contador_inicial_bn=0, contador_inicial_color=0))
        lista.append(equipo)
    return contrato, lista


def _lectura(contrato, equipo, periodo=PERIODO, bn=0, color=0):
    _guardar(Lecturas(
        equipo_id=equipo.id, contrato_id=contrato.id, periodo=periodo,
        medio_lectura="presencial", estado_lectura="validada",
        contador_bn=bn, contador_color=color,
    ))


# --- IVA ---------------------------------------------------------------

def test_iva_base_mas_iva_siempre_da_el_total_al_centavo():
    # Antes base, IVA y total se redondeaban por separado y en algunos valores
    # la factura quedaba descuadrada en 0,01.
    aleatorio = random.Random(12)
    for _ in range(5000):
        subtotal = round(aleatorio.uniform(1, 5_000_000), 2)
        porcentaje = aleatorio.choice([0, 5, 8, 16, 19])
        incluye = aleatorio.random() < 0.5
        base, iva, total = calcular_iva(subtotal, porcentaje, incluye)
        assert round(base + iva, 2) == total
        assert total == (subtotal if incluye else round(subtotal + iva, 2))


def test_iva_casos_conocidos():
    assert calcular_iva(1_234_567.89, 19, True) == (1_037_452.01, 197_115.88, 1_234_567.89)
    assert calcular_iva(0, 19, False) == (0, 0, 0)
    assert calcular_iva(None, None, False) == (0, 0, 0)


def test_ingreso_sin_iva_de_factura_manual_sin_subtotal():
    factura = Facturacion(subtotal=0, total_facturado=119000, valor_iva=19000)
    assert ingreso_sin_iva(factura) == 100000
    incluida = Facturacion(subtotal=119000, incluye_iva=True, valor_iva=19000)
    assert ingreso_sin_iva(incluida) == 100000


def test_factura_manual_calcula_iva_redondeado():
    asegurar_referencias(clientes=960)
    factura = FacturacionRepositorio.agregar(
        periodo=PERIODO, cliente_id=960, contrato_id=None, numero_factura="MAN-1",
        fecha_factura=datetime(2036, 4, 30), estado_factura=EstadoFactura.PENDIENTE,
        valor_mensual_base=100000.10, otros_cargos=0.2, porcentaje_iva=19,
    )
    assert factura.subtotal == 100000.30
    assert factura.valor_iva == 19000.06
    assert factura.total_facturado == 119000.36


# --- Facturacion automatica -------------------------------------------

def test_paginas_incluidas_se_comparan_contra_el_consumo_de_todos_los_equipos():
    contrato, (e1, e2) = _contrato(
        "DIN-MULTI", equipos=2, valor_mensual_base=500000,
        paginas_bn_incluidas=1000, valor_pagina_adicional_bn=30,
        paginas_color_incluidas=100, valor_pagina_adicional_color=250,
    )
    _lectura(contrato, e1, bn=700, color=80)
    _lectura(contrato, e2, bn=600, color=50)

    calculo = calcular_facturacion(contrato.id, PERIODO)

    assert calculo["consumo_bn"] == 1300 and calculo["paginas_adicionales_bn"] == 300
    assert calculo["consumo_color"] == 130 and calculo["paginas_adicionales_color"] == 30
    assert calculo["valor_adicional_bn"] == 9000
    assert calculo["valor_adicional_color"] == 7500
    assert calculo["subtotal"] == 516500


def test_consumo_dentro_de_lo_incluido_solo_cobra_la_mensualidad():
    contrato, (equipo,) = _contrato("DIN-INCL", valor_mensual_base=300000,
                                     paginas_bn_incluidas=2000, valor_pagina_adicional_bn=40)
    _lectura(contrato, equipo, bn=2000)

    calculo = calcular_facturacion(contrato.id, PERIODO)

    assert calculo["paginas_adicionales_bn"] == 0
    assert calculo["subtotal"] == 300000


def test_precios_con_decimales_no_dejan_basura_de_punto_flotante():
    contrato, (equipo,) = _contrato("DIN-DEC", valor_mensual_base=0.1,
                                     valor_pagina_adicional_bn=0.07, otros_cargos_mensuales=0.2)
    _lectura(contrato, equipo, bn=1000)

    calculo = calcular_facturacion(contrato.id, PERIODO)

    assert calculo["valor_adicional_bn"] == 70
    assert calculo["subtotal"] == 70.3  # antes 70.30000000000001


def test_contador_que_baja_se_reporta_y_bloquea_la_factura():
    contrato, (equipo,) = _contrato("DIN-BAJA", valor_mensual_base=100000, valor_pagina_adicional_bn=50)
    _lectura(contrato, equipo, periodo="03-2036", bn=5000)
    _lectura(contrato, equipo, periodo=PERIODO, bn=4200)

    calculo = calcular_facturacion(contrato.id, PERIODO)

    assert calculo["consumo_bn"] == 0
    assert any("bajo de 5000 a 4200" in i for i in calculo["inconsistencias"])
    with pytest.raises(ValueError):
        generar_facturacion(contrato.id, PERIODO, "F-BAJA", datetime(2036, 4, 30), EstadoFactura.PENDIENTE)


def test_factura_generada_guarda_los_mismos_valores_del_calculo():
    contrato, (equipo,) = _contrato("DIN-GEN", valor_mensual_base=250000, paginas_bn_incluidas=500,
                                     valor_pagina_adicional_bn=45, porcentaje_iva=19)
    _lectura(contrato, equipo, bn=733)

    calculo = calcular_facturacion(contrato.id, PERIODO)
    factura = generar_facturacion(contrato.id, PERIODO, "F-GEN", datetime(2036, 4, 30), EstadoFactura.PENDIENTE)

    assert factura.subtotal == calculo["subtotal"] == 260485
    assert factura.valor_iva == calculo["valor_iva"] == 49492.15
    assert factura.total_facturado == calculo["total_facturado"] == 309977.15


# --- Pagos y cartera ---------------------------------------------------

def _factura(numero, total, vencimiento):
    (factura,) = _guardar(Facturacion(
        periodo=PERIODO, cliente_id=961, contrato_id=None, numero_factura=numero,
        subtotal=total, total_facturado=total, fecha_vencimiento=vencimiento,
        estado_factura=EstadoFactura.PENDIENTE,
    ))
    return factura


def _cuenta(factura_id, hoy):
    return next(c for c in cartera_por_factura(hoy=hoy) if c["factura_id"] == factura_id)


def test_varios_abonos_con_centavos_saldan_la_factura_exacta():
    factura = _factura("DIN-ABONOS", 119000.36, datetime(2036, 5, 31))
    for valor in (40000.12, 40000.12, 39000.12):
        PagosRepositorio.agregar(factura_id=factura.id, valor=valor, fecha_pago=datetime(2036, 5, 1))

    cuenta = _cuenta(factura.id, datetime(2036, 6, 15))
    assert cuenta["saldo"] == 0
    assert cuenta["dias_mora"] == 0  # pagada: no tiene mora aunque ya vencio
    assert FacturacionRepositorio.obtener_por_id(factura.id).estado_factura == EstadoFactura.PAGADA
    with pytest.raises(ErrorDeNegocio):
        PagosRepositorio.agregar(factura_id=factura.id, valor=1, fecha_pago=datetime(2036, 5, 2))


def test_saldo_y_mora_de_una_factura_con_abono_parcial():
    factura = _factura("DIN-PARCIAL", 500000, datetime(2036, 5, 31))
    PagosRepositorio.agregar(factura_id=factura.id, valor=200000, fecha_pago=datetime(2036, 5, 20))

    cuenta = _cuenta(factura.id, datetime(2036, 7, 15))
    assert cuenta["valor_pagado"] == 200000
    assert cuenta["saldo"] == 300000
    assert cuenta["dias_mora"] == 45


@pytest.mark.parametrize("dias, esperado", [
    (0, "al dia"), (1, "vencida 1-30 dias"), (30, "vencida 1-30 dias"), (31, "vencida 31-60 dias"),
    (60, "vencida 31-60 dias"), (61, "vencida 61-90 dias"), (90, "vencida 61-90 dias"),
    (91, "mayor a 90 dias"),
])
def test_tramos_de_edad_de_cartera_en_los_bordes(dias, esperado):
    assert estado_por_dias_mora(dias) == esperado


# --- Rentabilidad -----------------------------------------------------

def test_rentabilidad_redondea_y_suma_varios_costos_del_mismo_tipo():
    contrato, (equipo,) = _contrato("DIN-RENT", valor_mensual_base=100000, porcentaje_iva=19)
    _lectura(contrato, equipo, bn=3)
    generar_facturacion(contrato.id, PERIODO, "F-RENT", datetime(2036, 4, 30), EstadoFactura.PENDIENTE)
    for valor in (10000.10, 10000.20, 13333.33):
        _guardar(Costos(periodo=PERIODO, cliente_id=960, contrato_id=contrato.id,
                        tipo_costo=TipoCosto.TONER, descripcion="toner", valor_total=valor))

    r = calcular_rentabilidad(contrato.id, PERIODO)

    assert r["ingreso_total"] == 100000  # sin el IVA de la factura
    assert r["costos_por_tipo"] == {"toner": 33333.63}
    assert r["utilidad_bruta"] == 66666.37
    assert r["margen"] == 66.67
    assert r["costo_por_pagina"] == 11111.21
