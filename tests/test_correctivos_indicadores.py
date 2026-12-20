# Pruebas de correctivos en su propia tabla e indicadores tecnicos (Etapa D,
# paso 18: secciones 13.2 y 13.3 del documento).
from datetime import datetime

import pytest
from passlib.context import CryptContext

from errores import ErrorDeNegocio
from Modulos.enums import EstadoAprobacion, RolUsuario, TipoCosto
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.indicadores_tecnicos import indicadores_tecnicos
from Servicio.reglas_correctivos import costo_total, validar_y_completar
from tests.conftest import asegurar_referencias, asegurar_referencias_de

PERIODO_IND = "10-2042"


def _equipo(serie, **extra):
    asegurar_referencias_de(extra)
    return EquiposRepositorio.agregar(numero_serie=serie, tipo_equipo="impresora", tecnologia="laser", color="No",
                                      estado_equipo="instalado", estado_tecnico="bueno", **extra)


def _caso(equipo_id, dia, **extra):
    datos = dict(equipo_id=equipo_id, falla_reportada="Atasco", prioridad="media",
                 fecha_solicitud=datetime(2042, 7, dia, 8))
    datos.update(extra)
    asegurar_referencias_de(datos)
    return CorrectivosRepositorio.agregar(**datos)


# --- Reglas ---------------------------------------------------------------

def test_listas_de_opciones_y_costos():
    valores = validar_y_completar({"prioridad": "Alta", "estado_caso": "Pendiente repuesto", "medio_solicitud": "N.A"})
    assert valores == {"prioridad": "alta", "estado_caso": "pendiente_repuesto", "medio_solicitud": None}
    with pytest.raises(ErrorDeNegocio, match="prioridad"):
        validar_y_completar({"prioridad": "urgente"})
    with pytest.raises(ErrorDeNegocio, match="costo_mano_obra"):
        validar_y_completar({"costo_mano_obra": -5})


def test_costo_total_del_caso():
    caso = _caso(None, 1, costo_repuestos=100_000, costo_mano_obra=50_000.5, costo_desplazamiento=None)
    assert costo_total(caso) == 150_000.5


def test_cliente_y_contrato_salen_del_equipo():
    equipo = _equipo("COR-EQ-1", cliente_id=77, contrato_id=88)
    caso = _caso(equipo.id, 2)
    assert (caso.cliente_id, caso.contrato_id, caso.estado_caso) == (77, 88, "abierto")
    # Si se digitan, mandan los digitados.
    assert _caso(equipo.id, 3, cliente_id=5, contrato_id=6).contrato_id == 6


def test_editar_valida_con_valores_finales():
    caso = _caso(None, 4)
    with pytest.raises(ErrorDeNegocio):
        CorrectivosRepositorio.actualizar(caso.id, fecha_solucion=datetime(2042, 7, 1))
    with pytest.raises(ErrorDeNegocio):
        CorrectivosRepositorio.actualizar(caso.id, estado_caso="perdido")
    cerrado = CorrectivosRepositorio.actualizar(caso.id, fecha_solucion=datetime(2042, 7, 4, 12), estado_caso="cerrado")
    assert cerrado.fecha_atencion == datetime(2042, 7, 4, 12)  # se atendio al solucionar


# --- Indicadores 13.3 -------------------------------------------------------

def test_indicadores_tecnicos_del_mes():
    equipo = _equipo("COR-IND-1", cliente_id=901, contrato_id=902)
    otro = _equipo("COR-IND-2", cliente_id=903, contrato_id=904)
    for dia in (5, 12, 20):
        _caso(equipo.id, dia, fecha_solicitud=datetime(2042, 10, dia, 8), costo_repuestos=10_000, fecha_atencion=datetime(2042, 10, dia, 10))
    _caso(otro.id, 6, fecha_solicitud=datetime(2042, 10, 6, 8))
    _caso(equipo.id, 1, fecha_solicitud=datetime(2042, 11, 1, 8))  # otro mes: no cuenta

    MantenimientosPreventivosRepositorio.agregar(equipo_id=equipo.id, cliente_id=901, fecha_programada=datetime(2042, 10, 3),
                                                fecha_realizada=datetime(2042, 10, 3), estado="realizado")
    MantenimientosPreventivosRepositorio.agregar(equipo_id=equipo.id, cliente_id=901, fecha_programada=datetime(2042, 10, 25))
    MantenimientosPreventivosRepositorio.agregar(equipo_id=otro.id, fecha_programada=datetime(2042, 10, 26), estado="cancelado")
    CostosRepositorio.agregar(fecha_costo=datetime(2042, 10, 9), periodo=PERIODO_IND, cliente_id=901, contrato_id=902,
                              equipo_id=equipo.id, tipo_costo=TipoCosto.MANO_OBRA, descripcion="Visita",
                              responsable="Tecnico", valor_total=40_000)

    ind = indicadores_tecnicos(PERIODO_IND)
    assert ind["correctivos_del_mes"] == 4
    assert ind["correctivos_por_equipo"][0] == {"equipo_id": equipo.id, "serial": "COR-IND-1", "correctivos": 3}
    assert ind["correctivos_por_cliente"][0]["cliente_id"] == 901
    assert ind["preventivos_realizados"] == 1
    assert ind["cumplimiento_preventivos"] == {"programados": 2, "cumplidos": 1, "cumplimiento_porcentaje": 50}
    assert ind["tiempos"]["tiempo_promedio_respuesta_horas"] == 2
    assert {"equipo_id": equipo.id, "serial": "COR-IND-1", "correctivos": 3} in ind["equipos_fallas_recurrentes"]
    assert ind["clientes_mayor_demanda"][0] == {
        "cliente_id": 901, "nombre": "Cliente de prueba 901", "correctivos": 3, "preventivos": 1, "total": 4,
    }
    costo = next(c for c in ind["costo_tecnico_por_contrato"] if c["contrato_id"] == 902)
    # Paso 20: los correctivos generan sus filas en Costos; el total no duplica.
    assert costo == {"contrato_id": 902, "total": 70_000, "correctivos": 30_000, "respaldos": 0, "registrados": 40_000}


# --- API --------------------------------------------------------------------

def test_api_correctivos_e_informe_tecnico(client):
    UsuariosRepositorio.agregar(
        nombre_usuario="tecnico.correctivos@test.com", email="tecnico.correctivos@test.com",
        rol=RolUsuario.SERVICIO_TECNICO, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "tecnico.correctivos@test.com", "contrasena": "Clave123!"})
    equipo = _equipo("COR-API", cliente_id=11, contrato_id=12)

    creado = client.post("/api/correctivos", json={
        "equipo_id": equipo.id, "fecha_solicitud": "2042-09-02T09:00", "falla_reportada": "Ruido",
        "prioridad": "baja", "requiere_respaldo": "No", "medio_solicitud": "whatsapp",
    })
    assert creado.status_code == 200, creado.text
    registro = creado.json()["registro"]
    assert (registro["cliente_id"], registro["contrato_id"], registro["estado_caso"]) == (11, 12, "abierto")
    assert registro["requiere_respaldo"] is False

    malo = client.post("/api/correctivos", json={**registro, "prioridad": "urgente"})
    assert malo.status_code == 400

    informe = client.get("/api/informes/09-2042/tecnico").json()["informe"]
    assert informe["correctivos_del_mes"] == 1
    assert informe["indicadores"]["correctivos_por_equipo"][0]["equipo_id"] == equipo.id
