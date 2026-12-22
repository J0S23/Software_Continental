# Pruebas del catalogo de consumibles y de los costos automaticos (Etapa D,
# paso 20: secciones 11.3, 12.1 y 12.2 del documento): stock, compatibilidad,
# costos estandar, filas generadas en Costos sin duplicar, costo tecnico
# unificado, depreciacion en la rentabilidad, alerta de stock y API.
from datetime import datetime, timedelta

import pytest
from passlib.context import CryptContext

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Costos import Costos
from Modulos.CostosEstandar import CostoEstandar
from Modulos.enums import EstadoAprobacion, RolUsuario, TipoCosto
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Persistencia.CostosEstandarRepositorio import CostosEstandarRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.EntregasTonerRepositorio import EntregasTonerRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.EquiposRespaldoRepositorio import EquiposRespaldoRepositorio
from Persistencia.TiposInsumoRepositorio import TiposInsumoRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.Alertas import _alertas_stock
from Servicio.indicadores_tecnicos import indicadores_tecnicos
from Servicio.reglas_consumibles import es_compatible, validar_consumible
from Servicio.RentabilidadAutomatica import calcular_rentabilidad
from tests.conftest import asegurar_referencias, asegurar_referencias_de


def _costos_de(origen, origen_id):
    db = SessionLocal()
    try:
        return {c.tipo_costo: c for c in db.query(Costos).filter(Costos.origen == origen, Costos.origen_id == origen_id)}
    finally:
        db.close()


@pytest.fixture
def estandar():
    """Pone costos estandar y los deja en 0 al terminar (la base es compartida)."""
    valores = {"visita_tecnica": 60_000, "desplazamiento_local": 20_000, "desplazamiento_fuera_ciudad": 90_000,
               "depreciacion_mensual_equipo": 30_000, "costo_por_pagina": 25}
    ids = [CostosEstandarRepositorio.agregar(clave=k, valor=v).id for k, v in valores.items()]
    yield valores
    for i in ids:
        CostosEstandarRepositorio.eliminar(i)


def _equipo(serie, modelo="MX-611", **extra):
    asegurar_referencias(clientes=771, contratos=772)
    return EquiposRepositorio.agregar(numero_serie=serie, tipo_equipo="multifuncional", tecnologia="laser",
                                      color="No", estado_equipo="instalado", estado_tecnico="bueno",
                                      modelo=modelo, cliente_id=771, contrato_id=772, **extra)


def _consumible(nombre, stock=10, costo=80_000, **extra):
    datos = dict(nombre=nombre, referencia=f"REF-{nombre}", tipo_consumible="toner", color="negro",
                 costo_unitario=costo, stock_disponible=stock, stock_minimo=2, modelos_compatibles="MX611, MX 711")
    datos.update(extra)
    return TiposInsumoRepositorio.agregar(**datos)


def _entregar(equipo, consumible, cantidad=1, fecha=datetime(2044, 3, 10), **extra):
    return EntregasTonerRepositorio.agregar(equipo_id=equipo.id, tipo_insumo_id=consumible.id,
                                            persona_entrega="Almacen", cantidad=cantidad, fecha_entrega=fecha, **extra)


def test_reglas_del_catalogo():
    v = validar_consumible({"tipo_consumible": "Unidad imagen", "color": "N.A", "estado": "activo", "stock_disponible": 0})
    assert (v["tipo_consumible"], v["color"], v["estado"]) == ("unidad_imagen", None, "agotado")
    assert validar_consumible({"estado": "agotado", "stock_disponible": 3})["estado"] == "activo"
    assert validar_consumible({"estado": "descontinuado", "stock_disponible": 3})["estado"] == "descontinuado"
    with pytest.raises(ErrorDeNegocio, match="tipo_consumible"):
        validar_consumible({"tipo_consumible": "cartucho"})
    with pytest.raises(ErrorDeNegocio, match="negativo"):
        validar_consumible({"stock_disponible": -1})
    assert es_compatible("MX611, MX 711", "mx-611")
    assert not es_compatible("MX611, MX 711", "MX-811")
    assert es_compatible(None, "cualquiera") and es_compatible("MX611", None)


def test_codigo_unico_y_estado_por_stock():
    c = _consumible("C-ESTADO", stock=0, codigo="CON-001")
    assert c.estado == "agotado"
    with pytest.raises(ErrorDeNegocio, match="CON-001"):
        _consumible("C-ESTADO-2", codigo="CON-001")
    assert TiposInsumoRepositorio.actualizar(c.id, stock_disponible=5).estado == "activo"
    # Editar con el mismo codigo (el formulario manda todo) no choca consigo mismo.
    assert TiposInsumoRepositorio.actualizar(c.id, codigo="CON-001", marca="Lexmark").marca == "Lexmark"


def test_entrega_descuenta_stock_y_genera_su_costo():
    equipo = _equipo("CONS-EQ-1")
    consumible = _consumible("C-ENTREGA", stock=5)
    primera = _entregar(equipo, consumible, fecha=datetime(2044, 2, 1))
    entrega = _entregar(equipo, consumible, cantidad=2)

    assert (entrega.cliente_id, entrega.contrato_id) == (771, 772)  # salen del equipo
    assert (entrega.serial, entrega.referencia) == ("CONS-EQ-1", "REF-C-ENTREGA")
    assert entrega.fecha_entrega_anterior == primera.fecha_entrega
    assert (entrega.costo_unitario, entrega.costo_total, entrega.periodo) == (80_000, 160_000, "03-2044")
    assert TiposInsumoRepositorio.obtener_por_id(consumible.id).stock_disponible == 2

    costo = _costos_de("entrega_toner", entrega.id)[TipoCosto.TONER]
    assert (costo.valor_total, costo.contrato_id, costo.periodo) == (160_000, 772, "03-2044")

    # Editar la cantidad mueve el stock y el costo; el total se recalcula.
    EntregasTonerRepositorio.actualizar(entrega.id, cantidad=1, costo_total=160_000)
    assert TiposInsumoRepositorio.obtener_por_id(consumible.id).stock_disponible == 3
    assert _costos_de("entrega_toner", entrega.id)[TipoCosto.TONER].valor_total == 80_000

    # Desde Costos no se toca: se corrige en la entrega.
    with pytest.raises(ErrorDeNegocio, match="Entrega de toner"):
        CostosRepositorio.actualizar(costo.id, valor_total=1)
    with pytest.raises(ErrorDeNegocio, match="Entrega de toner"):
        CostosRepositorio.eliminar(costo.id)

    EntregasTonerRepositorio.eliminar(entrega.id)
    assert TiposInsumoRepositorio.obtener_por_id(consumible.id).stock_disponible == 4
    assert _costos_de("entrega_toner", entrega.id) == {}
    with pytest.raises(ErrorDeNegocio, match="descontinuado"):
        TiposInsumoRepositorio.eliminar(consumible.id)  # tiene entregas


def test_entrega_valida_stock_compatibilidad_y_estado():
    equipo = _equipo("CONS-EQ-2")
    with pytest.raises(ErrorDeNegocio, match="stock suficiente"):
        _entregar(equipo, _consumible("C-SIN-STOCK", stock=1), cantidad=2)
    with pytest.raises(ErrorDeNegocio, match="no es compatible"):
        _entregar(_equipo("CONS-EQ-3", modelo="MX-811"), _consumible("C-INCOMPATIBLE"))
    with pytest.raises(ErrorDeNegocio, match="descontinuado"):
        _entregar(equipo, _consumible("C-DESCONTINUADO", estado="descontinuado"))
    # Al quedar en 0 pasa a agotado.
    agotable = _consumible("C-AGOTABLE", stock=1)
    _entregar(equipo, agotable)
    assert TiposInsumoRepositorio.obtener_por_id(agotable.id).estado == "agotado"


def test_costo_promedio_por_referencia_si_el_catalogo_esta_en_cero():
    equipo = _equipo("CONS-EQ-4")
    consumible = _consumible("C-PROMEDIO", stock=10, costo=0)
    _entregar(equipo, consumible, cantidad=1, costo_unitario=70_000, fecha=datetime(2044, 1, 5))
    _entregar(equipo, consumible, cantidad=3, costo_unitario=90_000, fecha=datetime(2044, 1, 20))
    tercera = _entregar(equipo, consumible, cantidad=1, fecha=datetime(2044, 2, 5))
    assert tercera.costo_unitario == 85_000  # (70.000 + 3 x 90.000) / 4


def test_correctivo_toma_costos_estandar_y_los_lleva_a_costos(estandar):
    equipo = _equipo("CONS-EQ-5")
    caso = CorrectivosRepositorio.agregar(equipo_id=equipo.id, fecha_solicitud=datetime(2044, 4, 2, 8),
                                          falla_reportada="Atasco", prioridad="alta", costo_repuestos=45_000,
                                          repuestos_utilizados="Rodillo", tipo_desplazamiento="local")
    assert (caso.costo_mano_obra, caso.costo_desplazamiento) == (60_000, 20_000)
    filas = _costos_de("correctivo", caso.id)
    assert {t: c.valor_total for t, c in filas.items()} == {
        TipoCosto.REPUESTO: 45_000, TipoCosto.MANO_OBRA: 60_000, TipoCosto.DESPLAZAMIENTO: 20_000}
    assert filas[TipoCosto.REPUESTO].descripcion == "Rodillo"
    assert filas[TipoCosto.MANO_OBRA].periodo == "04-2044"

    # Cambia el tipo de desplazamiento sin tocar el costo: se recalcula. Mano de obra en 0: sale su fila.
    CorrectivosRepositorio.actualizar(caso.id, tipo_desplazamiento="fuera_ciudad", costo_desplazamiento=20_000,
                                      costo_mano_obra=0)
    filas = _costos_de("correctivo", caso.id)
    assert filas[TipoCosto.DESPLAZAMIENTO].valor_total == 90_000
    assert TipoCosto.MANO_OBRA not in filas

    CorrectivosRepositorio.eliminar(caso.id)
    assert _costos_de("correctivo", caso.id) == {}


def test_respaldo_estima_depreciacion_por_dias(estandar):
    principal = _equipo("CONS-EQ-6")
    respaldo = EquiposRepositorio.agregar(numero_serie="CONS-RESP-1", tipo_equipo="multifuncional",
                                          tecnologia="laser", color="No", estado_equipo="de_respaldo",
                                          estado_tecnico="bueno", valor_adquisicion=3_600_000, vida_util_meses=36)
    asignacion = EquiposRespaldoRepositorio.agregar(
        cliente_id=771, contrato_id=772, equipo_principal_id=principal.id, equipo_respaldo_id=respaldo.id,
        motivo="Reparacion", tecnico_responsable="Luis", fecha_estimada_retiro=datetime.utcnow() + timedelta(days=15),
    )
    # 3.600.000 / 36 = 100.000 al mes; ~15 dias = 50.000 (14 o 15 dias segun la hora).
    assert asignacion.costo_estimado is True
    assert asignacion.costo_asociado in (46_666.67, 50_000)
    assert _costos_de("equipo_respaldo", asignacion.id)[TipoCosto.EQUIPO_RESPALDO].valor_total == asignacion.costo_asociado

    finalizada = EquiposRespaldoRepositorio.finalizar(asignacion.id)
    assert finalizada.costo_asociado == round(100_000 / 30, 2)  # se uso menos de un dia: minimo 1 dia

    digitada = EquiposRespaldoRepositorio.actualizar(asignacion.id, costo_asociado=120_000)
    assert digitada.costo_estimado is False
    assert _costos_de("equipo_respaldo", asignacion.id)[TipoCosto.EQUIPO_RESPALDO].valor_total == 120_000
    EquiposRespaldoRepositorio.eliminar(asignacion.id)
    assert _costos_de("equipo_respaldo", asignacion.id) == {}


def test_costo_tecnico_unificado_en_indicadores():
    asegurar_referencias(contratos=7701)
    equipo = _equipo("CONS-EQ-7")
    CorrectivosRepositorio.agregar(equipo_id=equipo.id, contrato_id=7701, fecha_solicitud=datetime(2045, 6, 3, 9),
                                   falla_reportada="Ruido", prioridad="media", costo_repuestos=10_000,
                                   costo_mano_obra=5_000, costo_desplazamiento=0)
    CostosRepositorio.agregar(fecha_costo=datetime(2045, 6, 9), periodo="06-2045", cliente_id=771,
                              contrato_id=7701, equipo_id=equipo.id, tipo_costo=TipoCosto.MANO_OBRA,
                              descripcion="Visita extra", responsable="Luis", valor_unitario=40_000)
    costo = next(c for c in indicadores_tecnicos("06-2045")["costo_tecnico_por_contrato"] if c["contrato_id"] == 7701)
    assert costo == {"contrato_id": 7701, "total": 55_000, "correctivos": 15_000, "respaldos": 0, "registrados": 40_000}


def test_rentabilidad_estima_depreciacion_si_no_hay_registrada(estandar):
    asegurar_referencias(clientes=773)
    contrato = ContratosRepositorio.agregar(
        numero_contrato="CONS-REN-1", cliente_id=773, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2046, 1, 1), fecha_fin=None,
        valor_mensual_base=100_000, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0,
    )
    propio = EquiposRepositorio.agregar(numero_serie="CONS-REN-EQ1", tipo_equipo="multifuncional", tecnologia="laser",
                                        color="No", estado_equipo="disponible", estado_tecnico="bueno",
                                        valor_adquisicion=2_400_000, vida_util_meses=48)
    sin_valor = EquiposRepositorio.agregar(numero_serie="CONS-REN-EQ2", tipo_equipo="multifuncional",
                                           tecnologia="laser", color="No", estado_equipo="disponible",
                                           estado_tecnico="bueno")
    for e in (propio, sin_valor):
        ContratoEquipoRepositorio.agregar(contrato_id=contrato.id, equipo_id=e.id, fecha_instalacion=datetime(2046, 1, 2))

    r = calcular_rentabilidad(contrato.id, "02-2046")
    assert r["depreciacion_estimada"] == 80_000  # 50.000 propio + 30.000 estandar
    assert r["costos_por_tipo"] == {"depreciacion": 80_000}
    assert r["costo_por_pagina_estandar"] == 25

    CostosRepositorio.agregar(fecha_costo=datetime(2046, 2, 28), periodo="02-2046", cliente_id=773,
                              contrato_id=contrato.id, equipo_id=propio.id, tipo_costo=TipoCosto.DEPRECIACION,
                              descripcion="Depreciacion contable", responsable="Finanzas", valor_unitario=70_000)
    r = calcular_rentabilidad(contrato.id, "02-2046")
    assert (r["depreciacion_estimada"], r["costo_total"]) == (0, 70_000)


def test_alerta_de_stock_usa_el_catalogo():
    bajo = _consumible("C-ALERTA", stock=1, referencia="TN-ALERTA", stock_minimo=3)
    _consumible("C-ALERTA-DESC", stock=0, stock_minimo=3, estado="descontinuado")
    alertas = {a["referencia_id"]: a for a in _alertas_stock() if a["tipo"] == "stock_bajo"}
    assert bajo.id in alertas and "TN-ALERTA" in alertas[bajo.id]["mensaje"]
    assert alertas[bajo.id]["nivel"] == "advertencia"
    assert not any("C-ALERTA-DESC" in a["mensaje"] for a in alertas.values())


def _login(client, email, rol):
    UsuariosRepositorio.agregar(
        nombre_usuario=email, email=email, rol=rol, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    assert client.post("/auth/login", json={"email": email, "contrasena": "Clave123!"}).status_code == 200


def test_api_consumibles_entregas_y_costos_estandar(client):
    _login(client, "almacen.consumibles@test.com", RolUsuario.LOGISTICA_ALMACEN)
    creado = client.post("/api/tipos_insumo", json={
        "nombre": "Toner API", "referencia": "TN-API", "tipo_consumible": "Toner", "costo_unitario": "50000",
        "stock_disponible": "4", "modelos_compatibles": "MX611",
    })
    assert creado.status_code == 200, creado.text
    consumible = creado.json()["registro"]
    assert (consumible["tipo_consumible"], consumible["estado"]) == ("toner", "activo")

    equipo = _equipo("CONS-EQ-API")
    entrega = client.post("/api/entregas_toner", json={
        "equipo_id": equipo.id, "tipo_insumo_id": consumible["id"], "cantidad": "2",
        "persona_entrega": "Almacen", "fecha_entrega": "2044-05-04", "serial": "no se toma",
    })
    assert entrega.status_code == 200, entrega.text
    registro = entrega.json()["registro"]
    assert (registro["serial"], registro["referencia"], registro["costo_total"]) == ("CONS-EQ-API", "TN-API", 100_000)

    # El formulario de entregas no pide los campos calculados.
    campos = {c["nombre"]: c for c in client.get("/api/configuracion").json()["entregas_toner"]}
    assert campos["serial"]["solo_lectura"] is True and campos["serial"]["requerido"] is False

    costos = client.get("/api/costos?limit=500").json()
    fila = next(c for c in costos["datos"] if c["generado_desde"] == f"Entrega de toner {registro['id']}")
    assert fila["valor_total"] == 100_000
    assert client.put(f"/api/costos/{fila['id']}", json={**fila, "valor_total": 1}).status_code == 400  # se corrige en la entrega

    # Costos estandar: los lee la gerencia (Permisos.PERMISOS_LECTURA) y los edita Subgerencia financiera.
    assert client.post("/api/costos_estandar", json={"clave": "visita_tecnica", "valor": "1"}).status_code == 403
    assert client.get("/api/costos/estandar").status_code == 403
    _login(client, "finanzas.resumen@test.com", RolUsuario.SUBGERENCIA_FINANCIERA)
    resumen = client.get("/api/costos/estandar").json()
    assert {c["clave"] for c in resumen["costos_estandar"]} >= {"visita_tecnica", "costo_por_pagina"}
    toner = next(t for t in resumen["toner_por_referencia"] if t["tipo_insumo_id"] == consumible["id"])
    assert toner["costo_promedio_entregas"] == 50_000


def test_api_costo_automatico_no_se_edita_desde_costos(client):
    _login(client, "finanzas.consumibles@test.com", RolUsuario.SUBGERENCIA_FINANCIERA)
    equipo = _equipo("CONS-EQ-API2")
    consumible = _consumible("C-API-2")
    entrega = _entregar(equipo, consumible)
    costo = _costos_de("entrega_toner", entrega.id)[TipoCosto.TONER]
    respuesta = client.put(f"/api/costos/{costo.id}", json={
        "fecha_costo": "2044-03-10", "periodo": "03-2044", "cliente_id": 771, "contrato_id": 772,
        "equipo_id": equipo.id, "tipo_costo": "toner", "descripcion": "x", "cantidad": 1,
        "valor_unitario": 1, "responsable": "yo",
    })
    assert respuesta.status_code == 400 and "corrigelo" in respuesta.json()["detail"]

    creado = client.post("/api/costos_estandar", json={"clave": "costo_por_pagina", "valor": "30"})
    assert creado.status_code == 200, creado.text
    db = SessionLocal()
    try:
        db.query(CostoEstandar).filter(CostoEstandar.id == creado.json()["registro"]["id"]).delete()
        db.commit()
    finally:
        db.close()
