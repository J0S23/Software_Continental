# Pruebas del paso 22 (Etapa E): alertas faltantes de la seccion 19 / 12.3 y
# permisos de lectura por rol. La base de pruebas es compartida, asi que las
# alertas se calculan con un "hoy" fijo en 2049 y se buscan por sus propias
# referencias, y cada rol entra con su propio TestClient.
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from passlib.context import CryptContext

from app import app
from Modulos.enums import EstadoAprobacion, EstadoFactura, RolUsuario
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Persistencia.EntregasTonerRepositorio import EntregasTonerRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.TiposInsumoRepositorio import TiposInsumoRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio import Alertas
from tests.conftest import asegurar_referencias, asegurar_referencias_de

HOY = datetime(2049, 3, 10)  # el ultimo mes cerrado es 02-2049
_hash = CryptContext(schemes=["bcrypt"]).hash("Clave123!")


def _cliente_con_rol(rol, email):
    if not UsuariosRepositorio.obtener_por_email(email):
        UsuariosRepositorio.agregar(nombre_usuario=email, email=email, rol=rol, estado="Activo",
                                    password_hash=_hash, estado_aprobacion=EstadoAprobacion.APROBADO)
    cliente = TestClient(app)
    respuesta = cliente.post("/auth/login", json={"email": email, "contrasena": "Clave123!"})
    assert respuesta.status_code == 200, respuesta.text
    return cliente, respuesta.json()


def _equipo(serie, **extra):
    return EquiposRepositorio.agregar(numero_serie=serie, tipo_equipo="multifuncional", tecnologia="laser",
                                      color="No", estado_equipo=extra.pop("estado_equipo", "disponible"),
                                      estado_tecnico="bueno", **extra)


def _contrato(numero, inicio=datetime(2049, 1, 1), estado="activo", adicional_bn=0):
    asegurar_referencias(clientes=4901)
    return ContratosRepositorio.agregar(
        numero_contrato=numero, cliente_id=4901, estado_contrato=estado, tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=inicio, fecha_fin=datetime(2049, 12, 31),
        valor_mensual_base=100_000, paginas_bn_incluidas=1_000, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=adicional_bn, valor_pagina_adicional_color=0,
    )


def _por_tipo(alertas, tipo):
    return [a for a in alertas if a["tipo"] == tipo]


# --- Alertas nuevas -----------------------------------------------------

def test_factura_pendiente_y_adicionales_sin_facturar():
    sin_factura = _contrato("ALP-1")
    con_factura = _contrato("ALP-2", adicional_bn=50)
    _contrato("ALP-3", inicio=datetime(2049, 3, 1))           # empieza despues del mes: no alerta
    _contrato("ALP-4", estado="en_aprobacion")                # no esta activo: no alerta

    equipo = _equipo("ALP-EQ-1", contador_inicial_bn=0)
    ContratoEquipoRepositorio.agregar(contrato_id=con_factura.id, equipo_id=equipo.id,
                                      fecha_instalacion=datetime(2049, 1, 2))
    LecturasRepositorio.agregar(equipo_id=equipo.id, contrato_id=con_factura.id, periodo="02-2049",
                                medio_lectura="foto", contador_bn=1_200, responsable_lectura="Ana",
                                fecha_lectura=datetime(2049, 2, 28))
    factura = FacturacionRepositorio.agregar(
        periodo="02-2049", cliente_id=4901, contrato_id=con_factura.id, numero_factura="ALP-F-1",
        fecha_factura=datetime(2049, 2, 28), estado_factura=EstadoFactura.PENDIENTE, valor_mensual_base=100_000,
    )
    # Una factura anulada del contrato sin factura no cuenta.
    FacturacionRepositorio.agregar(
        periodo="02-2049", cliente_id=4901, contrato_id=sin_factura.id, numero_factura="ALP-F-2",
        fecha_factura=datetime(2049, 2, 28), estado_factura=EstadoFactura.ANULADA, valor_mensual_base=100_000,
    )

    alertas = Alertas._alertas_facturacion_pendiente(HOY)
    pendientes = {a["referencia_id"] for a in _por_tipo(alertas, "factura_pendiente_emitir")}
    base = ((2049 - 2000) * 12 + 2) * 100000
    assert base + sin_factura.id in pendientes
    assert base + con_factura.id not in pendientes
    assert not any(a["mensaje"].startswith(("El contrato ALP-3 ", "El contrato ALP-4 ")) for a in alertas)

    # 200 paginas adicionales x 50 = 10.000 que la factura no cobra.
    adicionales = [a for a in _por_tipo(alertas, "paginas_adicionales_sin_facturar") if a["referencia_id"] == factura.id]
    assert len(adicionales) == 1 and "10,000" in adicionales[0]["mensaje"]

    FacturacionRepositorio.actualizar(factura.id, valor_adicionales_bn=10_000)
    alertas = Alertas._alertas_facturacion_pendiente(HOY)
    assert not [a for a in _por_tipo(alertas, "paginas_adicionales_sin_facturar") if a["referencia_id"] == factura.id]


def test_equipo_en_reparacion_prolongada():
    por_historial = _equipo("ALP-REP-1", estado_equipo="en_reparacion")
    HistorialRepositorio.registrar("equipos", por_historial.id, "actualizar", usuario_id=1, campo="estado_equipo",
                                   valor_anterior="instalado", valor_nuevo="en_reparacion")
    por_correctivo = _equipo("ALP-REP-2", estado_equipo="en_reparacion")
    CorrectivosRepositorio.agregar(equipo_id=por_correctivo.id, fecha_solicitud=datetime.utcnow() - timedelta(days=40),
                                   falla_reportada="No enciende", prioridad="alta")
    reciente = _equipo("ALP-REP-3", estado_equipo="en_reparacion")
    CorrectivosRepositorio.agregar(equipo_id=reciente.id, fecha_solicitud=datetime.utcnow() - timedelta(days=3),
                                   falla_reportada="Atasco", prioridad="media")
    _equipo("ALP-REP-4", estado_equipo="en_reparacion")  # sin fecha de inicio: no se inventa

    hoy = datetime.utcnow()
    assert not [a for a in Alertas._alertas_equipos_en_reparacion(hoy) if a["referencia_id"] == por_historial.id]

    alertas = {a["referencia_id"]: a for a in Alertas._alertas_equipos_en_reparacion(hoy + timedelta(days=20))}
    assert alertas[por_historial.id]["nivel"] == "advertencia"
    assert alertas[por_correctivo.id]["nivel"] == "critico"  # 60 dias
    assert reciente.id in alertas  # 23 dias desde su correctivo
    assert not any(a["mensaje"].startswith("El equipo ALP-REP-4 ") for a in alertas.values())


def test_consumo_superior_al_promedio():
    normal, alto = _equipo("ALP-CON-1"), _equipo("ALP-CON-2")
    for equipo, ultimo in ((normal, 1_100), (alto, 2_000)):
        for i, contador in enumerate((0, 1_000, 2_000, 3_000, 3_000 + ultimo)):
            LecturasRepositorio.agregar(equipo_id=equipo.id, periodo=f"{i + 1:02d}-2049", medio_lectura="foto",
                                        contador_bn=contador, responsable_lectura="Ana",
                                        fecha_lectura=datetime(2049, i + 1, 28))
    alertas = {a["mensaje"].split(" consumio")[0]: a for a in Alertas._alertas_consumo_superior()}
    assert f"El equipo {alto.id}" in alertas
    assert "2.0 veces" in alertas[f"El equipo {alto.id}"]["mensaje"]
    assert f"El equipo {normal.id}" not in alertas


def test_toner_bajo_rendimiento_y_respaldo_en_sitio():
    toner = TiposInsumoRepositorio.agregar(nombre="Toner ALP", tipo_consumible="toner", stock_disponible=20)
    equipo = _equipo("ALP-TON-1", rend_orig=10_000, rend_gen=8_000)
    rinde_bien = _equipo("ALP-TON-2", rend_orig=10_000)
    hoy = datetime.utcnow()

    def entregar(eq, contador, dias, motivo=""):
        return EntregasTonerRepositorio.agregar(equipo_id=eq.id, tipo_insumo_id=toner.id, persona_entrega="Almacen",
                                                contador_bn=contador, motivo=motivo,
                                                fecha_entrega=hoy - timedelta(days=dias))

    entregar(equipo, 10_000, 120)
    corta = entregar(equipo, 12_000, 90)               # 2.000 de 8.000 esperadas: 25%
    respaldo = entregar(equipo, 20_000, 10, "respaldo")
    entregar(rinde_bien, 0, 120)
    bien = entregar(rinde_bien, 9_000, 30)

    alertas = Alertas._alertas_toner_consumo(hoy)
    bajos = {a["referencia_id"]: a for a in _por_tipo(alertas, "toner_bajo_rendimiento")}
    assert corta.id in bajos and "25%" in bajos[corta.id]["mensaje"]
    assert bien.id not in bajos and respaldo.id not in bajos  # 8.000 de 8.000
    respaldos = {a["referencia_id"] for a in _por_tipo(alertas, "toner_respaldo_en_sitio")}
    assert respaldo.id in respaldos
    # Pasados 60 dias ya no se avisa.
    despues = Alertas._alertas_toner_consumo(hoy + timedelta(days=90))
    assert respaldo.id not in {a["referencia_id"] for a in _por_tipo(despues, "toner_respaldo_en_sitio")}


def test_alertas_financieras_se_filtran_por_rol():
    tecnico, _ = _cliente_con_rol(RolUsuario.SERVICIO_TECNICO, "tecnico.alertas22@test.com")
    cartera, _ = _cliente_con_rol(RolUsuario.CARTERA, "cartera.alertas22@test.com")
    assert Alertas._tipo_datos_de_alerta("factura_vencida") == "facturacion"
    assert Alertas._tipo_datos_de_alerta("cliente_en_mora") == "cartera"
    assert Alertas._tipo_datos_de_alerta("contrato_con_perdida") == "rentabilidad"
    assert Alertas._tipo_datos_de_alerta("contrato_vencido") is None

    tipos_tecnico = {a["tipo"] for a in tecnico.get("/api/alertas").json()["alertas"]}
    assert not any(Alertas._tipo_datos_de_alerta(t) for t in tipos_tecnico)
    tipos_cartera = {a["tipo"] for a in cartera.get("/api/alertas").json()["alertas"]}
    assert not any(Alertas._tipo_datos_de_alerta(t) == "rentabilidad" for t in tipos_cartera)


# --- Permisos de lectura ------------------------------------------------

def test_lectura_por_rol_en_crud_e_informes():
    tecnico, login = _cliente_con_rol(RolUsuario.SERVICIO_TECNICO, "tecnico.lectura22@test.com")
    assert "equipos" in login["permisos"]["lectura"]
    assert "facturacion" not in login["permisos"]["lectura"]
    assert login["permisos"]["ver_informes"] is False

    for tipo in ("facturacion", "pagos", "cartera", "costos_estandar", "rentabilidad", "usuarios"):
        assert tecnico.get(f"/api/{tipo}").status_code == 403, tipo
    for tipo in ("equipos", "correctivos", "lecturas", "contratos"):
        assert tecnico.get(f"/api/{tipo}").status_code == 200, tipo

    assert tecnico.get("/api/informes/02-2049").status_code == 403
    assert tecnico.get("/api/informes/02-2049/comparativo").status_code == 403
    assert tecnico.get("/api/exportar/facturacion/excel").status_code == 403
    assert tecnico.get("/api/exportar/equipos/excel").status_code == 403  # no exporta

    # Escribir costos (los tecnicos registran costos) implica poder leerlos.
    logistica, _ = _cliente_con_rol(RolUsuario.LOGISTICA_ALMACEN, "logistica.lectura22@test.com")
    assert logistica.get("/api/costos").status_code == 200

    comercial, login_comercial = _cliente_con_rol(RolUsuario.EJECUTIVO_COMERCIAL, "comercial.lectura22@test.com")
    assert comercial.get("/api/facturacion").status_code == 200
    assert comercial.get("/api/pagos").status_code == 403
    assert login_comercial["permisos"]["exportar"] is False

    facturacion, login_fact = _cliente_con_rol(RolUsuario.FACTURACION, "facturacion.lectura22@test.com")
    assert facturacion.get("/api/informes/02-2049").status_code == 200
    assert facturacion.get("/api/costos").status_code == 403
    assert facturacion.get("/api/exportar/facturacion/excel").status_code == 200
    assert facturacion.get("/api/exportar/costos/excel").status_code == 403
    assert login_fact["permisos"]["exportar"] is True

    me = facturacion.get("/auth/me").json()
    assert me["permisos"] == login_fact["permisos"]


def test_historial_y_adjuntos_respetan_lectura():
    contrato = _contrato("ALP-HIS-1")
    consulta, _ = _cliente_con_rol(RolUsuario.CONSULTA_LIMITADA, "consulta.historial22@test.com")
    gerencia, _ = _cliente_con_rol(RolUsuario.GERENCIA, "gerencia.historial22@test.com")
    tecnico, _ = _cliente_con_rol(RolUsuario.SERVICIO_TECNICO, "tecnico.historial22@test.com")

    assert consulta.get(f"/api/historial/contratos/{contrato.id}").status_code == 403
    assert gerencia.get(f"/api/historial/contratos/{contrato.id}").status_code == 200
    assert tecnico.get("/api/historial/facturacion/1").status_code == 403

    assert tecnico.get("/api/adjuntos", params={"tipo_entidad": "facturacion", "entidad_id": 1}).status_code == 403
    assert tecnico.get("/api/adjuntos", params={"tipo_entidad": "contratos", "entidad_id": contrato.id}).status_code == 200
    archivo = {"archivo": ("nota.pdf", b"%PDF-1.4", "application/pdf")}
    subida = tecnico.post("/api/adjuntos", data={"tipo_entidad": "contratos", "entidad_id": contrato.id}, files=archivo)
    assert subida.status_code == 403  # el tecnico no edita contratos
    subida = tecnico.post("/api/adjuntos", data={"tipo_entidad": "equipos", "entidad_id": 1}, files=archivo)
    assert subida.status_code == 200, subida.text


# --- Aprobacion de contratos --------------------------------------------

def _datos_contrato(numero, estado):
    return {
        "numero_contrato": numero, "cliente_id": 4901, "estado_contrato": estado,
        "tipo_contrato": "outsourcing", "forma_legalizacion": "orden_de_compra",
        "fecha_inicio": "2049-01-01", "fecha_fin": "2049-06-30", "valor_mensual_base": 500000,
        "paginas_bn_incluidas": 1000, "paginas_color_incluidas": 0,
        "valor_pagina_adicional_bn": 30, "valor_pagina_adicional_color": 0,
        "dia_maximo_pago": 10, "tiempo_respuesta_horas": 4,
    }


def test_aprobacion_de_contratos():
    comercial, login = _cliente_con_rol(RolUsuario.EJECUTIVO_COMERCIAL, "comercial.aprobar22@test.com")
    assert login["permisos"]["aprobar_contratos"] is False

    assert comercial.post("/api/contratos", json=_datos_contrato("ALP-APR-1", "activo")).status_code == 403
    creado = comercial.post("/api/contratos", json=_datos_contrato("ALP-APR-2", "en_aprobacion"))
    assert creado.status_code == 200, creado.text
    contrato_id = creado.json()["registro"]["id"]
    assert comercial.put(f"/api/contratos/{contrato_id}",
                         json=_datos_contrato("ALP-APR-2", "activo")).status_code == 403
    assert comercial.post(f"/api/contratos/{contrato_id}/aprobar").status_code == 403

    gerencia, login_g = _cliente_con_rol(RolUsuario.GERENCIA, "gerencia.aprobar22@test.com")
    assert login_g["permisos"]["aprobar_contratos"] is True
    aprobado = gerencia.post(f"/api/contratos/{contrato_id}/aprobar")
    assert aprobado.status_code == 200, aprobado.text
    contrato = ContratosRepositorio.obtener_por_id(contrato_id)
    assert contrato.estado_contrato == "activo" and contrato.fecha_aprobacion is not None
    assert gerencia.post(f"/api/contratos/{contrato_id}/aprobar").status_code == 400  # ya esta activo
    assert gerencia.post("/api/contratos/99999999/aprobar").status_code == 404

    historial = gerencia.get(f"/api/historial/contratos/{contrato_id}").json()["historial"]
    assert any(h.get("campo") == "estado_contrato" and h.get("valor_nuevo") == "activo" for h in historial)

    # Editar un contrato ya activo (sin cambiar el estado) no es aprobar: el comercial puede.
    editado = comercial.put(f"/api/contratos/{contrato_id}",
                            json={**_datos_contrato("ALP-APR-2", "activo"), "dia_maximo_pago": 15})
    assert editado.status_code == 200, editado.text
