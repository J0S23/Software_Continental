# Pruebas del IVA en contratos y facturacion automatica (Etapa B, paso 6).
from datetime import datetime

from base_de_datos import SessionLocal
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Costos import Costos
from Modulos.Equipos import Equipos
from Modulos.Lecturas import Lecturas
from Modulos.enums import EstadoFactura, TipoCosto
from Servicio.calculos_iva import calcular_iva
from Servicio.FacturacionAutomatica import calcular_facturacion, generar_facturacion
from Servicio.RentabilidadAutomatica import calcular_rentabilidad


def _guardar(*objetos):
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


def _contrato_con_lectura(numero, **condiciones_iva):
    """Contrato de 100.000 + 50.000 de otros cargos, con 500 paginas
    adicionales a 100 (= 50.000). Subtotal: 200.000."""
    (contrato,) = _guardar(Contratos(
        numero_contrato=numero, cliente_id=1, estado_contrato="activo",
        fecha_inicio=datetime(2026, 1, 1), valor_mensual_base=100000,
        otros_cargos_mensuales=50000, paginas_bn_incluidas=1000,
        valor_pagina_adicional_bn=100, **condiciones_iva,
    ))
    (equipo,) = _guardar(Equipos(numero_serie=f"SER-{numero}", estado_equipo="instalado"))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, contador_inicial_bn=0))
    _guardar(Lecturas(
        equipo_id=equipo.id, contrato_id=contrato.id, periodo="03-2027",
        medio_lectura="presencial", estado_lectura="validada",
        contador_bn=1500, fecha_lectura=datetime(2027, 4, 1),
    ))
    return contrato


def test_calcular_iva_sin_iva_incluido_lo_suma():
    assert calcular_iva(100000, 19, incluye_iva=False) == (100000, 19000, 119000)


def test_calcular_iva_con_iva_incluido_lo_extrae():
    assert calcular_iva(119000, 19, incluye_iva=True) == (100000, 19000, 119000)


def test_facturacion_suma_iva_y_otros_cargos():
    contrato = _contrato_con_lectura("IVA-APARTE", incluye_iva=False, porcentaje_iva=19)

    calculo = calcular_facturacion(contrato.id, "03-2027")

    assert calculo["subtotal"] == 200000
    assert calculo["valor_iva"] == 38000
    assert calculo["total_facturado"] == 238000


def test_facturacion_con_iva_incluido_no_lo_suma_dos_veces():
    contrato = _contrato_con_lectura("IVA-INCLUIDO", incluye_iva=True, porcentaje_iva=19)

    calculo = calcular_facturacion(contrato.id, "03-2027")

    assert calculo["total_facturado"] == 200000
    assert calculo["base_sin_iva"] == round(200000 / 1.19, 2)
    assert calculo["valor_iva"] == round(200000 - 200000 / 1.19, 2)


def test_contrato_exento_no_cobra_iva():
    contrato = _contrato_con_lectura("IVA-EXENTO", porcentaje_iva=0)

    calculo = calcular_facturacion(contrato.id, "03-2027")

    assert calculo["valor_iva"] == 0
    assert calculo["total_facturado"] == 200000


def test_rentabilidad_usa_el_ingreso_sin_iva():
    contrato = _contrato_con_lectura("IVA-RENTA", incluye_iva=False, porcentaje_iva=19)
    factura = generar_facturacion(
        contrato.id, "03-2027", numero_factura="F-IVA-RENTA",
        fecha_factura=datetime(2027, 4, 2), estado_factura=EstadoFactura.PENDIENTE,
    )
    _guardar(Costos(periodo="03-2027", cliente_id=1, contrato_id=contrato.id, equipo_id=1,
                    tipo_costo=TipoCosto.TONER, valor_total=50000))

    renta = calcular_rentabilidad(contrato.id, "03-2027")

    assert factura.total_facturado == 238000
    assert factura.valor_iva == 38000
    # Ingreso 200.000 (no 238.000) - costos 50.000 = 150.000, margen 75%.
    assert renta["ingreso_total"] == 200000
    assert renta["utilidad_bruta"] == 150000
    assert renta["margen"] == 75
