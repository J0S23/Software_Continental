# Pruebas de equipos con datos completos (Etapa C, paso 15: seccion 5 del
# documento): validaciones, unicos, hoja de vida calculada y API.
from datetime import datetime

import pytest
from passlib.context import CryptContext

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Lecturas import Lecturas
from Modulos.MantenimientosPreventivos import MantenimientoPreventivo
from Modulos.Servicio import Servicio
from Modulos.enums import EstadoAprobacion, RolUsuario, TipoMantenimiento
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.Informes_mensuales import informe_por_equipo
from Servicio.reglas_equipos import normalizar_funciones
from Servicio.resumen_equipo import ficha_equipo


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


def _equipo(serie, **extra):
    datos = dict(numero_serie=serie, tipo_equipo="multifuncional", tecnologia="laser", color="No",
                 estado_equipo="disponible", estado_tecnico="bueno")
    datos.update(extra)
    return EquiposRepositorio.agregar(**datos)


def test_equipo_guarda_los_datos_nuevos_de_la_seccion_5():
    equipo = _equipo("EQ-1", codigo_interno="INT-001", marca="Kyocera", velocidad_ppm=40,
                     funciones="Impresion, copia,escaneo, copia", valor_adquisicion=6_000_000,
                     vida_util_meses=60, fecha_ingreso=datetime(2038, 1, 1))
    guardado = EquiposRepositorio.obtener_por_id(equipo.id)
    assert guardado.marca == "Kyocera"
    assert guardado.velocidad_ppm == 40
    assert guardado.funciones == "impresion, copia, escaneo"


def test_funciones_invalidas_se_rechazan():
    assert normalizar_funciones(["duplex", "red"]) == "duplex, red"
    assert normalizar_funciones("") is None
    with pytest.raises(ErrorDeNegocio):
        normalizar_funciones("impresion, teletransporte")


@pytest.mark.parametrize("extra", [
    {"valor_adquisicion": -1},
    {"anio_fabricacion": 1950},
    {"contador_inicial_bn": -10},
    {"campo_que_no_existe": 1},
])
def test_equipo_invalido_se_rechaza(extra):
    with pytest.raises(ErrorDeNegocio):
        _equipo(f"EQ-MAL-{list(extra)[0]}", **extra)


def test_serial_y_codigo_interno_no_se_repiten():
    primero = _equipo("EQ-UNI", codigo_interno="INT-UNI")
    with pytest.raises(ErrorDeNegocio):
        _equipo("EQ-UNI")
    with pytest.raises(ErrorDeNegocio):
        _equipo("EQ-UNI-2", codigo_interno="INT-UNI")
    otro = _equipo("EQ-UNI-3")
    with pytest.raises(ErrorDeNegocio):
        EquiposRepositorio.actualizar(otro.id, numero_serie="EQ-UNI")
    # Guardarse a si mismo con el mismo serial no es duplicado.
    assert EquiposRepositorio.actualizar(primero.id, numero_serie="EQ-UNI", marca="HP").marca == "HP"


def test_hoja_de_vida_calcula_contadores_mantenimientos_y_valor():
    equipo = _equipo("EQ-FICHA", contador_inicial_bn=1000, capacidad_mensual=5000,
                     valor_adquisicion=6_000_000, vida_util_meses=60, fecha_ingreso=datetime(2038, 1, 15))
    # Lecturas cargadas en desorden: manda el periodo, no el orden de carga.
    _guardar(
        Lecturas(equipo_id=equipo.id, periodo="03-2038", medio_lectura="presencial", estado_lectura="validada",
                 contador_bn=4000, contador_color=0, fecha_lectura=datetime(2038, 3, 30)),
        Lecturas(equipo_id=equipo.id, periodo="02-2038", medio_lectura="presencial", estado_lectura="validada",
                 contador_bn=2500, contador_color=0, fecha_lectura=datetime(2038, 2, 27)),
    )
    _guardar(
        MantenimientoPreventivo(equipo_id=equipo.id, fecha_programada=datetime(2038, 2, 1),
                                fecha_realizada=datetime(2038, 2, 2), repuestos_utilizados="rodillo"),
        MantenimientoPreventivo(equipo_id=equipo.id, fecha_programada=datetime(2038, 5, 1)),
        *[Servicio(cliente_id=1, equipo_id=equipo.id, nombre_servicio="Correctivo",
                   mantenimiento=TipoMantenimiento.CORRECTIVO, falla_reportada=f"atasco {n}",
                   fecha_solicitud=datetime(2038, 3, n)) for n in (1, 10, 20)],
    )

    ficha = ficha_equipo(equipo.id, hoy=datetime(2038, 7, 20))
    t = ficha["tecnico"]
    assert t["contador_actual_bn"] == 4000
    assert t["ultima_lectura_periodo"] == "03-2038"
    assert t["paginas_desde_ingreso"] == 3000
    assert t["consumo_ultimo_mes"] == 1500
    assert t["uso_capacidad_porcentaje"] == 30
    assert t["ultimo_preventivo"].startswith("2038-02-02")
    assert t["proximo_preventivo"].startswith("2038-05-01")
    assert t["ultimo_correctivo"].startswith("2038-03-20")
    assert t["numero_fallas"] == 3 and t["fallas_recurrentes"] is True
    assert t["repuestos_cambiados"] == ["rodillo"]

    f = ficha["financiero"]
    assert f["depreciacion_mensual"] == 100_000
    assert f["meses_de_uso"] == 6
    assert f["valor_estimado_actual"] == 5_400_000
    assert f["valor_actual_es_calculado"] is True
    assert ficha["instalacion_actual"] is None
    assert ficha_equipo(999999) is None

    informe = informe_por_equipo("03-2038", equipo.id)
    assert informe["numero_fallas"] == 3
    assert informe["mantenimientos_correctivos"] == 3


def test_equipo_sin_lecturas_usa_el_contador_inicial():
    equipo = _equipo("EQ-NUEVO", contador_inicial_bn=250, valor_estimado_actual=1_000_000)
    ficha = ficha_equipo(equipo.id)
    assert ficha["tecnico"]["contador_actual_bn"] == 250
    assert ficha["tecnico"]["ultima_lectura_id"] is None
    assert ficha["financiero"]["valor_estimado_actual"] == 1_000_000
    assert ficha["financiero"]["valor_actual_es_calculado"] is False


def test_api_equipo_completo(client):
    UsuariosRepositorio.agregar(
        nombre_usuario="tecnico.equipos@test.com", email="tecnico.equipos@test.com",
        rol=RolUsuario.SERVICIO_TECNICO, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "tecnico.equipos@test.com", "contrasena": "Clave123!"})

    base = {
        "numero_serie": "EQ-API", "codigo_interno": "INT-API", "tipo_equipo": "impresora",
        "tecnologia": "laser", "color": "Si", "estado_equipo": "disponible", "estado_tecnico": "optimo",
        "marca": "Ricoh", "funciones": "impresion, red", "velocidad_ppm": 35, "anio_fabricacion": 2024,
        "fecha_ingreso": "2038-01-10", "valor_adquisicion": 3000000, "vida_util_meses": 48,
    }
    creado = client.post("/api/equipos", json=base)
    assert creado.status_code == 200, creado.text
    equipo_id = creado.json()["registro"]["id"]

    ficha = client.get(f"/api/equipos-detalle/{equipo_id}").json()
    assert ficha["equipo"]["marca"] == "Ricoh"
    assert ficha["financiero"]["depreciacion_mensual"] == 62_500

    repetido = client.post("/api/equipos", json={**base, "codigo_interno": "INT-API-2"})
    assert repetido.status_code == 400
    assert "serial" in repetido.json()["detail"]
    assert client.get("/api/equipos-detalle/999999").status_code == 404
