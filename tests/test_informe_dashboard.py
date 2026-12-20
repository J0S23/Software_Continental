# Pruebas del informe general y dashboard con paginas, rentabilidad,
# alertas de rentabilidad y filtro por empresa (Etapa B, paso 11).
# Los datos van a nombre de "Otra" empresa y en periodos lejanos para no
# mezclarse con los de otras pruebas (todas comparten la misma base).
from datetime import datetime

import pytest

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Costos import Costos
from Modulos.Equipos import Equipos
from Modulos.Facturacion import Facturacion
from Modulos.Lecturas import Lecturas
from Modulos.enums import EmpresaFacturadora, EstadoFactura, TipoCosto
from Persistencia.PagosRepositorio import PagosRepositorio
from Servicio.Alertas import _alertas_rentabilidad
from Servicio.Dashboard import dashboard_snapshot
from Servicio.filtro_empresa import normalizar_empresa
from Servicio.Informes_mensuales import informe_cartera, informe_general
from Servicio.RentabilidadAutomatica import calcular_mes
from tests.conftest import asegurar_referencias, asegurar_referencias_de

OTRA = EmpresaFacturadora.OTRA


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


def _contrato(numero, periodo, empresa=OTRA, paginas_bn=0, incluidas_bn=0, ingreso=0, costo=0,
              cliente_id=950):
    (contrato,) = _guardar(Contratos(
        numero_contrato=numero, cliente_id=cliente_id, estado_contrato="activo",
        fecha_inicio=datetime(2026, 1, 1), valor_mensual_base=100000,
        paginas_bn_incluidas=incluidas_bn, empresa_facturadora=empresa,
    ))
    (equipo,) = _guardar(Equipos(numero_serie=f"SER-{numero}", estado_equipo="instalado"))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, contador_inicial_bn=0))
    if paginas_bn:
        _guardar(Lecturas(
            equipo_id=equipo.id, contrato_id=contrato.id, periodo=periodo,
            medio_lectura="presencial", estado_lectura="validada", contador_bn=paginas_bn,
        ))
    factura = None
    if ingreso:
        (factura,) = _guardar(Facturacion(
            periodo=periodo, cliente_id=cliente_id, contrato_id=contrato.id,
            numero_factura=f"F-{numero}", empresa_factura=empresa,
            subtotal=ingreso, total_facturado=ingreso, estado_factura=EstadoFactura.PENDIENTE,
            fecha_factura=datetime(2034, 9, 1), fecha_vencimiento=datetime(2034, 9, 30),
        ))
    if costo:
        _guardar(Costos(
            periodo=periodo, cliente_id=cliente_id, contrato_id=contrato.id,
            tipo_costo=TipoCosto.TONER, descripcion="prueba", valor_total=costo,
        ))
    return contrato, factura


def test_informe_general_trae_paginas_y_contratos_de_baja_rentabilidad():
    _contrato("ID-1", "09-2034", paginas_bn=1200, incluidas_bn=1000, ingreso=100000, costo=20000)  # alta
    malo, _ = _contrato("ID-2", "09-2034", paginas_bn=300, ingreso=100000, costo=95000)  # baja (5%)

    informe = informe_general("09-2034", empresa=OTRA)

    assert informe["empresa"] == "Otra"
    assert informe["paginas_bn"] == 1500
    assert informe["paginas_producidas"] == 1500
    assert informe["paginas_adicionales"] == 500  # 200 del primero + 300 del segundo (sin incluidas)
    assert informe["contratos_baja_rentabilidad"] == 1
    assert informe["detalle_baja_rentabilidad"][0]["contrato_id"] == malo.id
    assert any("rentabilidad baja" in r for r in informe["recomendaciones"])


def test_filtro_por_empresa_separa_facturado_recaudo_y_cartera():
    _, f_otra = _contrato("EMP-1", "10-2034", ingreso=70000, cliente_id=951)
    _, f_cont = _contrato("EMP-2", "10-2034", empresa=EmpresaFacturadora.CONTINENTAL_LTDA,
                          ingreso=40000, cliente_id=952)
    PagosRepositorio.agregar(factura_id=f_otra.id, valor=30000, fecha_pago=datetime(2034, 10, 5))
    PagosRepositorio.agregar(factura_id=f_cont.id, valor=10000, fecha_pago=datetime(2034, 10, 6))

    otra = informe_general("10-2034", empresa="Otra")
    todas = informe_general("10-2034")

    assert otra["facturado_mes"] == 70000
    assert otra["recaudado_mes"] == 30000
    assert todas["facturado_mes"] >= 110000
    assert todas["recaudado_mes"] >= 40000
    clientes_cartera_otra = {c["cliente_id"] for c in informe_cartera("10-2034", "Otra")["clientes"]}
    assert 951 in clientes_cartera_otra and 952 not in clientes_cartera_otra


def test_dashboard_expone_paginas_y_baja_rentabilidad():
    _contrato("DB-1", "11-2034", paginas_bn=500, ingreso=50000, costo=60000)  # perdida

    snapshot = dashboard_snapshot("11-2034", empresa=OTRA)

    assert snapshot["paginas_producidas"] == 500
    assert snapshot["contratos_baja_rentabilidad"] == 1


def test_empresa_invalida_da_error_claro():
    with pytest.raises(ErrorDeNegocio):
        normalizar_empresa("Empresa Fantasma")
    assert normalizar_empresa("CONTINENTAL_LTDA") == EmpresaFacturadora.CONTINENTAL_LTDA
    assert normalizar_empresa("") is None


def test_alertas_de_rentabilidad_del_ultimo_mes_cerrado():
    hoy = datetime(2035, 2, 10)  # mes cerrado: 01-2035
    contrato, _ = _contrato("AL-1", "01-2035", paginas_bn=100, ingreso=10000, costo=30000)

    sin_calcular = _alertas_rentabilidad(hoy)
    assert [a["tipo"] for a in sin_calcular] == ["rentabilidad_mes_sin_calcular"]

    calcular_mes("01-2035", guardar=True)
    alertas = _alertas_rentabilidad(hoy)
    perdidas = [a for a in alertas if a["tipo"] == "contrato_con_perdida"]
    assert any(f"contrato {contrato.id} " in a["mensaje"] for a in perdidas)
    assert all(a["nivel"] == "critico" for a in perdidas)
