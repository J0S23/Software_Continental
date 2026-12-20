# Pruebas de comparativos mes a mes y rankings (Etapa E, paso 21: seccion 17
# del documento). La base de pruebas es compartida, asi que se usan los años
# 2047-2048 y se revisan los registros propios o las diferencias entre meses.
from datetime import datetime

import pytest
from passlib.context import CryptContext

from Modulos.enums import EstadoAprobacion, EstadoCliente, EstadoFactura, RolUsuario, TipoCliente, TipoCosto
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.comparativos import comparativo, rankings, variacion_pct, variacion_puntos
from Servicio.Informes_mensuales import informe_general
from tests.conftest import asegurar_referencias, asegurar_referencias_de


def _factura(numero, periodo, total, fecha, cliente_id=4701, contrato_id=None, estado=EstadoFactura.PENDIENTE):
    asegurar_referencias(clientes=cliente_id, contratos=contrato_id)
    return FacturacionRepositorio.agregar(
        periodo=periodo, cliente_id=cliente_id, contrato_id=contrato_id, numero_factura=numero,
        fecha_factura=fecha, estado_factura=estado, valor_mensual_base=total,
    )


def _costo(periodo, valor, contrato_id=None, equipo_id=None, cliente_id=4701):
    asegurar_referencias(clientes=cliente_id)
    mes, anio = (int(x) for x in periodo.split("-"))
    return CostosRepositorio.agregar(fecha_costo=datetime(anio, mes, 15), periodo=periodo, cliente_id=cliente_id,
                                     contrato_id=contrato_id, equipo_id=equipo_id, tipo_costo=TipoCosto.OTRO,
                                     descripcion="prueba", responsable="test", valor_unitario=valor)


def _indicadores(periodo):
    return {i["clave"]: i for i in comparativo(periodo)["indicadores"]}


def test_variaciones():
    assert variacion_pct(120, 100) == 20
    assert variacion_pct(80, -100) == 180  # contra una base negativa se mide sobre su valor absoluto
    assert variacion_pct(50, 0) is None and variacion_pct(None, 10) is None
    assert variacion_puntos(31.5, 30) == 1.5


def test_comparativo_mes_anterior_y_acumulado():
    # Enero y febrero de 2047, y febrero de 2046 para el acumulado del año anterior.
    _factura("CMP-1", "01-2047", 100_000, datetime(2047, 1, 31))
    feb = _factura("CMP-2", "02-2047", 150_000, datetime(2047, 2, 28))
    _factura("CMP-3", "02-2047", 999_999, datetime(2047, 2, 28), estado=EstadoFactura.ANULADA)
    _factura("CMP-4", "02-2046", 200_000, datetime(2046, 2, 28))
    _costo("01-2047", 40_000)
    _costo("02-2047", 30_000)
    PagosRepositorio.agregar(factura_id=feb.id, valor=50_000, fecha_pago=datetime(2047, 2, 20))
    equipo = EquiposRepositorio.agregar(numero_serie="CMP-EQ-1", tipo_equipo="multifuncional", tecnologia="laser",
                                        color="No", estado_equipo="instalado", estado_tecnico="bueno")
    CorrectivosRepositorio.agregar(equipo_id=equipo.id, fecha_solicitud=datetime(2047, 2, 3, 8),
                                   fecha_atencion=datetime(2047, 2, 3, 10), falla_reportada="Atasco",
                                   prioridad="media", costo_mano_obra=0, costo_desplazamiento=0)

    ind = _indicadores("02-2047")
    facturado = ind["facturado"]
    assert (facturado["actual"], facturado["mes_anterior"], facturado["variacion_mes"]) == (150_000, 100_000, 50)
    assert (facturado["acumulado_anio"], facturado["base_acumulada"]) == (250_000, 200_000)
    assert facturado["variacion_acumulada"] == 25

    assert (ind["costos"]["actual"], ind["costos"]["acumulado_anio"]) == (30_000, 70_000)
    assert (ind["utilidad"]["actual"], ind["utilidad"]["mes_anterior"]) == (120_000, 60_000)
    margen = ind["margen"]
    assert (margen["actual"], margen["mes_anterior"], margen["variacion_mes"]) == (80, 60, 20)
    assert margen["acumulado_anio"] == 72  # (250.000 - 70.000) / 250.000
    assert margen["variacion_en"] == "puntos"
    assert ind["recaudado"]["actual"] == 50_000
    assert ind["correctivos_atendidos"]["actual"] == 1

    # La cartera es saldo al cierre: no se acumula. Febrero suma la factura nueva menos el abono.
    assert ind["cartera"]["acumulado_anio"] is None
    assert ind["cartera"]["actual"] - ind["cartera"]["mes_anterior"] == 100_000

    # Las facturas anuladas tampoco cuentan en el informe general.
    assert informe_general("02-2047")["facturado_mes"] == 150_000


def test_contratos_y_equipos_como_estaban_en_el_mes():
    asegurar_referencias(clientes=4702)
    antes = _indicadores("05-2047")
    contrato = ContratosRepositorio.agregar(
        numero_contrato="CMP-C-1", cliente_id=4702, estado_contrato="finalizado", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2047, 6, 1), fecha_fin=datetime(2047, 8, 31),
        valor_mensual_base=0, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0,
    )
    equipo = EquiposRepositorio.agregar(numero_serie="CMP-EQ-2", tipo_equipo="multifuncional", tecnologia="laser",
                                        color="No", estado_equipo="disponible", estado_tecnico="bueno")
    ContratoEquipoRepositorio.agregar(contrato_id=contrato.id, equipo_id=equipo.id, fecha_instalacion=datetime(2047, 6, 2))
    despues = _indicadores("06-2047")
    # Hoy esta finalizado, pero en junio de 2047 estaba en ejecucion y con el equipo instalado.
    assert despues["contratos_activos"]["actual"] - antes["contratos_activos"]["actual"] == 1
    assert despues["equipos_instalados"]["actual"] - antes["equipos_instalados"]["actual"] == 1


def _contrato_con_equipos(numero, cliente_id, valor, series):
    contrato = ContratosRepositorio.agregar(
        numero_contrato=numero, cliente_id=cliente_id, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2048, 1, 1), fecha_fin=datetime(2048, 12, 31),
        valor_mensual_base=valor, paginas_bn_incluidas=100_000, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0,
    )
    equipos = []
    for serie in series:
        equipo = EquiposRepositorio.agregar(numero_serie=serie, tipo_equipo="multifuncional", tecnologia="laser",
                                            color="No", estado_equipo="disponible", estado_tecnico="bueno")
        ContratoEquipoRepositorio.agregar(contrato_id=contrato.id, equipo_id=equipo.id,
                                          fecha_instalacion=datetime(2048, 1, 2))
        equipos.append(equipo)
    return contrato, equipos


def _lectura(equipo, contrato, periodo, contador):
    return LecturasRepositorio.agregar(equipo_id=equipo.id, contrato_id=contrato.id, periodo=periodo,
                                       medio_lectura="foto", contador_bn=contador, responsable_lectura="Ana")


def test_rankings_de_clientes_y_equipos():
    cliente_a, cliente_b = (
        ClientesRepositorio.agregar(
            tipo_cliente=TipoCliente.EMPRESA_PRIVADA, estado_cliente=EstadoCliente.ACTIVO,
            condicion_pago="Credito 30 dias", estado_cartera_cliente="Al dia",
            nombre=f"Cliente Ranking {letra}", cliente_id=f"RANK-{letra}",
        )
        for letra in ("A", "B")
    )
    contrato_a, (eq1, eq2) = _contrato_con_equipos("CMP-R-A", cliente_a.id, 300_000, ["CMP-R-1", "CMP-R-2"])
    contrato_b, (eq3,) = _contrato_con_equipos("CMP-R-B", cliente_b.id, 100_000, ["CMP-R-3"])

    for contrato, cliente, valor, numero in ((contrato_a, cliente_a, 300_000, "CMP-RF-A"),
                                             (contrato_b, cliente_b, 100_000, "CMP-RF-B")):
        _factura(numero, "03-2048", valor, datetime(2048, 3, 31), cliente_id=cliente.id, contrato_id=contrato.id)
    # El equipo 1 imprime 3 veces lo que el 2: se lleva 3/4 del ingreso del contrato A.
    _lectura(eq1, contrato_a, "03-2048", 3_000)
    _lectura(eq2, contrato_a, "03-2048", 1_000)
    _lectura(eq3, contrato_b, "03-2048", 500)
    _costo("03-2048", 20_000, contrato_a.id, eq2.id, cliente_a.id)    # va solo al equipo 2
    _costo("03-2048", 40_000, contrato_a.id, None, cliente_a.id)      # se reparte entre 1 y 2
    _costo("03-2048", 150_000, contrato_b.id, eq3.id, cliente_b.id)   # el contrato B queda en perdida
    for dia in (4, 11):
        CorrectivosRepositorio.agregar(equipo_id=eq3.id, fecha_solicitud=datetime(2048, 3, dia, 8),
                                       falla_reportada="Atasco", prioridad="baja",
                                       costo_mano_obra=0, costo_desplazamiento=0)

    r = rankings("03-2048", "mes", top=50)
    clientes = {f["cliente_id"]: f for f in r["clientes_mas_rentables"]}
    assert clientes[cliente_a.id] == {"cliente_id": cliente_a.id, "nombre": "Cliente Ranking A", "ingreso": 300_000,
                                      "costo": 60_000, "utilidad": 240_000, "margen": 80}
    menos = [f["cliente_id"] for f in r["clientes_menos_rentables"]]
    assert menos.index(cliente_b.id) < menos.index(cliente_a.id)

    equipos = {f["equipo_id"]: f for f in r["equipos_mas_rentables"]}
    assert (equipos[eq1.id]["ingreso"], equipos[eq1.id]["costo"]) == (225_000, 20_000)
    assert (equipos[eq2.id]["ingreso"], equipos[eq2.id]["costo"]) == (75_000, 40_000)
    assert equipos[eq3.id]["utilidad"] == -50_000
    assert r["equipos_menos_rentables"][0]["utilidad"] <= -50_000
    assert {"equipo_id": eq3.id, "serial": "CMP-R-3", "correctivos": 2} in r["equipos_mas_fallas"]

    # Acumulado del año: suma enero a marzo (aqui solo hay datos en marzo).
    anual = rankings("03-2048", "anio", top=50)
    assert anual["periodos"] == ["01-2048", "02-2048", "03-2048"]
    assert {f["cliente_id"]: f for f in anual["clientes_mas_rentables"]}[cliente_a.id]["utilidad"] == 240_000
    with pytest.raises(ValueError, match="Alcance"):
        rankings("03-2048", "semana")


def test_api_comparativo_rankings_y_exportes(client):
    UsuariosRepositorio.agregar(
        nombre_usuario="gerencia.comparativo@test.com", email="gerencia.comparativo@test.com",
        rol=RolUsuario.SUBGERENCIA_FINANCIERA, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "gerencia.comparativo@test.com", "contrasena": "Clave123!"})

    comp = client.get("/api/informes/02-2047/comparativo").json()["comparativo"]
    assert comp["periodo_anterior"] == "01-2047" and len(comp["indicadores"]) == 13
    assert [m["periodo"] for m in comp["serie_anio"]] == ["01-2047", "02-2047"]
    ranking = client.get("/api/informes/03-2048/rankings?alcance=anio&top=3").json()["rankings"]
    assert ranking["alcance"] == "anio" and len(ranking["clientes_mas_rentables"]) <= 3

    assert client.get("/api/informes/03-2048/rankings?alcance=semana").status_code == 400
    assert client.get("/api/informes/02-2047/comparativo?empresa=Nadie").status_code == 400

    pdf = client.get("/api/informes/02-2047/comparativo/pdf?alcance=anio")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    excel = client.get("/api/informes/02-2047/comparativo/excel")
    assert excel.status_code == 200 and excel.content.startswith(b"PK")
