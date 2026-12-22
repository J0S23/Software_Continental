# Correcciones contra el documento de requerimientos (rama fixes/incoherencias).
# Datos en 2061-2063 para no cruzarse con las demas pruebas (base compartida).
from datetime import datetime, timedelta

import pytest

from errores import ErrorDeNegocio
from Modulos.enums import EstadoCliente, EstadoFactura, RolUsuario, TipoCosto
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.EquiposRespaldoRepositorio import EquiposRespaldoRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.RentabilidadRepositorio import RentabilidadRepositorio
from Servicio import Alertas
from Servicio.Dashboard import dashboard_snapshot, serie_paginas_por_cliente
from Servicio.FacturacionAutomatica import calcular_facturacion
from Servicio.Informes_mensuales import _recomendacion_cartera, informe_por_cliente, informe_por_equipo
from Servicio.RentabilidadAutomatica import accion_sugerida
from tests.conftest import asegurar_referencias
from tests.test_alertas_permisos import _cliente_con_rol, _equipo


def _contrato(numero, cliente_id, inicio=datetime(2061, 1, 1), **extra):
    asegurar_referencias(clientes=cliente_id)
    datos = dict(
        numero_contrato=numero, cliente_id=cliente_id, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=inicio, fecha_fin=datetime(2069, 12, 31),
        valor_mensual_base=1_000_000, paginas_bn_incluidas=1_000, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=50, valor_pagina_adicional_color=0,
    )
    return ContratosRepositorio.agregar(**{**datos, **extra})


def _instalar(contrato, serie, contador_inicial=0):
    equipo = _equipo(serie, contador_inicial_bn=contador_inicial)
    ContratoEquipoRepositorio.agregar(contrato_id=contrato.id, equipo_id=equipo.id,
                                      contador_inicial_bn=contador_inicial, fecha_instalacion=datetime(2061, 1, 2))
    return equipo


def _leer(contrato, equipo, periodo, contador, tomada):
    return LecturasRepositorio.agregar(equipo_id=equipo.id, contrato_id=contrato.id, cliente_id=contrato.cliente_id,
                                       periodo=periodo, medio_lectura="foto", contador_bn=contador,
                                       responsable_lectura="Ana", fecha_lectura=tomada)


# --- Consumo de los informes = consumo de la factura ----------------------

def test_consumo_de_informes_coincide_con_la_factura_aunque_la_lectura_se_tome_despues():
    contrato = _contrato("INC-1", 6101)
    equipo = _instalar(contrato, "INC-EQ-1", contador_inicial=500)
    _leer(contrato, equipo, "01-2061", 2_000, datetime(2061, 2, 2))   # lectura de enero tomada en febrero
    _leer(contrato, equipo, "02-2061", 5_000, datetime(2061, 3, 1))   # la de febrero, en marzo

    for periodo, esperado in (("01-2061", 1_500), ("02-2061", 3_000)):
        factura = calcular_facturacion(contrato.id, periodo)
        assert factura["consumo_bn"] == esperado
        assert informe_por_equipo(periodo, equipo.id)["consumo_mensual_bn"] == esperado
        cliente = informe_por_cliente(periodo, 6101)
        assert cliente["consumo"] == esperado
        assert cliente["paginas_adicionales"] == factura["paginas_adicionales_bn"]
    # El contador del informe es el de ese mes, no el ultimo que se conozca.
    assert informe_por_equipo("01-2061", equipo.id)["contador_actual_bn"] == 2_000


def test_paginas_incluidas_no_se_comparten_entre_contratos():
    usa_mucho, usa_poco = _contrato("INC-2A", 6102), _contrato("INC-2B", 6102)
    _leer(usa_mucho, _instalar(usa_mucho, "INC-EQ-2A"), "01-2061", 1_800, datetime(2061, 1, 30))
    _leer(usa_poco, _instalar(usa_poco, "INC-EQ-2B"), "01-2061", 100, datetime(2061, 1, 30))
    informe = informe_por_cliente("01-2061", 6102)
    assert informe["consumo"] == 1_900 and informe["paginas_incluidas"] == 2_000
    assert informe["paginas_adicionales"] == 800  # antes: 0, porque sumaba los dos contratos
    assert informe["valor_mensual_contratado"] == 2_000_000


def test_paginas_por_cliente_en_el_dashboard():
    contrato = _contrato("INC-3", 6103)
    _leer(contrato, _instalar(contrato, "INC-EQ-3"), "04-2061", 700, datetime(2061, 4, 30))
    serie = serie_paginas_por_cliente("04-2061", 2)
    assert [s["periodo"] for s in serie] == ["03-2061", "04-2061"]
    assert 6103 not in serie[0]["paginas_por_cliente"] and serie[1]["paginas_por_cliente"][6103] == 700


# --- Informe por equipo: ingreso y rentabilidad ---------------------------

def test_informe_por_equipo_trae_ingreso_y_rentabilidad_repartidos():
    contrato = _contrato("INC-4", 6104)
    a, b = _instalar(contrato, "INC-EQ-4A"), _instalar(contrato, "INC-EQ-4B")
    _leer(contrato, a, "05-2061", 750, datetime(2061, 5, 30))
    _leer(contrato, b, "05-2061", 250, datetime(2061, 5, 30))
    FacturacionRepositorio.agregar(periodo="05-2061", cliente_id=6104, contrato_id=contrato.id, numero_factura="INC-F-4",
                                   fecha_factura=datetime(2061, 5, 31), estado_factura=EstadoFactura.PENDIENTE,
                                   valor_mensual_base=1_000_000)
    CostosRepositorio.agregar(fecha_costo=datetime(2061, 5, 10), periodo="05-2061", cliente_id=6104,
                              contrato_id=contrato.id, equipo_id=a.id, tipo_costo=TipoCosto.REPUESTO,
                              descripcion="Rodillo", cantidad=1, valor_unitario=150_000, responsable="Ana")
    ia, ib = informe_por_equipo("05-2061", a.id), informe_por_equipo("05-2061", b.id)
    assert ia["ingreso_generado"] == 750_000 and ib["ingreso_generado"] == 250_000
    assert ia["utilidad"] == 600_000 and ia["rentabilidad"] == 80
    assert ib["rentabilidad"] == 100

    suelto = informe_por_equipo("05-2061", _equipo("INC-EQ-4C").id)
    assert suelto["ingreso_generado"] is None and suelto["rentabilidad"] is None


def test_asignar_un_equipo_a_un_contrato_le_pone_el_cliente():
    contrato = _contrato("INC-9", 6109)
    equipo = _instalar(contrato, "INC-EQ-9")
    assert EquiposRepositorio.obtener_por_id(equipo.id).cliente_id == 6109
    assert informe_por_cliente("01-2061", 6109)["equipos_instalados"] == 1

    ContratoEquipoRepositorio.retirar(ContratoEquipoRepositorio.obtener_activo_por_equipo(equipo.id).id)
    libre = EquiposRepositorio.obtener_por_id(equipo.id)
    assert (libre.cliente_id, libre.contrato_id, libre.estado_equipo) == (None, None, "disponible")


def test_informes_operativos_no_muestran_dinero_a_quien_no_puede_leerlo():
    contrato = _contrato("INC-5", 6105)
    equipo = _instalar(contrato, "INC-EQ-5")
    consulta, _ = _cliente_con_rol(RolUsuario.CONSULTA_LIMITADA, "inc.consulta@test.com")
    tecnico, _ = _cliente_con_rol(RolUsuario.SERVICIO_TECNICO, "inc.tecnico@test.com")
    gerencia, _ = _cliente_con_rol(RolUsuario.GERENCIA, "inc.gerencia@test.com")
    ruta = f"/api/informes/05-2061/equipo/{equipo.id}"
    dinero = {"ingreso_generado", "costo_total", "utilidad", "rentabilidad"}

    visto = consulta.get(ruta).json()["informe"]
    assert not (dinero | {"costos"}) & visto.keys() and "numero_serie" in visto
    visto = tecnico.get(ruta).json()["informe"]
    assert not dinero & visto.keys() and "costos" in visto
    assert dinero <= gerencia.get(ruta).json()["informe"].keys()

    informe = consulta.get("/api/informes/05-2061/tecnico").json()["informe"]
    assert "costos_tecnicos_por_contrato" not in informe
    assert "costo_tecnico_por_contrato" not in informe["indicadores"]


# --- Rentabilidad: accion sugerida y alertas ------------------------------

def _guardar(contrato_id, periodo, clasificacion, **extra):
    return RentabilidadRepositorio.agregar(periodo=periodo, contrato_id=contrato_id, clasificacion=clasificacion, **extra)


def test_accion_sugerida_segun_los_meses_seguidos():
    asegurar_referencias(contratos=[6111, 6112, 6113])
    assert accion_sugerida(6111, "03-2062", "alta") is None
    assert accion_sugerida(6111, "03-2062", "perdida") == "en_observacion"

    _guardar(6112, "12-2061", "baja")
    assert accion_sugerida(6112, "01-2062", "baja") == "para_renegociar"   # cruza el cambio de anio
    assert accion_sugerida(6112, "02-2062", "baja") == "en_observacion"    # enero no esta guardado

    _guardar(6113, "01-2062", "perdida")
    _guardar(6113, "02-2062", "perdida")
    assert accion_sugerida(6113, "03-2062", "perdida") == "para_finalizar"
    assert accion_sugerida(6113, "03-2062", "baja") == "para_renegociar"


def test_alerta_de_tarifa_desactualizada():
    contrato = _contrato("INC-6", 6106, inicio=datetime(2020, 1, 1))
    hoy = datetime.utcnow()

    def alertas(cuando):
        return [a for a in Alertas._alertas_tarifas(cuando) if a["mensaje"].startswith("El contrato INC-6 ")]

    assert len(alertas(hoy)) == 1
    HistorialRepositorio.registrar("contratos", contrato.id, "actualizar", 1, campo="observaciones_contractuales")
    assert len(alertas(hoy + timedelta(days=1))) == 1  # otro campo no cuenta como ajuste
    HistorialRepositorio.registrar("contratos", contrato.id, "actualizar", 1, campo="valor_mensual_base")
    assert alertas(hoy + timedelta(days=1)) == []
    assert len(alertas(hoy + timedelta(days=400))) == 1


def test_alerta_de_costos_tecnicos_altos():
    asegurar_referencias(contratos=[6121, 6122])
    alto = _guardar(6121, "02-2063", "media", ingresos=1_000_000, desglose_costos='{"repuesto": 250000, "mano_obra": 100000}')
    normal = _guardar(6122, "02-2063", "media", ingresos=1_000_000, desglose_costos='{"repuesto": 300000, "toner": 500000}')
    ids = {a["referencia_id"] for a in Alertas._alertas_rentabilidad(datetime(2063, 3, 5))
           if a["tipo"] == "contrato_costos_tecnicos_altos"}
    assert alto.id in ids and normal.id not in ids


# --- Historial, preventivos y respaldos -----------------------------------

def test_motivo_del_cambio_queda_en_el_historial():
    api, _ = _cliente_con_rol(RolUsuario.ADMINISTRADOR_GENERAL, "inc.admin@test.com")
    cliente = {"nombre": "Con motivo", "cliente_id": "INC-CLI", "tipo_cliente": "otro", "estado_cliente": "activo",
               "condicion_pago": "Contado", "estado_cartera_cliente": "Al dia"}
    creado = api.post("/api/clientes", json=cliente).json()["registro"]
    api.put(f"/api/clientes/{creado['id']}", json={**cliente, "ciudad": "Cali", "motivo_cambio": " Se mudaron "})
    api.put(f"/api/clientes/{creado['id']}", json={**cliente, "ciudad": "Bogota"})
    motivos = {h["valor_nuevo"]: h["motivo"] for h in api.get(f"/api/historial/clientes/{creado['id']}").json()["historial"]
               if h["campo"] == "ciudad"}
    assert motivos == {"Cali": "Se mudaron", "Bogota": None}
    assert not hasattr(ClientesRepositorio.obtener_por_id(creado["id"]), "motivo_cambio")


def test_preventivo_guarda_los_campos_de_la_seccion_13_1():
    api, _ = _cliente_con_rol(RolUsuario.SERVICIO_TECNICO, "inc.tecnico@test.com")
    datos = {"equipo_id": _equipo("INC-EQ-7").id, "fecha_programada": "2061-06-01", "toner_revisado": "Si",
             "estado_equipo_despues": "operativo", "recomendaciones_tecnicas": "Cambiar rodillo", "firma_cliente": "Luz"}
    registro = api.post("/api/mantenimientos_preventivos", json=datos).json()["registro"]
    assert registro["toner_revisado"] is True and registro["estado_equipo_despues"] == "operativo"
    assert registro["recomendaciones_tecnicas"] == "Cambiar rodillo" and registro["firma_cliente"] == "Luz"


@pytest.mark.parametrize("estado, esperado", [("operativo", "instalado"), ("fuera_de_servicio", "en_reparacion")])
def test_devolver_respaldo_desde_la_api(estado, esperado):
    asegurar_referencias(clientes=6107)
    principal = _equipo(f"INC-P-{estado}", estado_equipo="instalado")
    respaldo = _equipo(f"INC-R-{estado}", estado_equipo="de_respaldo")
    asignacion = EquiposRespaldoRepositorio.agregar(
        cliente_id=6107, equipo_principal_id=principal.id, equipo_respaldo_id=respaldo.id,
        motivo="Falla", tecnico_responsable="Luis", contador_inicial_respaldo=100,
    )
    ruta = f"/api/equipos-respaldo/{asignacion.id}/finalizar"
    consulta, _ = _cliente_con_rol(RolUsuario.CONSULTA_LIMITADA, "inc.consulta@test.com")
    assert consulta.post(ruta, json={}).status_code == 403

    api, _ = _cliente_con_rol(RolUsuario.SERVICIO_TECNICO, "inc.tecnico@test.com")
    assert api.post(ruta, json={"contador_final": 50}).status_code == 400      # menor que el inicial
    assert api.post(ruta, json={"estado_equipo_principal": "volando"}).status_code == 422
    assert EquiposRespaldoRepositorio.obtener_por_id(asignacion.id).estado_asignacion == "activo"

    datos = {"contador_final": 900, "estado_equipo_principal": estado, "estado_respaldo_retiro": "bueno"}
    assert api.post(ruta, json=datos).status_code == 200
    cerrada = EquiposRespaldoRepositorio.obtener_por_id(asignacion.id)
    assert cerrada.estado_asignacion == "devuelto" and cerrada.contador_final_respaldo == 900
    assert cerrada.fecha_real_retiro is not None and cerrada.estado_respaldo_retiro == "bueno"
    assert EquiposRepositorio.obtener_por_id(principal.id).estado_equipo == esperado
    assert EquiposRepositorio.obtener_por_id(respaldo.id).estado_equipo == "de_respaldo"
    assert api.post(ruta, json=datos).status_code == 400                       # ya devuelto
    with pytest.raises(ErrorDeNegocio):
        EquiposRespaldoRepositorio.finalizar(asignacion.id)


# --- Cartera, dashboard y exportaciones -----------------------------------

@pytest.mark.parametrize("mora, compromisos, texto", [
    (0, [], "Al dia"), (10, [], "recordatorio"), (45, [], "Pactar"), (120, [], "Escalar"),
    (120, ["pendiente"], "seguimiento"), (10, ["pendiente", "incumplido"], "incumplio"),
])
def test_recomendacion_de_cartera(mora, compromisos, texto):
    datos = {"saldo_pendiente": 100, "dias_mora_max": mora}
    assert texto in _recomendacion_cartera(datos, [{"estado": e} for e in compromisos])
    assert _recomendacion_cartera({**datos, "saldo_pendiente": 0}, []) == "Sin saldo pendiente"


def test_dashboard_trae_los_indicadores_de_la_seccion_18():
    datos = dashboard_snapshot("05-2061")
    assert {"correctivos_abiertos", "preventivos_pendientes"} <= datos.keys()
    assert list(datos["contratos_por_vencer_tramos"]) == ["0-30 dias", "31-60 dias", "61-90 dias"]


def test_exportaciones_de_informes_responden():
    contrato = _contrato("INC-8", 6108)
    ClientesRepositorio.actualizar(6108, estado_cliente=EstadoCliente.ACTIVO)
    equipo = _instalar(contrato, "INC-EQ-8")
    api, _ = _cliente_con_rol(RolUsuario.GERENCIA, "inc.gerencia@test.com")
    for informe in ("", "/cartera", "/tecnico", "/cliente/6108", f"/equipo/{equipo.id}"):
        for formato in ("pdf", "excel"):
            respuesta = api.get(f"/api/informes/05-2061{informe}/{formato}")
            assert respuesta.status_code == 200, (informe, formato, respuesta.text[:200])
