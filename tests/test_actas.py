# Pruebas de actas de instalacion, cambio y retiro (Etapa D, paso 19:
# seccion 7 del documento): numeracion, movimiento del equipo, lectura final,
# edicion limitada, PDF y API.
from datetime import datetime

import pytest
from passlib.context import CryptContext

from errores import ErrorDeNegocio
from Modulos.enums import EstadoAprobacion, RolUsuario
from Persistencia.ActasRepositorio import ActasRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.reglas_actas import siguiente_numero
from Servicio.resumen_equipo import ficha_equipo
from routers.actas import filas_acta
from tests.conftest import asegurar_referencias, asegurar_referencias_de


def _contrato(numero):
    asegurar_referencias(clientes=321)
    return ContratosRepositorio.agregar(
        numero_contrato=numero, cliente_id=321, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2043, 1, 1), fecha_fin=None,
        valor_mensual_base=100_000, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0,
    )


def _equipo(serie, estado="disponible"):
    return EquiposRepositorio.agregar(numero_serie=serie, tipo_equipo="multifuncional", tecnologia="laser",
                                      color="Si", estado_equipo=estado, estado_tecnico="bueno")


def _instalar(contrato, equipo, **extra):
    datos = dict(tipo_acta="instalacion", contrato_id=contrato.id, equipo_id=equipo.id,
                 fecha_acta=datetime(2043, 2, 1, 9, 30), tecnico_responsable="Luis", persona_cliente="Marta",
                 cargo_persona_cliente="Almacen", sede="Piso 3", contador_bn=1000, contador_color=200,
                 contador_escaner=50, capacitacion_realizada=True)
    datos.update(extra)
    return ActasRepositorio.agregar(**datos)


def test_consecutivo_por_tipo():
    assert siguiente_numero("instalacion", []) == "INS-000001"
    assert siguiente_numero("retiro", ["RET-000009", "RET-MIG-4", "INS-000050", None]) == "RET-000010"


def test_instalacion_asigna_el_equipo_al_contrato():
    contrato = _contrato("ACT-1")
    equipo = _equipo("ACT-EQ-1")
    acta = _instalar(contrato, equipo)
    assert acta.numero_acta.startswith("INS-")
    assert acta.cliente_id == 321  # sale del contrato

    asignacion = ContratoEquipoRepositorio.obtener_activo_por_equipo(equipo.id)
    assert asignacion.id == acta.asignacion_id
    assert (asignacion.contrato_id, asignacion.sede, asignacion.contador_inicial_bn,
            asignacion.contador_inicial_escaner) == (contrato.id, "Piso 3", 1000, 50)
    guardado = EquiposRepositorio.obtener_por_id(equipo.id)
    assert (guardado.estado_equipo, guardado.contrato_id, guardado.cliente_id) == ("instalado", contrato.id, 321)

    # No se puede instalar dos veces el mismo equipo.
    with pytest.raises(ErrorDeNegocio):
        _instalar(contrato, equipo)


def test_retiro_cierra_asignacion_y_registra_lectura_final():
    contrato = _contrato("ACT-2")
    equipo = _equipo("ACT-EQ-2")
    _instalar(contrato, equipo)
    with pytest.raises(ErrorDeNegocio, match="menor"):
        ActasRepositorio.agregar(tipo_acta="retiro", equipo_id=equipo.id, fecha_acta=datetime(2043, 5, 20, 15),
                                 tecnico_responsable="Luis", motivo="Fin de contrato", contador_bn=900)

    acta = ActasRepositorio.agregar(
        tipo_acta="retiro", equipo_id=equipo.id, fecha_acta=datetime(2043, 5, 20, 15), tecnico_responsable="Luis",
        motivo="Fin de contrato", contador_bn=5400, contador_color=260, recomendacion_tecnica="Reparar",
        accesorios="Cable de poder",
    )
    assert acta.contrato_id == contrato.id and acta.sede == "Piso 3"
    assert ContratoEquipoRepositorio.obtener_activo_por_equipo(equipo.id) is None

    lectura = LecturasRepositorio.obtener_por_id(acta.lectura_final_id)
    assert (lectura.periodo, lectura.contador_bn, lectura.estado_lectura, lectura.contrato_id) == (
        "05-2043", 5400, "registrada", contrato.id)
    assert acta.numero_acta in lectura.observaciones

    guardado = EquiposRepositorio.obtener_por_id(equipo.id)
    assert (guardado.estado_equipo, guardado.contrato_id) == ("en_reparacion", None)

    # Retirar un equipo que no esta instalado.
    with pytest.raises(ErrorDeNegocio, match="no esta instalado"):
        ActasRepositorio.agregar(tipo_acta="retiro", equipo_id=equipo.id, fecha_acta=datetime(2043, 6, 1),
                                 tecnico_responsable="Luis", motivo="x", contador_bn=6000)


def test_cambio_retira_el_viejo_e_instala_el_nuevo():
    contrato = _contrato("ACT-3")
    viejo, nuevo = _equipo("ACT-EQ-3A"), _equipo("ACT-EQ-3B")
    _instalar(contrato, viejo)
    acta = ActasRepositorio.agregar(
        tipo_acta="cambio", equipo_id=viejo.id, equipo_nuevo_id=nuevo.id, fecha_acta=datetime(2043, 3, 10, 11),
        tecnico_responsable="Ana", motivo="Falla recurrente", contador_bn=2500, contador_nuevo_bn=10,
        contador_nuevo_color=0,
    )
    assert acta.numero_acta.startswith("CAM-")
    nueva = ContratoEquipoRepositorio.obtener_activo_por_equipo(nuevo.id)
    assert (nueva.id, nueva.contrato_id, nueva.sede, nueva.contador_inicial_bn) == (acta.asignacion_id, contrato.id, "Piso 3", 10)
    assert ContratoEquipoRepositorio.obtener_activo_por_equipo(viejo.id) is None
    assert EquiposRepositorio.obtener_por_id(viejo.id).estado_equipo == "en_mantenimiento"
    assert EquiposRepositorio.obtener_por_id(nuevo.id).estado_equipo == "instalado"
    assert LecturasRepositorio.obtener_por_id(acta.lectura_final_id).contador_bn == 2500

    ficha = ficha_equipo(viejo.id)
    assert [(m["tipo_acta"], m["rol"]) for m in ficha["movimientos"]] == [("instalacion", "instalado"), ("cambio", "retirado")]
    assert ficha_equipo(nuevo.id)["movimientos"][0]["rol"] == "instalado"


def test_validaciones_de_acta_nueva():
    contrato = _contrato("ACT-4")
    equipo = _equipo("ACT-EQ-4")
    with pytest.raises(ErrorDeNegocio, match="falta"):
        ActasRepositorio.agregar(tipo_acta="instalacion", equipo_id=equipo.id, fecha_acta=datetime(2043, 1, 5),
                                 tecnico_responsable="Luis", persona_cliente="X", contador_bn=0)
    with pytest.raises(ErrorDeNegocio, match="solo aplica"):
        _instalar(contrato, equipo, equipo_nuevo_id=99)
    with pytest.raises(ErrorDeNegocio, match="distinto"):
        ActasRepositorio.agregar(tipo_acta="cambio", equipo_id=equipo.id, equipo_nuevo_id=equipo.id,
                                 fecha_acta=datetime(2043, 1, 5), tecnico_responsable="L", motivo="m",
                                 contador_bn=1, contador_nuevo_bn=1)
    baja = _equipo("ACT-EQ-BAJA", estado="dado_de_baja")
    with pytest.raises(ErrorDeNegocio, match="no se puede instalar"):
        _instalar(contrato, baja)
    # Si falla el movimiento no queda el acta a medias.
    assert all(a.equipo_id != baja.id for a in ActasRepositorio.obtener_todos())


def test_numero_manual_unico_y_edicion_limitada():
    contrato = _contrato("ACT-5")
    equipo, otro = _equipo("ACT-EQ-5"), _equipo("ACT-EQ-5B")
    acta = _instalar(contrato, equipo, numero_acta="ins-papel-77")
    assert acta.numero_acta == "INS-PAPEL-77"
    with pytest.raises(ErrorDeNegocio, match="Ya existe"):
        _instalar(contrato, otro, numero_acta="INS-PAPEL-77")

    editada = ActasRepositorio.actualizar(acta.id, firma_cliente="Marta Gomez", fecha_acta=datetime(2043, 2, 1, 9, 30))
    assert editada.firma_cliente == "Marta Gomez"
    with pytest.raises(ErrorDeNegocio, match="ya se hizo"):
        ActasRepositorio.actualizar(acta.id, contador_bn=1)

    etiquetas = dict(filas_acta(editada))
    assert etiquetas["Contador inicial B/N"] == "1000"
    assert etiquetas["Capacitacion realizada"] == "Si"


def test_api_acta_y_pdf(client):
    UsuariosRepositorio.agregar(
        nombre_usuario="coordinacion.actas@test.com", email="coordinacion.actas@test.com",
        rol=RolUsuario.COORDINACION_RENTA, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "coordinacion.actas@test.com", "contrasena": "Clave123!"})
    contrato = _contrato("ACT-API")
    equipo = _equipo("ACT-EQ-API")

    creada = client.post("/api/actas", json={
        "tipo_acta": "instalacion", "fecha_acta": "2043-04-01T10:00", "equipo_id": equipo.id,
        "contrato_id": contrato.id, "tecnico_responsable": "Luis", "persona_cliente": "Marta",
        "contador_bn": 300, "capacitacion_realizada": "Si", "estado_fisico": "Bueno",
    })
    assert creada.status_code == 200, creada.text
    registro = creada.json()["registro"]
    assert registro["estado_fisico"] == "bueno"

    # El formulario manda todo de nuevo al editar: solo cambia la firma.
    editada = client.put(f"/api/actas/{registro['id']}", json={**registro, "firma_tecnico": "Luis P."})
    assert editada.status_code == 200, editada.text
    assert client.put(f"/api/actas/{registro['id']}", json={**registro, "contador_bn": 1}).status_code == 400

    pdf = client.get(f"/api/actas/{registro['id']}/pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert client.get("/api/actas/99999999/pdf").status_code == 404
