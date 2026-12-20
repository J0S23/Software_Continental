# Pruebas de pagos y cartera calculada (Etapa B, paso 8).
from datetime import datetime, timedelta

import pytest

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Facturacion import Facturacion
from Modulos.enums import EstadoFactura
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Servicio.cartera_calculada import cartera_por_factura, estado_por_dias_mora
from Servicio.Informes_mensuales import informe_general
from tests.conftest import asegurar_referencias, asegurar_referencias_de


def _factura(numero, total, vencimiento, cliente_id=500, periodo="07-2027", estado=EstadoFactura.PENDIENTE):
    asegurar_referencias(clientes=cliente_id, contratos=1)
    db = SessionLocal()
    try:
        factura = Facturacion(
            periodo=periodo, cliente_id=cliente_id, contrato_id=1, numero_factura=numero,
            subtotal=total, total_facturado=total, fecha_factura=vencimiento - timedelta(days=30),
            fecha_vencimiento=vencimiento, estado_factura=estado,
        )
        db.add(factura)
        db.commit()
        db.refresh(factura)
        return factura
    finally:
        db.close()


def _cuenta(factura_id):
    return next(c for c in cartera_por_factura(solo_con_saldo=False) if c["factura_id"] == factura_id)


def test_abono_deja_saldo_y_pago_total_marca_la_factura_pagada():
    factura = _factura("P-1", 100000, datetime(2030, 1, 31))

    PagosRepositorio.agregar(factura_id=factura.id, valor=40000, fecha_pago=datetime(2030, 1, 10))
    assert _cuenta(factura.id)["saldo"] == 60000
    assert FacturacionRepositorio.obtener_por_id(factura.id).estado_factura == EstadoFactura.PENDIENTE

    PagosRepositorio.agregar(factura_id=factura.id, valor=60000, fecha_pago=datetime(2030, 1, 20))
    assert _cuenta(factura.id)["saldo"] == 0
    assert FacturacionRepositorio.obtener_por_id(factura.id).estado_factura == EstadoFactura.PAGADA


def test_borrar_un_pago_devuelve_la_factura_a_pendiente():
    factura = _factura("P-2", 50000, datetime(2030, 1, 31))
    pago = PagosRepositorio.agregar(factura_id=factura.id, valor=50000)
    assert FacturacionRepositorio.obtener_por_id(factura.id).estado_factura == EstadoFactura.PAGADA

    PagosRepositorio.eliminar(pago.id)

    assert FacturacionRepositorio.obtener_por_id(factura.id).estado_factura == EstadoFactura.PENDIENTE
    assert _cuenta(factura.id)["saldo"] == 50000


def test_no_se_puede_pagar_mas_que_el_saldo():
    factura = _factura("P-3", 30000, datetime(2030, 1, 31))
    with pytest.raises(ErrorDeNegocio):
        PagosRepositorio.agregar(factura_id=factura.id, valor=30001)


def test_no_se_puede_pagar_una_factura_anulada():
    factura = _factura("P-4", 30000, datetime(2030, 1, 31), estado=EstadoFactura.ANULADA)
    with pytest.raises(ErrorDeNegocio):
        PagosRepositorio.agregar(factura_id=factura.id, valor=1000)


def test_dias_de_mora_y_edad_de_cartera():
    hoy = datetime.utcnow()
    factura = _factura("P-5", 80000, hoy - timedelta(days=45))
    PagosRepositorio.agregar(factura_id=factura.id, valor=20000)

    cuenta = _cuenta(factura.id)

    assert cuenta["saldo"] == 60000
    assert cuenta["dias_mora"] in (44, 45)
    assert cuenta["estado_cartera"] == "vencida 31-60 dias"
    assert estado_por_dias_mora(0) == "al dia"
    assert estado_por_dias_mora(91) == "mayor a 90 dias"


def test_recaudo_del_mes_son_los_pagos_recibidos_en_el_mes():
    # Factura de enero 2032 pagada en febrero 2032: el recaudo es de FEBRERO.
    factura = _factura("P-6", 70000, datetime(2032, 2, 15), periodo="01-2032")
    PagosRepositorio.agregar(factura_id=factura.id, valor=70000, fecha_pago=datetime(2032, 2, 5))

    assert informe_general("01-2032")["recaudado_mes"] == 0
    assert informe_general("02-2032")["recaudado_mes"] == 70000


def test_pago_por_la_api_con_saldo_excedido_devuelve_400(client, usuario_aprobado):
    factura = _factura("P-7", 10000, datetime(2030, 1, 31))
    client.post("/auth/login", json={"email": usuario_aprobado["email"], "contrasena": usuario_aprobado["password"]})

    respuesta = client.post("/api/pagos", json={"factura_id": factura.id, "fecha_pago": "2030-01-10", "valor": 99999})

    assert respuesta.status_code == 400
    assert "supera el saldo" in respuesta.json()["detail"]


def test_cartera_por_edad_del_dashboard_usa_el_saldo_real():
    from Servicio.Dashboard import serie_cartera_por_edad

    hoy = datetime.utcnow()
    factura = _factura("P-8", 90000, hoy - timedelta(days=10), periodo="11-2033")
    PagosRepositorio.agregar(factura_id=factura.id, valor=30000)

    serie = serie_cartera_por_edad("11-2033", meses=1)

    assert serie[0]["cartera_por_edad"]["1_30"] == 60000
