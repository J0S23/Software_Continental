# Seguridad: cada prueba reproduce un ataque que antes funcionaba. La lista de
# fallos y arreglos esta en el documento "fallos de seguridad encontrados y corregidos".
import io
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

import seguridad
from app import app
from base_de_datos import SesionLocal
from errores import ErrorDeNegocio
from Modulos.enums import EstadoAprobacion, EstadoFactura, RolUsuario
from Modulos.IntentosAcceso import IntentoAcceso
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from routers.auth import NOMBRE_COOKIE_SESION, serializador_sesion
from Servicio import Alertas, reglas_usuarios
from tests.conftest import asegurar_referencias

CLAVE = "Clave123!"
HASH = reglas_usuarios.hash_contrasena(CLAVE)
RAIZ = Path(__file__).resolve().parent.parent
FECHA = datetime(2026, 1, 1)


def _cuenta(nombre, rol=RolUsuario.CARTERA, **extra):
    email = f"seg.{nombre}@test.com"
    datos = {"estado": "Activo", "estado_aprobacion": EstadoAprobacion.APROBADO, "password_hash": HASH, **extra}
    usuario = UsuariosRepositorio.obtener_por_email(email)
    if usuario is None:
        usuario = UsuariosRepositorio.agregar(nombre_usuario=email, email=email, rol=rol, **datos)
    return usuario


def _entrar(email, clave=CLAVE):
    api = TestClient(app)
    return api, api.post("/auth/login", json={"email": email, "contrasena": clave})


def _sesion(nombre, rol=RolUsuario.CARTERA):
    api, respuesta = _entrar(_cuenta(nombre, rol).email)
    assert respuesta.status_code == 200, respuesta.text
    return api


@pytest.fixture
def admin():
    return _sesion("admin", RolUsuario.ADMINISTRADOR_GENERAL)


# ------------------------------- sesiones -------------------------------

def test_cuenta_inactiva_no_entra():
    _, respuesta = _entrar(_cuenta("inactiva", estado="Inactivo").email)
    assert respuesta.status_code == 403 and "desactivada" in respuesta.json()["detail"]


@pytest.mark.parametrize("cambio", [
    {"estado": "Inactivo"}, {"estado_aprobacion": EstadoAprobacion.RECHAZADO},
    {"estado_aprobacion": EstadoAprobacion.PENDIENTE},
])
def test_quitar_el_acceso_corta_la_sesion_abierta(cambio):
    usuario = _cuenta(f"corte{list(cambio.values())[0]}".replace(".", "").lower())
    api, _ = _entrar(usuario.email)
    assert api.get("/api/pagos").status_code == 200
    UsuariosRepositorio.actualizar(usuario.id, **cambio)
    assert api.get("/api/pagos").status_code == 401


def test_cerrar_sesion_invalida_las_copias_de_la_cookie():
    api = _sesion("copia")
    copia = TestClient(app, cookies={NOMBRE_COOKIE_SESION: api.cookies[NOMBRE_COOKIE_SESION]})
    assert copia.get("/auth/me").status_code == 200
    api.post("/auth/logout")
    assert copia.get("/auth/me").status_code == 401


@pytest.mark.parametrize("token", [
    "basura", "", "a.b.c", serializador_sesion.dumps({"usuario_id": 1}), serializador_sesion.dumps([1]),
    serializador_sesion.dumps({"usuario_id": 10**6, "v": 0}),
])
def test_cookie_alterada_o_con_formato_viejo_se_rechaza(token):
    api = TestClient(app, cookies={NOMBRE_COOKIE_SESION: token})
    assert api.get("/auth/me").status_code == 401


def test_cookie_httponly_y_secure_solo_con_https():
    email = _cuenta("cookie").email
    datos = {"email": email, "contrasena": CLAVE}
    normal = TestClient(app).post("/auth/login", json=datos).headers["set-cookie"].lower()
    segura = TestClient(app, base_url="https://testserver").post("/auth/login", json=datos)
    assert "httponly" in normal and "samesite=lax" in normal and "secure" not in normal
    assert "secure" in segura.headers["set-cookie"].lower()
    assert "strict-transport-security" in segura.headers


# ------------------------------ contraseñas ------------------------------

def test_cambiar_contrasena_cierra_las_demas_sesiones():
    usuario = _cuenta("cambio")
    aqui, _ = _entrar(usuario.email)
    otro, _ = _entrar(usuario.email)
    mal = aqui.post("/auth/contrasena", json={"actual": "Otra123!", "nueva": "Nueva123!"})
    assert mal.status_code == 400
    assert aqui.post("/auth/contrasena", json={"actual": CLAVE, "nueva": "corta"}).status_code == 422
    assert aqui.post("/auth/contrasena", json={"actual": CLAVE, "nueva": CLAVE}).status_code == 400
    assert aqui.post("/auth/contrasena", json={"actual": CLAVE, "nueva": "Nueva123!"}).status_code == 200
    assert aqui.get("/auth/me").status_code == 200 and otro.get("/auth/me").status_code == 401
    assert _entrar(usuario.email)[1].status_code == 401
    assert _entrar(usuario.email, "Nueva123!")[1].status_code == 200


def test_clave_temporal_obliga_a_cambiarla(admin):
    usuario = _cuenta("temporal")
    abierta, _ = _entrar(usuario.email)
    respuesta = admin.post(f"/auth/{usuario.id}/restablecer")
    temporal = respuesta.json()["contrasena_temporal"]
    assert reglas_usuarios.errores_contrasena(temporal) == []
    assert respuesta.headers["cache-control"] == "no-store"
    assert abierta.get("/auth/me").status_code == 401

    api, entrada = _entrar(usuario.email, temporal)
    assert entrada.json()["debe_cambiar_contrasena"] is True
    assert api.get("/auth/me").status_code == 200
    assert api.get("/api/pagos").status_code == 403          # nada mas hasta cambiarla
    assert api.post("/auth/contrasena", json={"actual": temporal, "nueva": "Propia123!"}).status_code == 200
    assert api.get("/api/pagos").status_code == 200
    acciones = {h.accion for h in HistorialRepositorio.obtener_por_entidad("usuarios", usuario.id)}
    assert {"restablecer_contrasena", "cambiar_contrasena"} <= acciones


@pytest.mark.parametrize("clave", ["a\x00b", "x" * 100, "ñ" * 60, ""])
def test_contrasena_rara_no_tumba_el_login(clave):
    assert _entrar(_cuenta("rara").email, clave)[1].status_code == 401


def test_contrasena_gigante_se_rechaza_sin_calcularla():
    assert _entrar(_cuenta("rara").email, "x" * 5000)[1].status_code == 422
    assert reglas_usuarios.errores_contrasena("Aa1!" + "x" * 80) == ["maximo 72 caracteres"]


def test_un_correo_que_no_existe_gasta_el_mismo_calculo(monkeypatch):
    llamadas = []
    original = reglas_usuarios.contexto_password.verify
    monkeypatch.setattr(type(reglas_usuarios.contexto_password), "verify",
                        lambda self, *a, **k: llamadas.append(1) or original(*a, **k))
    _entrar(_cuenta("tiempo").email, "Mala123!")
    _entrar("no.existe@test.com", "Mala123!")
    assert len(llamadas) == 2


def test_bloqueo_por_correo_e_ip_y_por_correo():
    from Servicio import bloqueo_acceso as bloqueo
    for _ in range(bloqueo.MAX_FALLOS_CORREO_IP):
        assert bloqueo.minutos_bloqueado("v@test.com", "1.1.1.1") == 0
        bloqueo.registrar_fallo("v@test.com", "1.1.1.1")
    assert bloqueo.minutos_bloqueado("v@test.com", "1.1.1.1") == 15
    assert bloqueo.minutos_bloqueado("v@test.com", "2.2.2.2") == 0   # el dueño entra desde otro lado
    for i in range(bloqueo.MAX_FALLOS_CORREO):
        bloqueo.registrar_fallo("v@test.com", f"3.3.3.{i}")          # cambiar de IP no evita el bloqueo
    assert bloqueo.minutos_bloqueado("v@test.com", "9.9.9.9") == 15
    bloqueo.limpiar("v@test.com", "9.9.9.9")
    assert bloqueo.minutos_bloqueado("v@test.com", "9.9.9.9") == 0


def test_bloqueo_vence_y_no_acumula_fallos_viejos():
    from Servicio import bloqueo_acceso as bloqueo
    for _ in range(4):
        bloqueo.registrar_fallo("viejo@test.com", "1.1.1.1")
    with SesionLocal() as db:
        db.query(IntentoAcceso).update({IntentoAcceso.ultimo: datetime.utcnow() - timedelta(minutes=16)})
        db.commit()
    bloqueo.registrar_fallo("viejo@test.com", "1.1.1.1")
    assert bloqueo.minutos_bloqueado("viejo@test.com", "1.1.1.1") == 0


def test_login_bloquea_aunque_despues_la_clave_sea_correcta():
    email = _cuenta("fuerza").email
    codigos = [_entrar(email, "Mala123!")[1].status_code for _ in range(5)]
    assert codigos == [401] * 5
    assert _entrar(email.upper())[1].status_code == 429


# -------------------------- registro y cuentas --------------------------

def _registrar(email, rol="Cartera", clave=CLAVE):
    return TestClient(app).post("/auth/registro", json={"email": email, "contrasena": clave, "rol": rol})


def test_registro_tiene_limite():
    codigos = [_registrar(f"seg.lote{i}@test.com").status_code for i in range(6)]
    assert codigos == [200] * 5 + [429]


def test_registro_no_acepta_pedir_administrador():
    respuesta = _registrar("seg.quiere.admin@test.com", "Administrador general")
    assert respuesta.status_code == 422 and "no se puede solicitar" in respuesta.json()["detail"]


def test_mismo_correo_con_mayusculas_es_la_misma_cuenta():
    usuario = _cuenta("mayusculas")
    assert _registrar("SEG.Mayusculas@test.com", clave="Robada123!").status_code == 200
    cuentas = [u for u in UsuariosRepositorio.obtener_todos() if (u.email or "").lower() == usuario.email]
    assert len(cuentas) == 1 and _entrar("SEG.MAYUSCULAS@test.com")[1].status_code == 200


def test_error_de_validacion_es_legible_y_no_repite_la_contrasena():
    respuesta = _registrar("seg.debil@test.com", clave="secretito")
    detalle = respuesta.json()["detail"]
    assert respuesta.status_code == 422 and detalle.startswith("La contraseña debe tener")
    assert "secretito" not in respuesta.text


def test_administrar_cuentas_es_solo_del_administrador(admin):
    usuario = _cuenta("gestionada")
    ajeno = _sesion("ajeno", RolUsuario.GERENCIA)
    for metodo, ruta, cuerpo in (
        ("GET", "/auth/usuarios", None), ("GET", "/auth/pendientes", None),
        ("POST", f"/auth/{usuario.id}/aprobar", {"rol": "Gerencia"}), ("POST", f"/auth/{usuario.id}/rechazar", None),
        ("POST", f"/auth/{usuario.id}/estado", {"activo": False}), ("POST", f"/auth/{usuario.id}/restablecer", None),
    ):
        assert ajeno.request(metodo, ruta, json=cuerpo).status_code == 403, ruta
        assert TestClient(app).request(metodo, ruta, json=cuerpo).status_code == 401, ruta

    abierta, _ = _entrar(usuario.email)
    assert admin.post(f"/auth/{usuario.id}/estado", json={"activo": False}).status_code == 200
    assert abierta.get("/auth/me").status_code == 401
    assert admin.post(f"/auth/{usuario.id}/estado", json={"activo": True}).status_code == 200
    admin.post(f"/auth/{usuario.id}/aprobar", json={"rol": "Facturación"})
    cambios = [(h.accion, h.campo, h.valor_nuevo) for h in HistorialRepositorio.obtener_por_entidad("usuarios", usuario.id)]
    assert ("actualizar", "estado", "Inactivo") in cambios and ("aprobar", "rol", "Facturación") in cambios
    assert "password_hash" not in admin.get("/auth/usuarios").text


def test_no_se_puede_dejar_el_sistema_sin_administrador():
    admins = [u for u in UsuariosRepositorio.obtener_todos()
              if u.rol == RolUsuario.ADMINISTRADOR_GENERAL and u.activo]
    unico = _cuenta("unico", RolUsuario.ADMINISTRADOR_GENERAL)
    otros = [u for u in admins if u.id != unico.id]
    try:
        for u in otros:
            UsuariosRepositorio.actualizar(u.id, estado="Inactivo")
        for cambio in ({"rol": RolUsuario.CARTERA}, {"estado": "Inactivo"},
                       {"estado_aprobacion": EstadoAprobacion.RECHAZADO}):
            with pytest.raises(ErrorDeNegocio):
                UsuariosRepositorio.actualizar(unico.id, **cambio)
        with pytest.raises(ErrorDeNegocio):
            UsuariosRepositorio.eliminar(unico.id)
    finally:
        for u in otros:
            UsuariosRepositorio.actualizar(u.id, estado="Activo")


# --------------------------- peticiones HTTP ---------------------------

def test_cabeceras_de_seguridad_en_todas_las_respuestas(admin):
    for respuesta in (admin.get("/"), admin.get("/api/clientes"), admin.get("/no-existe"), TestClient(app).get("/api/pagos")):
        assert {k.lower() for k in seguridad.CABECERAS} <= respuesta.headers.keys()
        assert "script-src" not in respuesta.headers["content-security-policy"]  # vale default-src 'self'
        assert "unsafe" not in respuesta.headers["content-security-policy"]
    assert admin.get("/api/clientes").headers["cache-control"] == "no-store"


def test_la_pagina_no_carga_nada_de_afuera():
    html = (RAIZ / "templates" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'(src|href)="(https?:)?//', html)
    assert not re.search(r'\son\w+="|\sstyle="|<script>', html)


@pytest.mark.parametrize("cabeceras, codigo", [
    ({"Origin": "https://malo.com"}, 403), ({"Origin": "null"}, 403), ({"Sec-Fetch-Site": "cross-site"}, 403),
    ({"Origin": "http://testserver.malo.com"}, 403), ({"Origin": "http://testserver"}, 401), ({}, 401),
])
def test_escrituras_desde_otro_sitio_se_rechazan(cabeceras, codigo):
    datos = {"email": "no.existe@test.com", "contrasena": "x"}
    assert TestClient(app).post("/auth/login", json=datos, headers=cabeceras).status_code == codigo


def test_cuerpo_demasiado_grande_se_rechaza(admin):
    assert admin.post("/api/clientes", content=b"x" * (seguridad.LIMITE_CUERPO + 1)).status_code == 413

    def por_partes():  # sin Content-Length
        for _ in range(20):
            yield b"x" * 100_000
    assert admin.post("/api/clientes", content=por_partes()).status_code == 413


def test_documentacion_y_configuracion_no_son_publicas():
    anonimo = TestClient(app)
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        assert anonimo.get(ruta).status_code == 404
    for ruta in ("/api/tipos", "/api/configuracion"):
        assert anonimo.get(ruta).status_code == 401


def test_toda_ruta_de_la_api_exige_sesion():
    """Recorre las rutas registradas: una nueva sin proteger hace fallar esta prueba."""
    from fastapi.routing import APIRoute
    publicas = {"/", "/health", "/auth/login", "/auth/registro", "/auth/logout"}

    def rutas(contenedor):
        for ruta in contenedor.routes:
            if isinstance(ruta, APIRoute):
                yield ruta
            elif getattr(ruta, "original_router", None) is not None:  # routers incluidos en FastAPI nuevo
                yield from rutas(ruta.original_router)

    encontradas = [r for r in rutas(app)]
    assert len(encontradas) > 60
    anonimo = TestClient(app, raise_server_exceptions=False)
    abiertas = []
    for ruta in encontradas:
        if ruta.path in publicas:
            continue
        url = re.sub(r"\{periodo\}", "01-2026", ruta.path)
        url = re.sub(r"\{tipo\}", "clientes", url)
        url = re.sub(r"\{\w+\}", "1", url)
        for metodo in ruta.methods - {"HEAD", "OPTIONS"}:
            if anonimo.request(metodo, url).status_code not in (401, 422):
                abiertas.append((metodo, ruta.path))
            elif anonimo.request(metodo, url).status_code == 422:
                assert any("get_current_user" in str(d.call) or "administrador" in str(d.call) or "sesion" in str(d.call)
                           for d in ruta.dependant.dependencies), ruta.path
    assert abiertas == []


@pytest.mark.parametrize("variables, falla", [
    ({"CONTINENTAL_SECRET_KEY": "corta"}, True), ({"CONTINENTAL_CORS_ORIGENS": "*"}, True),
    ({"CONTINENTAL_ENTORNO": "prod"}, True), ({"CONTINENTAL_ENTORNO": "produccion", "CONTINENTAL_DOCS": "1"}, False),
])
def test_configuracion_insegura_no_arranca(variables, falla):
    entorno = {**os.environ, "CONTINENTAL_SECRET_KEY": "x" * 40, **variables}
    codigo = "import configuracion as c; assert not c.MOSTRAR_DOCS; print(c.PRODUCCION)"
    salida = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, env=entorno, capture_output=True, text=True)
    assert (salida.returncode != 0) is falla, salida.stderr
    if not falla:
        assert "True" in salida.stdout


# ------------------------------- entradas -------------------------------

CLIENTE = {"nombre": "Seg", "cliente_id": "SEG", "tipo_cliente": "otro", "estado_cliente": "activo",
           "condicion_pago": "Contado", "estado_cartera_cliente": "Al dia"}


@pytest.mark.parametrize("cuerpo", [b"[1,2]", b"{mal", b"null", b'"x"', b"\xff\xfe", b"[" * 100_000])
def test_json_invalido_da_400(admin, cuerpo):
    assert admin.post("/api/clientes", content=cuerpo).status_code == 400


@pytest.mark.parametrize("campo, valor", [
    ("nombre", "a\x00b"), ("nombre", {"a": 1}), ("nombre", ["x"]), ("nombre", "x" * 5001),
    ("cupo_credito", "nan"), ("cupo_credito", "inf"), ("cupo_credito", "-Infinity"), ("cupo_credito", 1e13),
    ("cupo_credito", 10**400), ("tipo_cliente", ["otro"]),
])
def test_valores_raros_dan_400(admin, campo, valor):
    assert admin.post("/api/clientes", json={**CLIENTE, campo: valor}).status_code == 400


def _factura(numero, total=1000):
    asegurar_referencias(clientes=9901, contratos=9901)
    return FacturacionRepositorio.agregar(periodo="01-2070", cliente_id=9901, contrato_id=9901, numero_factura=numero,
                                          fecha_factura=FECHA, estado_factura=EstadoFactura.PENDIENTE, valor_mensual_base=total)


def test_pago_nan_no_se_guarda(admin):
    factura = _factura("SEG-NAN")
    for valor in ("nan", "NaN", "inf"):
        respuesta = admin.post("/api/pagos", json={"factura_id": factura.id, "fecha_pago": "2026-01-01", "valor": valor})
        assert respuesta.status_code == 400
    with pytest.raises(ErrorDeNegocio):
        PagosRepositorio.agregar(factura.id, float("nan"))
    assert PagosRepositorio.obtener_por_factura(factura.id) == []
    assert admin.get("/api/pagos").status_code == 200


def test_ids_enteros_y_en_rango(admin):
    assert admin.post("/api/pagos", json={"factura_id": 1.5, "fecha_pago": "2026-01-01", "valor": 1}).status_code == 400
    for ruta in ("/api/historial/clientes/99999999999999999999", "/api/contratos-detalle/99999999999999999999"):
        assert admin.get(ruta).status_code in (200, 400, 404)
    assert admin.delete("/api/clientes/99999999999").status_code in (400, 404)


@pytest.mark.parametrize("ruta", [
    "/api/clientes?limit=0", "/api/clientes?limit=1000000", "/api/clientes?skip=-1",
    "/api/dashboard/01-2026/serie-financiera?meses=3000", "/api/dashboard/01-2026/cartera-por-edad?meses=0",
    "/api/rentabilidad-calculada/01-2026?margen_minimo=nan",
])
def test_parametros_con_tope(admin, ruta):
    assert admin.get(ruta).status_code == 422


@pytest.mark.parametrize("periodo", ["00-2026", "13-13", "１２-2026", "01-99999", " 1-2026", "x", "01-2026-1"])
def test_periodo_invalido_no_es_error_interno(admin, periodo):
    assert admin.get(f"/api/informes/{periodo}").status_code == 400


def test_inyeccion_sql_es_solo_texto(admin):
    malo = "x'; DROP TABLE usuarios; --"
    registro = admin.post("/api/clientes", json={**CLIENTE, "nombre": malo}).json()["registro"]
    assert registro["nombre"] == malo
    assert admin.get(f"/api/historial/{malo}/1").status_code < 500
    assert UsuariosRepositorio.obtener_todos()


# ------------------------------- permisos -------------------------------

def _datos_contrato(numero, estado):
    asegurar_referencias(clientes=9901)
    return {"numero_contrato": numero, "cliente_id": 9901, "estado_contrato": estado, "tipo_contrato": "renta_mensual",
            "forma_legalizacion": "contrato_firmado", "fecha_inicio": "2026-01-01", "valor_mensual_base": 1,
            "paginas_bn_incluidas": 0, "paginas_color_incluidas": 0, "valor_pagina_adicional_bn": 0,
            "valor_pagina_adicional_color": 0}


def _excel(*filas):
    libro = Workbook()
    for fila in filas:
        libro.active.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _importar(api, tipo, contenido):
    return api.post(f"/api/importar/{tipo}", files={"archivo": ("datos.xlsx", contenido)})


def test_ejecutivo_no_puede_activar_contratos_por_ningun_camino():
    api = _sesion("ejecutivo", RolUsuario.EJECUTIVO_COMERCIAL)
    assert api.post("/api/contratos", json=_datos_contrato("SEG-C1", "activo")).status_code == 403
    for estado in ("suspendido", "vencido", "cancelado", "prospecto", "en_aprobacion"):
        creado = api.post("/api/contratos", json=_datos_contrato(f"SEG-{estado}", estado)).json()["registro"]
        respuesta = api.put(f"/api/contratos/{creado['id']}", json=_datos_contrato(f"SEG-{estado}", "activo"))
        assert respuesta.status_code == 403, estado

    datos = _datos_contrato("SEG-XLS", "activo")
    importado = _importar(api, "contratos", _excel(list(datos), list(datos.values()))).json()
    assert importado["creados"] == 0 and "aprobar" in importado["errores"][0]["error"]
    assert not [c for c in ContratosRepositorio.obtener_todos() if c.numero_contrato == "SEG-XLS"]


def test_alertas_solo_se_tocan_si_se_pueden_ver(monkeypatch):
    alertas = [Alertas._alerta("factura_vencida", "critico", "La factura X debe 5.000", 990001),
               Alertas._alerta("equipo_sin_uso", "info", "Equipo libre", 990002)]
    monkeypatch.setattr(Alertas, "_alertas_facturacion", lambda hoy: alertas)
    consulta = _sesion("consulta", RolUsuario.CONSULTA_LIMITADA)
    cartera = _sesion("cartera.alertas")

    def marcar(api, tipo, referencia, **cambio):
        return api.post("/api/alertas/estado", json={"tipo": tipo, "referencia_id": referencia, **cambio})

    assert marcar(consulta, "factura_vencida", 990001, leida=True).status_code == 404
    assert marcar(consulta, "equipo_sin_uso", 990002, descartada=True).status_code == 403
    assert marcar(consulta, "equipo_sin_uso", 990002, leida=True).status_code == 200
    assert marcar(cartera, "inventada", 1, guardada=True).status_code == 404

    guardada = marcar(cartera, "factura_vencida", 990001, guardada=True, mensaje="<b>falso</b>").json()["estado"]
    assert guardada["mensaje"] == "La factura X debe 5.000"      # el del sistema, no el del navegador
    assert "5.000" in cartera.get("/api/alertas/guardadas").text
    assert "5.000" not in consulta.get("/api/alertas/guardadas").text
    monkeypatch.undo()
    assert marcar(cartera, "factura_vencida", 990001, guardada=False).status_code == 200  # ya resuelta


# ------------------------- archivos, PDF y Excel -------------------------

def _subir(api, nombre, contenido, entidad=None, tipo="application/pdf"):
    if entidad is None:
        asegurar_referencias(clientes=9901)
        entidad = 9901
    return api.post("/api/adjuntos", data={"tipo_entidad": "clientes", "entidad_id": entidad},
                    files={"archivo": (nombre, contenido, tipo)})


def test_adjunto_debe_ser_lo_que_dice_ser(admin):
    assert _subir(admin, "a.pdf", b"<script>alert(1)</script>").status_code == 400
    assert _subir(admin, "a.png", b"%PDF-1.4").status_code == 400
    assert _subir(admin, "a.html", b"<html>").status_code == 400
    assert _subir(admin, "a.pdf.exe", b"%PDF-1.4").status_code == 400
    assert _subir(admin, "a.pdf", b"%PDF-1.4", entidad=987654).status_code == 404
    assert _subir(admin, "a.pdf", b"%PDF-" + b"x" * (10 * 1024 * 1024)).status_code == 400

    subido = _subir(admin, "..\\..\\carpeta/acta firmada.pdf", b"%PDF-1.4 hola", tipo="text/html")
    adjunto = subido.json()["adjunto"]
    try:
        assert subido.status_code == 200 and adjunto["nombre_original"] == "acta firmada.pdf"
        descarga = admin.get(adjunto["url_descarga"])
        assert descarga.headers["content-type"] == "application/pdf" and descarga.content == b"%PDF-1.4 hola"
        assert descarga.headers["content-disposition"].startswith("attachment")
        tecnico = _sesion("tecnico", RolUsuario.SERVICIO_TECNICO)
        assert tecnico.delete(f"/api/adjuntos/{adjunto['id']}").status_code == 403
    finally:
        assert admin.delete(f"/api/adjuntos/{adjunto['id']}").status_code == 200


def _acta(api, serie, **extra):
    asegurar_referencias(clientes=9901)
    contrato = ContratosRepositorio.agregar(
        numero_contrato=f"SEG-{serie}", cliente_id=9901, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=FECHA,
    )
    equipo = EquiposRepositorio.agregar(numero_serie=serie, tipo_equipo="multifuncional", tecnologia="laser", color="No",
                                        estado_equipo="disponible", estado_tecnico="bueno")
    respuesta = api.post("/api/actas", json={
        "tipo_acta": "instalacion", "contrato_id": contrato.id, "equipo_id": equipo.id, "fecha_acta": "2026-01-01T10:00",
        "tecnico_responsable": "Luis", "persona_cliente": "Ana", "contador_bn": 0, **extra,
    })
    assert respuesta.status_code == 200, respuesta.text
    return api.get(f"/api/actas/{respuesta.json()['registro']['id']}/pdf")


def test_pdf_de_acta_no_abre_direcciones_ni_archivos(admin, monkeypatch):
    from reportlab.lib import utils
    abiertos = []
    monkeypatch.setattr(utils, "open_for_read", lambda nombre, *a, **k: abiertos.append(nombre))
    pdf = _acta(admin, "SEG-PDF-1", observaciones='<img src="http://127.0.0.1:9/robo"/> <img src="file:///etc/passwd"/> a < b & c')
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert abiertos == []


def test_reportlab_no_visita_urls_aunque_un_texto_se_quede_sin_escapar():
    import http.server
    import threading
    from reportlab.lib.utils import open_for_read
    visitas = []

    class Servidor(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            visitas.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    servidor = http.server.HTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        with pytest.raises(Exception):
            open_for_read(f"http://127.0.0.1:{servidor.server_port}/robo")
    finally:
        servidor.shutdown()
    assert visitas == []


def test_numero_de_acta_no_altera_la_cabecera(admin):
    pdf = _acta(admin, "SEG-PDF-2", numero_acta='A"; filename="x.exe\r\nX-Malo: 1 ñ')
    assert pdf.status_code == 200 and "x-malo" not in pdf.headers
    assert re.fullmatch(r'attachment; filename="[A-Za-z0-9_-]+\.pdf"', pdf.headers["content-disposition"])


def test_excel_exportado_no_lleva_formulas(admin):
    formula = '=HYPERLINK("http://malo.com","ver")'
    admin.post("/api/clientes", json={**CLIENTE, "nombre": formula, "telefono": "+57 300", "ciudad": "Ca\x0bli"})
    hoja = load_workbook(io.BytesIO(admin.get("/api/exportar/clientes/excel").content)).active
    celdas = [c for fila in hoja for c in fila]
    assert not [c for c in celdas if c.data_type == "f"]
    assert {formula, "+57 300", "Cali"} <= {c.value for c in celdas}     # el dato no cambia


def test_importacion_no_muestra_errores_internos(admin):
    respuesta = _importar(admin, "repuestos", _excel(["nombre", "precio"], ["SEG-R", 1], ["SEG-R", 1], ["SEG-Y", "nan"], ["SEG-Z", 10**30]))
    assert respuesta.json()["creados"] == 1 and len(respuesta.json()["errores"]) == 3
    assert not re.search("INSERT|sqlite|psycopg|sqlalche|Traceback", respuesta.text)
    assert _importar(admin, "clientes", b"no es un excel").status_code == 400


def test_excel_bomba_se_rechaza_sin_abrirlo(admin):
    bomba = io.BytesIO()
    with zipfile.ZipFile(bomba, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (61 * 1024 * 1024))
    assert len(bomba.getvalue()) < 100_000
    respuesta = _importar(admin, "clientes", bomba.getvalue())
    assert respuesta.status_code == 400 and "demasiado grande" in respuesta.json()["detail"]
    muchas = _importar(admin, "clientes", _excel(["nombre"], *[["x"]] * 5001))
    assert muchas.status_code == 400 and "filas" in muchas.json()["detail"]


def test_importacion_lee_todas_las_filas_aunque_el_excel_declare_menos(admin):
    import io
    import zipfile
    from openpyxl import Workbook
    from routers.importacion import _leer_filas
    libro = Workbook()
    for fila in (["nombre"], ["a"], ["b"], ["c"]):
        libro.active.append(fila)
    original, alterado = io.BytesIO(), io.BytesIO()
    libro.save(original)
    with zipfile.ZipFile(original) as entrada, zipfile.ZipFile(alterado, "w") as salida:
        for parte in entrada.infolist():
            datos = entrada.read(parte)
            if parte.filename.endswith("sheet1.xml"):
                assert b'ref="A1:A4"' in datos
                datos = datos.replace(b'ref="A1:A4"', b'ref="A1:A2"')
            salida.writestr(parte, datos)
    assert [f[0] for f in _leer_filas(alterado.getvalue())] == ["nombre", "a", "b", "c"]


@pytest.mark.parametrize("valor, esperado", [(123, "123"), (123.0, "123"), (1.5, "1.5"), ("0012", "0012")])
def test_un_numero_en_un_campo_de_texto_se_guarda_como_texto(valor, esperado):
    from servicios_datos import validar_valor
    assert validar_valor("codigo", "text", valor) == esperado


@pytest.mark.parametrize("periodo", ["a%00b", "x%22%3B", "13-2026", "hola"])
def test_un_periodo_invalido_no_llega_al_nombre_del_archivo(admin, periodo):
    for ruta in ("cartera/pdf", "tecnico/pdf", "pdf"):
        assert admin.get(f"/api/informes/{periodo}/{ruta}").status_code == 400, ruta


def test_el_nombre_de_la_descarga_no_altera_la_cabecera():
    assert seguridad.descarga('A"; x=\r\n\x00.pdf') == {"Content-Disposition": 'attachment; filename="A_x_.pdf"'}
