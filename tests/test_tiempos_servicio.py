# Pruebas de condiciones de servicio con tiempos comprometidos (Etapa D,
# paso 17: secciones 6.4 y 13.2): fecha y hora en correctivos, tiempos de
# respuesta/solucion contra el contrato, alertas y ficha del contrato.
from datetime import datetime

import pytest
from passlib.context import CryptContext

from errores import ErrorDeNegocio
from Modulos.enums import EstadoAprobacion, RolUsuario, TipoMantenimiento
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.ServicioRepositorio import ServicioRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.Alertas import _alertas_tiempos_servicio
from Servicio.Informes_mensuales import informe_tecnico
from Servicio.resumen_contrato import detalle_contrato
from Servicio.tiempos_servicio import resumir, tiempos_caso, tiempos_de_casos

AHORA = datetime(2040, 5, 10, 12, 0)


def _contrato(numero, **extra):
    datos = dict(
        numero_contrato=numero, cliente_id=1, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2040, 1, 1), fecha_fin=None,
        valor_mensual_base=100_000, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0,
        tiempo_respuesta_horas=4, tiempo_solucion_horas=24, correctivo_incluido=True,
    )
    datos.update(extra)
    return ContratosRepositorio.agregar(**datos)


def _correctivo(contrato_id=None, equipo_id=None, **fechas):
    return ServicioRepositorio.agregar(
        cliente_id=1, nombre_servicio="Correctivo", contrato_id=contrato_id, equipo_id=equipo_id,
        falla_reportada="Atasco", prioridad="alta", estado_caso=fechas.pop("estado_caso", "abierto"), **fechas,
    )


# --- Reglas de fechas ----------------------------------------------------

def test_fechas_del_correctivo_en_orden():
    with pytest.raises(ErrorDeNegocio, match="atencion"):
        _correctivo(fecha_solicitud=datetime(2040, 5, 1, 10), fecha_atencion=datetime(2040, 5, 1, 9))
    with pytest.raises(ErrorDeNegocio, match="solucion"):
        _correctivo(fecha_solicitud=datetime(2040, 5, 1, 10), fecha_atencion=datetime(2040, 5, 1, 11),
                    fecha_solucion=datetime(2040, 5, 1, 10, 30))
    with pytest.raises(ErrorDeNegocio, match="solicitud"):
        _correctivo(fecha_atencion=datetime(2040, 5, 1, 11))


def test_solucion_sin_atencion_toma_la_hora_de_solucion():
    caso = _correctivo(fecha_solicitud=datetime(2040, 5, 1, 8), fecha_solucion=datetime(2040, 5, 1, 10))
    assert caso.fecha_atencion == datetime(2040, 5, 1, 10)


def test_editar_valida_con_las_fechas_finales():
    caso = _correctivo(fecha_solicitud=datetime(2040, 5, 1, 8))
    with pytest.raises(ErrorDeNegocio):
        ServicioRepositorio.actualizar(caso.id, fecha_atencion=datetime(2040, 4, 30, 8))
    actualizado = ServicioRepositorio.actualizar(caso.id, fecha_atencion=datetime(2040, 5, 1, 9, 30))
    assert actualizado.fecha_atencion == datetime(2040, 5, 1, 9, 30)


def test_solucion_comprometida_no_puede_ser_menor_que_respuesta():
    with pytest.raises(ErrorDeNegocio, match="solucion comprometido"):
        _contrato("SLA-MAL", tiempo_respuesta_horas=8, tiempo_solucion_horas=4)


# --- Tiempos y cumplimiento ----------------------------------------------

def test_tiempos_contra_el_contrato():
    contrato = _contrato("SLA-1")
    caso = _correctivo(contrato.id, fecha_solicitud=datetime(2040, 5, 1, 8),
                       fecha_atencion=datetime(2040, 5, 1, 11), fecha_solucion=datetime(2040, 5, 2, 14),
                       estado_caso="cerrado")
    t = tiempos_caso(caso, contrato, AHORA)
    assert t["tiempo_respuesta_horas"] == 3
    assert t["cumple_respuesta"] is True
    assert t["tiempo_solucion_horas"] == 30
    assert t["cumple_solucion"] is False
    assert t["limite_solucion"] == "2040-05-02T08:00:00"


def test_caso_abierto_vencido_y_por_vencer():
    contrato = _contrato("SLA-2")
    vencido = _correctivo(contrato.id, fecha_solicitud=datetime(2040, 5, 10, 6))  # 6 h sin atender
    por_vencer = _correctivo(contrato.id, fecha_solicitud=datetime(2040, 5, 10, 8, 30))  # 3.5 de 4 h
    t_vencido = tiempos_caso(vencido, contrato, AHORA)
    assert t_vencido["respuesta_vencida"] is True
    assert t_vencido["cumple_respuesta"] is None  # sigue abierto: aun no se mide
    assert tiempos_caso(por_vencer, contrato, AHORA)["respuesta_por_vencer"] is True
    cerrado = _correctivo(contrato.id, fecha_solicitud=datetime(2040, 5, 1, 6), estado_caso="cerrado")
    assert tiempos_caso(cerrado, contrato, AHORA)["respuesta_vencida"] is False


def test_sin_contrato_en_el_caso_usa_el_contrato_del_equipo():
    contrato = _contrato("SLA-3", correctivo_incluido=False)
    equipo = EquiposRepositorio.agregar(numero_serie="SLA-EQ-3", tipo_equipo="impresora", tecnologia="laser",
                                        color="No", estado_equipo="instalado", estado_tecnico="bueno",
                                        contrato_id=contrato.id)
    caso = _correctivo(equipo_id=equipo.id, fecha_solicitud=datetime(2040, 5, 1, 8),
                       fecha_atencion=datetime(2040, 5, 1, 9))
    (t,) = tiempos_de_casos([caso], AHORA)
    assert t["contrato_id"] == contrato.id
    assert t["cumple_respuesta"] is True
    assert t["fuera_de_contrato"] is True


def test_resumen_de_cumplimiento():
    tiempos = [
        {"tiempo_respuesta_horas": 2, "tiempo_solucion_horas": 10, "cumple_respuesta": True,
         "cumple_solucion": True, "respuesta_vencida": False, "solucion_vencida": False, "fuera_de_contrato": False},
        {"tiempo_respuesta_horas": 6, "tiempo_solucion_horas": None, "cumple_respuesta": False,
         "cumple_solucion": None, "respuesta_vencida": False, "solucion_vencida": True, "fuera_de_contrato": False},
    ]
    r = resumir(tiempos)
    assert r["tiempo_promedio_respuesta_horas"] == 4
    assert r["cumplimiento_respuesta_porcentaje"] == 50
    assert r["cumplimiento_solucion_porcentaje"] == 100
    assert r["casos_medidos_solucion"] == 1
    assert r["abiertos_vencidos"] == 1


def test_ficha_del_contrato_trae_el_cumplimiento():
    contrato = _contrato("SLA-4")
    _correctivo(contrato.id, fecha_solicitud=datetime(2040, 5, 1, 8), fecha_atencion=datetime(2040, 5, 1, 10),
                fecha_solucion=datetime(2040, 5, 1, 20), estado_caso="cerrado")
    s = detalle_contrato(contrato.id)["cumplimiento_servicio"]
    assert s["tiempo_respuesta_comprometido"] == 4
    assert s["casos"] == 1
    assert s["cumplimiento_respuesta_porcentaje"] == 100
    assert s["cumplimiento_solucion_porcentaje"] == 100
    assert s["detalle"][0]["tiempo_solucion_horas"] == 12


def test_alerta_de_correctivo_sin_atender_fuera_de_tiempo():
    contrato = _contrato("SLA-5")
    caso = _correctivo(contrato.id, fecha_solicitud=datetime(2020, 1, 1, 8))
    alertas = [a for a in _alertas_tiempos_servicio() if a["referencia_id"] == caso.id]
    assert [a["tipo"] for a in alertas] == ["respuesta_vencida"]
    ServicioRepositorio.actualizar(caso.id, fecha_atencion=datetime(2020, 1, 1, 9))
    alertas = [a for a in _alertas_tiempos_servicio() if a["referencia_id"] == caso.id]
    assert [a["tipo"] for a in alertas] == ["solucion_vencida"]


def test_informe_tecnico_en_horas():
    contrato = _contrato("SLA-6")
    _correctivo(contrato.id, fecha_solicitud=datetime(2041, 2, 3, 8), fecha_atencion=datetime(2041, 2, 3, 9),
                estado_caso="en_proceso")
    datos = informe_tecnico("02-2041")
    assert datos["tiempos_servicio"]["casos"] == 1
    assert datos["tiempos_servicio"]["tiempo_promedio_respuesta_horas"] == 1


# --- API -----------------------------------------------------------------

def test_api_correctivo_con_fecha_y_hora(client):
    UsuariosRepositorio.agregar(
        nombre_usuario="tecnico.sla@test.com", email="tecnico.sla@test.com", rol=RolUsuario.SERVICIO_TECNICO,
        estado="Activo", password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "tecnico.sla@test.com", "contrasena": "Clave123!"})
    contrato = _contrato("SLA-API")
    base = {"cliente_id": 1, "nombre_servicio": "Correctivo", "precio": 0, "contrato_id": contrato.id,
            "fecha_solicitud": "2040-06-01T08:15", "fecha_atencion": "2040-06-01T10:45"}

    creado = client.post("/api/servicios", json=base)
    assert creado.status_code == 200, creado.text
    assert creado.json()["registro"]["fecha_atencion"].startswith("2040-06-01T10:45")
    caso = ServicioRepositorio.obtener_por_id(creado.json()["registro"]["id"])
    assert caso.mantenimiento == TipoMantenimiento.CORRECTIVO

    ficha = client.get(f"/api/contratos-detalle/{contrato.id}").json()
    assert ficha["cumplimiento_servicio"]["detalle"][0]["tiempo_respuesta_horas"] == 2.5

    assert client.post("/api/servicios", json={**base, "fecha_atencion": "ayer"}).status_code == 400
    al_reves = client.post("/api/servicios", json={**base, "fecha_atencion": "2040-06-01T07:00"})
    assert al_reves.status_code == 400
