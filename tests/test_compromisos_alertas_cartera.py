# Pruebas de compromisos de pago y alertas de cartera (Etapa B, paso 9).
from datetime import datetime, timedelta

import pytest

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Contratos import Contratos
from Modulos.Facturacion import Facturacion
from Modulos.enums import EstadoFactura
from Persistencia.CompromisosPagoRepositorio import CompromisosPagoRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Servicio.Alertas import _alertas_cartera, _alertas_facturacion
from Servicio.compromisos_pago import compromisos_evaluados
from tests.conftest import asegurar_referencias, asegurar_referencias_de

HOY = datetime.utcnow()


def _guardar(objeto):
    asegurar_referencias_de(objeto)
    db = SessionLocal()
    try:
        db.add(objeto)
        db.commit()
        db.refresh(objeto)
        return objeto
    finally:
        db.close()


def _factura(numero, total, dias_vencida, cliente_id, contrato_id=1):
    return _guardar(Facturacion(
        periodo="01-2026", cliente_id=cliente_id, contrato_id=contrato_id, numero_factura=numero,
        subtotal=total, total_facturado=total, fecha_factura=HOY - timedelta(days=dias_vencida + 30),
        fecha_vencimiento=HOY - timedelta(days=dias_vencida), estado_factura=EstadoFactura.PENDIENTE,
    ))


def _estado(compromiso_id):
    return next(c for c in compromisos_evaluados() if c["id"] == compromiso_id)["estado"]


def _tipos_para(alertas, referencia_id):
    return {a["tipo"] for a in alertas if a["referencia_id"] == referencia_id}


# --- Compromisos de pago ---

def test_compromiso_cumplido_cuando_entra_el_pago_a_tiempo():
    factura = _factura("C-1", 100000, 5, cliente_id=701)
    compromiso = CompromisosPagoRepositorio.agregar(
        factura_id=factura.id, valor_comprometido=100000,
        fecha_acuerdo=HOY - timedelta(days=3), fecha_compromiso=HOY + timedelta(days=5),
    )
    assert compromiso.cliente_id == 701  # se toma de la factura
    assert _estado(compromiso.id) == "pendiente"

    PagosRepositorio.agregar(factura_id=factura.id, valor=100000, fecha_pago=HOY)

    assert _estado(compromiso.id) == "cumplido"


def test_compromiso_incumplido_si_paso_la_fecha_sin_pagar_completo():
    factura = _factura("C-2", 100000, 20, cliente_id=702)
    compromiso = CompromisosPagoRepositorio.agregar(
        factura_id=factura.id, valor_comprometido=80000,
        fecha_acuerdo=HOY - timedelta(days=15), fecha_compromiso=HOY - timedelta(days=2),
    )
    PagosRepositorio.agregar(factura_id=factura.id, valor=30000, fecha_pago=HOY - timedelta(days=5))

    assert _estado(compromiso.id) == "incumplido"
    assert "compromiso_incumplido" in _tipos_para(_alertas_cartera(HOY), compromiso.id)


def test_compromiso_cancelado_no_alerta():
    factura = _factura("C-3", 50000, 20, cliente_id=703)
    compromiso = CompromisosPagoRepositorio.agregar(
        factura_id=factura.id, valor_comprometido=50000, cancelado="Si",
        fecha_acuerdo=HOY - timedelta(days=15), fecha_compromiso=HOY - timedelta(days=2),
    )
    assert _estado(compromiso.id) == "cancelado"


def test_compromiso_con_factura_de_otro_cliente_se_rechaza():
    factura = _factura("C-4", 50000, 5, cliente_id=704)
    with pytest.raises(ErrorDeNegocio):
        CompromisosPagoRepositorio.agregar(
            cliente_id=999, factura_id=factura.id, valor_comprometido=10000,
            fecha_compromiso=HOY + timedelta(days=5),
        )


# --- Alertas de cartera (seccion 10.2) ---

def test_cliente_con_varias_facturas_vencidas_y_mora_sobre_el_limite():
    _factura("C-5", 10000, 10, cliente_id=705)
    _factura("C-6", 10000, 75, cliente_id=705)

    tipos = _tipos_para(_alertas_cartera(HOY), 705)

    assert "cliente_varias_facturas_vencidas" in tipos
    assert "cliente_mora_excede_limite" in tipos


def test_cliente_con_una_factura_vencida_reciente_queda_en_advertencia():
    _factura("C-7", 10000, 10, cliente_id=706)
    assert _tipos_para(_alertas_cartera(HOY), 706) == {"cliente_en_mora"}


def test_contrato_activo_con_cartera_critica():
    contrato = _guardar(Contratos(numero_contrato="CC-1", estado_contrato="activo", fecha_inicio=HOY))
    _factura("C-8", 10000, 120, cliente_id=707, contrato_id=contrato.id)

    assert "contrato_cartera_critica" in _tipos_para(_alertas_cartera(HOY), contrato.id)


def test_factura_con_abono_sigue_alertando_y_pagada_ya_no():
    factura = _factura("C-9", 100000, 3, cliente_id=708)
    PagosRepositorio.agregar(factura_id=factura.id, valor=40000)
    alerta = next(a for a in _alertas_facturacion(HOY) if a["referencia_id"] == factura.id)
    assert "60,000" in alerta["mensaje"]

    PagosRepositorio.agregar(factura_id=factura.id, valor=60000)
    assert not [a for a in _alertas_facturacion(HOY) if a["referencia_id"] == factura.id]
