from datetime import datetime, timedelta

from base_de_datos import SessionLocal
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Costos import Costos
from Modulos.Equipos import Equipos
from Modulos.Facturacion import Facturacion
from Modulos.Lecturas import Lecturas
from Modulos.enums import EstadoFactura, TipoCosto
from Servicio.Alertas import _alertas_contratos
from Servicio.FacturacionAutomatica import calcular_facturacion
from Servicio.Informes_mensuales import informe_general
from Servicio.reglas_cartera import esta_en_mora
from tests.conftest import asegurar_referencias, asegurar_referencias_de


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


def test_facturacion_automatica_sin_sesion_devuelve_401(client):
    assert client.get("/api/facturacion-automatica/1/11-2026").status_code == 401
    respuesta = client.post(
        "/api/facturacion-automatica/1/11-2026",
        json={"numero_factura": "X", "fecha_factura": "2026-11-30T00:00:00", "estado_factura": "pendiente"},
    )
    assert respuesta.status_code == 401


def test_esta_en_mora_usa_los_estados_reales():
    assert esta_en_mora("vencida 1-30 dias")
    assert esta_en_mora("Cobro jurídico")
    assert not esta_en_mora("al dia")
    assert not esta_en_mora("Al día")
    assert not esta_en_mora("pagada")
    assert not esta_en_mora(None)


def test_lectura_de_noviembre_tomada_en_diciembre_cuenta_como_anterior():
    (contrato,) = _guardar(Contratos(
        numero_contrato="C-PERIODO", cliente_id=1, estado_contrato="activo",
        fecha_inicio=datetime(2026, 1, 1), valor_mensual_base=100000,
        paginas_bn_incluidas=1000, valor_pagina_adicional_bn=50,
    ))
    (equipo,) = _guardar(Equipos(numero_serie="SER-PERIODO", estado_equipo="instalado"))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, contador_inicial_bn=0))
    _guardar(
        Lecturas(equipo_id=equipo.id, contrato_id=contrato.id, periodo="11-2026",
                 medio_lectura="presencial", estado_lectura="registrada",
                 contador_bn=10000, fecha_lectura=datetime(2026, 12, 2)),
        Lecturas(equipo_id=equipo.id, contrato_id=contrato.id, periodo="12-2026",
                 medio_lectura="presencial", estado_lectura="registrada",
                 contador_bn=11500, fecha_lectura=datetime(2027, 1, 3)),
    )

    calculo = calcular_facturacion(contrato.id, "12-2026")

    assert calculo["consumo_bn"] == 1500
    assert calculo["paginas_adicionales_bn"] == 500
    assert calculo["valor_adicional_bn"] == 500 * 50


def test_utilidad_del_informe_suma_todos_los_contratos():
    periodo = "01-2031"
    _guardar(
        Facturacion(periodo=periodo, cliente_id=1, contrato_id=901, numero_factura="F-901",
                    subtotal=1000, total_facturado=1000, estado_factura=EstadoFactura.PENDIENTE),
        Facturacion(periodo=periodo, cliente_id=2, contrato_id=902, numero_factura="F-902",
                    subtotal=3000, total_facturado=3000, estado_factura=EstadoFactura.PENDIENTE),
        Costos(periodo=periodo, cliente_id=1, contrato_id=901, equipo_id=1,
               tipo_costo=TipoCosto.TONER, valor_total=400),
    )

    datos = informe_general(periodo)

    assert datos["utilidad_bruta"] == 4000 - 400
    assert round(datos["margen_promedio"], 2) == 90.0


def test_alertas_de_vencimiento_escalonadas():
    hoy = datetime(2026, 12, 11)
    contratos = _guardar(
        Contratos(numero_contrato="V-80", estado_contrato="activo", fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=80)),
        Contratos(numero_contrato="V-45", estado_contrato="activo", fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=45)),
        Contratos(numero_contrato="V-10", estado_contrato="activo", fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=10)),
    )
    ids = {c.id: c.numero_contrato for c in contratos}

    tipos = {
        ids[a["referencia_id"]]: a["tipo"]
        for a in _alertas_contratos(hoy) if a["referencia_id"] in ids
    }

    assert tipos == {
        "V-80": "contrato_por_vencer_90",
        "V-45": "contrato_por_vencer_60",
        "V-10": "contrato_por_vencer_30",
    }