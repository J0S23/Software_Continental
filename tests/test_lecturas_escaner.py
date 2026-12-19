# Pruebas de lecturas (Etapa C, paso 16: seccion 8 del documento): contador
# de escaner, responsable, flujo registrada -> validada -> facturada con el
# permiso "Validar lecturas", y cobro de escaneos adicionales.
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext

from app import app
from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Equipos import Equipos
from Modulos.Lecturas import Lecturas
from Modulos.enums import EstadoAprobacion, EstadoFactura, RolUsuario
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.Alertas import _alertas_lecturas
from Servicio.FacturacionAutomatica import calcular_facturacion, generar_facturacion
from Servicio.flujo_lecturas import detalle_lectura, observar_lectura, validar_lectura, validar_lote
from Servicio.reglas_lecturas import aplicar_edicion, estado_inicial, normalizar_periodo

PERIODO = "03-2039"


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


def _contrato(numero, **extra):
    datos = dict(
        numero_contrato=numero, cliente_id=1, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2039, 1, 1), fecha_fin=None,
        valor_mensual_base=100_000, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0, porcentaje_iva=19,
        escaneos_incluidos=100, valor_escaneo_adicional=20,
    )
    datos.update(extra)
    return ContratosRepositorio.agregar(**datos)


def _equipo_en_contrato(contrato, inicial_escaner=1000):
    (equipo,) = _guardar(Equipos(numero_serie=f"ESC-{contrato.numero_contrato}", estado_equipo="instalado",
                                 contador_inicial_escaner=inicial_escaner))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, contador_inicial_bn=0,
                            contador_inicial_color=0, contador_inicial_escaner=inicial_escaner))
    return equipo


def _lectura(equipo, contrato, escaner, estado="registrada", periodo=PERIODO, bn=0):
    return LecturasRepositorio.agregar(
        equipo_id=equipo.id, contrato_id=contrato.id, periodo=periodo, medio_lectura="presencial",
        estado_lectura=estado, contador_bn=bn, contador_escaner=escaner, responsable_lectura="Tecnico 1",
    )


def _usuario(email, rol):
    UsuariosRepositorio.agregar(
        nombre_usuario=email, email=email, rol=rol, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    cliente = TestClient(app)
    respuesta = cliente.post("/auth/login", json={"email": email, "contrasena": "Clave123!"})
    assert respuesta.status_code == 200, respuesta.text
    return cliente, UsuariosRepositorio.obtener_por_email(email).id


# --- Reglas -------------------------------------------------------------

@pytest.mark.parametrize("entrada, esperado", [
    ("3-2039", "03-2039"), ("03/2039", "03-2039"), ("2039-03", "03-2039"), ("", None), ("N.A", None),
])
def test_periodo_se_guarda_como_mm_yyyy(entrada, esperado):
    assert normalizar_periodo(entrada) == esperado


@pytest.mark.parametrize("entrada", ["13-2039", "marzo", "03-1999"])
def test_periodo_invalido(entrada):
    with pytest.raises(ErrorDeNegocio):
        normalizar_periodo(entrada)


def test_lectura_nueva_no_puede_nacer_validada():
    assert estado_inicial(None) == "registrada"
    assert estado_inicial("N.A") == "registrada"  # lo que deja la importacion de Excel
    with pytest.raises(ErrorDeNegocio):
        estado_inicial("validada")


def test_editar_contador_de_validada_la_devuelve_a_registrada():
    lectura = SimpleNamespace(estado_lectura="validada", contador_bn=10, contador_color=0, contador_escaner=5,
                              observaciones=None, validada_por_id=7, motivo_observacion=None)
    cambios = aplicar_edicion(lectura, {"contador_bn": 12, "estado_lectura": "validada"})
    assert cambios["estado_lectura"] == "registrada"
    assert cambios["validada_por_id"] is None
    # Solo observaciones: sigue validada.
    assert aplicar_edicion(lectura, {"observaciones": "ok", "estado_lectura": "validada"}) == {"observaciones": "ok"}


def test_no_se_valida_ni_factura_editando():
    lectura = SimpleNamespace(estado_lectura="registrada", contador_bn=10)
    with pytest.raises(ErrorDeNegocio):
        aplicar_edicion(lectura, {"estado_lectura": "validada"})
    with pytest.raises(ErrorDeNegocio):
        aplicar_edicion(lectura, {"validada_por_id": 1})


def test_lectura_facturada_queda_bloqueada():
    lectura = SimpleNamespace(estado_lectura="facturada", contador_bn=10, observaciones=None)
    with pytest.raises(ErrorDeNegocio):
        aplicar_edicion(lectura, {"contador_bn": 11})
    assert aplicar_edicion(lectura, {"observaciones": "nota"}) == {"observaciones": "nota"}


def test_pendiente_pasa_a_registrada_al_digitar_contadores():
    lectura = SimpleNamespace(estado_lectura="pendiente", contador_bn=0, contador_escaner=None)
    assert aplicar_edicion(lectura, {"contador_bn": 500, "estado_lectura": "pendiente"})["estado_lectura"] == "registrada"


def test_contador_negativo_se_rechaza():
    with pytest.raises(ErrorDeNegocio):
        LecturasRepositorio.agregar(equipo_id=1, medio_lectura="presencial", contador_escaner=-1)


# --- Facturacion con escaner --------------------------------------------

def test_factura_cobra_escaneos_adicionales_y_marca_lecturas_facturadas():
    contrato = _contrato("ESC-1")
    equipo = _equipo_en_contrato(contrato, inicial_escaner=1000)
    lectura = _lectura(equipo, contrato, escaner=1300)
    validar_lectura(lectura.id, usuario_id=None)

    calculo = calcular_facturacion(contrato.id, PERIODO)
    assert calculo["consumo_escaner"] == 300
    assert calculo["escaneos_adicionales"] == 200  # 100 incluidos
    assert calculo["valor_adicional_escaneo"] == 4_000
    assert calculo["subtotal"] == 104_000
    assert calculo["lecturas_sin_validar"] == []

    factura = generar_facturacion(contrato.id, PERIODO, "F-ESC-1", datetime(2039, 4, 1), EstadoFactura.PENDIENTE)
    assert factura.valor_adicionales_escaneo == 4_000
    assert factura.subtotal == 104_000

    guardada = LecturasRepositorio.obtener_por_id(lectura.id)
    assert guardada.estado_lectura == "facturada"
    assert guardada.factura_id == factura.id


def test_mes_siguiente_parte_del_escaner_anterior():
    contrato = _contrato("ESC-2", escaneos_incluidos=0)
    equipo = _equipo_en_contrato(contrato, inicial_escaner=0)
    validar_lectura(_lectura(equipo, contrato, escaner=500, periodo="02-2039").id, None)
    validar_lectura(_lectura(equipo, contrato, escaner=650).id, None)
    calculo = calcular_facturacion(contrato.id, PERIODO)
    assert calculo["consumo_escaner"] == 150
    assert calculo["valor_adicional_escaneo"] == 3_000


def test_lectura_sin_validar_bloquea_aunque_se_fuerce():
    contrato = _contrato("ESC-3")
    equipo = _equipo_en_contrato(contrato)
    lectura = _lectura(equipo, contrato, escaner=1100)
    calculo = calcular_facturacion(contrato.id, PERIODO)
    assert calculo["lecturas_sin_validar"] == [
        {"lectura_id": lectura.id, "equipo_id": equipo.id, "estado": "registrada"}
    ]
    with pytest.raises(ValueError, match="sin validar"):
        generar_facturacion(contrato.id, PERIODO, "F-ESC-3", datetime(2039, 4, 1),
                            EstadoFactura.PENDIENTE, forzar=True)
    assert LecturasRepositorio.obtener_por_id(lectura.id).estado_lectura == "registrada"


def test_escaner_sin_punto_de_partida_no_cobra_y_avisa():
    contrato = _contrato("ESC-4")
    equipo = _equipo_en_contrato(contrato, inicial_escaner=None)
    validar_lectura(_lectura(equipo, contrato, escaner=90_000).id, None)
    calculo = calcular_facturacion(contrato.id, PERIODO)
    assert calculo["consumo_escaner"] == 0
    assert calculo["valor_adicional_escaneo"] == 0
    assert "punto de partida" in calculo["avisos"][0]


def test_equipo_sin_escaner_no_cambia_la_factura():
    contrato = _contrato("ESC-5")
    equipo = _equipo_en_contrato(contrato)
    validar_lectura(_lectura(equipo, contrato, escaner=None, bn=10).id, None)
    calculo = calcular_facturacion(contrato.id, PERIODO)
    assert calculo["consumo_escaner"] == 0
    assert calculo["subtotal"] == 100_000


# --- Flujo de validacion --------------------------------------------------

def test_no_se_valida_lectura_con_escaner_que_bajo():
    contrato = _contrato("ESC-6")
    equipo = _equipo_en_contrato(contrato, inicial_escaner=1000)
    lectura = _lectura(equipo, contrato, escaner=900)
    detalle = detalle_lectura(lectura.id)
    assert detalle["puede_validarse"] is False
    assert detalle["contadores"]["escaner"] == {"anterior": 1000, "actual": 900, "consumo": 0}
    with pytest.raises(ErrorDeNegocio, match="escaner"):
        validar_lectura(lectura.id, None)
    # Alerta de lectura inconsistente por el escaner.
    assert any(a["tipo"] == "lectura_inconsistente" and a["referencia_id"] == lectura.id
               and "escaner" in a["mensaje"] for a in _alertas_lecturas())


def test_observar_y_corregir_vuelve_a_registrada():
    contrato = _contrato("ESC-7")
    equipo = _equipo_en_contrato(contrato)
    lectura = _lectura(equipo, contrato, escaner=1200)
    with pytest.raises(ErrorDeNegocio):
        observar_lectura(lectura.id, None, "  ")
    observada = observar_lectura(lectura.id, None, "La foto no coincide")
    assert observada.estado_lectura == "observada"
    assert any(a["tipo"] == "lectura_observada" and a["referencia_id"] == lectura.id for a in _alertas_lecturas())

    corregida = LecturasRepositorio.actualizar(lectura.id, contador_escaner=1210, estado_lectura="observada")
    assert corregida.estado_lectura == "registrada"
    assert corregida.motivo_observacion == "La foto no coincide"  # queda el rastro

    historial = HistorialRepositorio.obtener_por_entidad("lecturas", lectura.id)
    assert [(h.accion, h.valor_nuevo) for h in historial] == [("observar", "observada")]


def test_validar_lote_reporta_cada_lectura():
    contrato = _contrato("ESC-8")
    equipo = _equipo_en_contrato(contrato)
    buena = _lectura(equipo, contrato, escaner=1500)
    resultado = validar_lote([buena.id, buena.id, 99_999_999], usuario_id=None)
    assert resultado["validadas"] == [buena.id]
    assert resultado["errores"][0]["lectura_id"] == 99_999_999


# --- API y permisos -------------------------------------------------------

def test_api_registrar_validar_y_permisos():
    tecnico, _ = _usuario("tecnico.lecturas@test.com", RolUsuario.SERVICIO_TECNICO)
    coordinacion, coordinacion_id = _usuario("coordinacion.lecturas@test.com", RolUsuario.COORDINACION_RENTA)
    contrato = _contrato("ESC-API")
    equipo = _equipo_en_contrato(contrato)

    creada = tecnico.post("/api/lecturas", json={
        "periodo": "3/2039", "equipo_id": equipo.id, "contrato_id": contrato.id, "contador_bn": 10,
        "contador_color": 0, "contador_escaner": 1400, "responsable_lectura": "Ana",
        "medio_lectura": "foto",
    })
    assert creada.status_code == 200, creada.text
    registro = creada.json()["registro"]
    assert registro["estado_lectura"] == "registrada"
    assert registro["periodo"] == PERIODO
    lectura_id = registro["id"]

    # Registrar no es validar: el tecnico no puede validar ni marcar validada editando.
    assert tecnico.post(f"/api/lecturas/{lectura_id}/validar").status_code == 403
    editada = tecnico.put(f"/api/lecturas/{lectura_id}", json={**registro, "estado_lectura": "validada"})
    assert editada.status_code == 400

    por_validar = coordinacion.get(f"/api/lecturas-por-validar?periodo={PERIODO}").json()
    assert lectura_id in [l["id"] for l in por_validar["datos"]]

    validada = coordinacion.post(f"/api/lecturas/{lectura_id}/validar")
    assert validada.status_code == 200, validada.text
    assert validada.json()["lectura"]["validada_por_id"] == coordinacion_id

    detalle = coordinacion.get(f"/api/lecturas-detalle/{lectura_id}").json()
    assert detalle["contadores"]["escaner"] == {"anterior": 1000, "actual": 1400, "consumo": 400}
    assert detalle["lectura"]["estado_lectura"] == "validada"

    observar_sin_motivo = coordinacion.post(f"/api/lecturas/{lectura_id}/observar", json={"motivo": ""})
    assert observar_sin_motivo.status_code == 400
    assert coordinacion.post("/api/lecturas/99999999/validar").status_code == 404
    assert coordinacion.get("/api/lecturas-detalle/99999999").status_code == 404
