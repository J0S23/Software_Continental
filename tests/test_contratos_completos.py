# Pruebas de contratos con datos completos (Etapa C, paso 14: seccion 6 del
# documento): duracion, dias del mes, descuento, vencimiento de la factura y API.
from datetime import datetime

import pytest
from passlib.context import CryptContext

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Equipos import Equipos
from Modulos.Lecturas import Lecturas
from Modulos.enums import EstadoAprobacion, EstadoFactura, RolUsuario
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.FacturacionAutomatica import calcular_facturacion, generar_facturacion
from Servicio.reglas_contratos import fecha_vencimiento_factura, meses_entre
from Servicio.resumen_contrato import detalle_contrato
from tests.conftest import asegurar_referencias, asegurar_referencias_de

PERIODO = "05-2038"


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
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2038, 1, 1), fecha_fin=None,
        valor_mensual_base=1_000_000, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=0, valor_pagina_adicional_color=0, porcentaje_iva=19,
    )
    datos.update(extra)
    asegurar_referencias_de(datos)
    return ContratosRepositorio.agregar(**datos)


def _con_equipo_y_lectura(contrato):
    (equipo,) = _guardar(Equipos(numero_serie=f"SER-{contrato.numero_contrato}", modelo="MX-1",
                                 estado_equipo="instalado"))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, sede="Piso 2",
                            contador_inicial_bn=0, contador_inicial_color=0))
    _guardar(Lecturas(equipo_id=equipo.id, contrato_id=contrato.id, periodo=PERIODO,
                      medio_lectura="presencial", estado_lectura="validada",
                      contador_bn=0, contador_color=0))
    return equipo


@pytest.mark.parametrize("inicio, fin, meses", [
    (datetime(2038, 1, 1), datetime(2038, 12, 31), 12),
    (datetime(2038, 1, 15), datetime(2039, 1, 14), 12),
    (datetime(2038, 1, 15), datetime(2039, 1, 15), 13),
    (datetime(2038, 3, 1), datetime(2038, 3, 20), 1),
])
def test_meses_entre(inicio, fin, meses):
    assert meses_entre(inicio, fin) == meses
    assert meses_entre(inicio, None) is None


def test_duracion_se_calcula_y_se_recalcula_al_cambiar_fechas():
    contrato = _contrato("CT-DUR", fecha_fin=datetime(2038, 12, 31))
    assert contrato.duracion_meses == 12
    ContratosRepositorio.actualizar(contrato.id, fecha_fin=datetime(2038, 6, 30))
    assert ContratosRepositorio.obtener_por_id(contrato.id).duracion_meses == 6
    # Si la persona digita la duracion, se respeta.
    ContratosRepositorio.actualizar(contrato.id, duracion_meses=24)
    assert ContratosRepositorio.obtener_por_id(contrato.id).duracion_meses == 24


@pytest.mark.parametrize("extra", [
    {"dia_maximo_pago": 0},
    {"dia_corte": 32},
    {"descuento_mensual": -5},
    {"descuento_mensual": 2_000_000},
    {"fecha_fin": datetime(2037, 12, 31)},
    {"campo_que_no_existe": 1},
])
def test_contrato_invalido_se_rechaza(extra):
    with pytest.raises(ErrorDeNegocio):
        _contrato(f"CT-MAL-{list(extra)[0]}", **extra)


def test_actualizar_valida_con_los_valores_guardados():
    contrato = _contrato("CT-UPD", otros_cargos_mensuales=100_000)
    # 1.100.000 de mensualidad + otros: 1.200.000 de descuento no cabe.
    with pytest.raises(ErrorDeNegocio):
        ContratosRepositorio.actualizar(contrato.id, descuento_mensual=1_200_000)
    with pytest.raises(ErrorDeNegocio):
        ContratosRepositorio.actualizar(contrato.id, fecha_fin=datetime(2037, 1, 1))


def test_descuento_se_resta_antes_del_iva():
    contrato = _contrato("CT-DESC", descuento_mensual=100_000, dia_maximo_pago=15)
    _con_equipo_y_lectura(contrato)
    calculo = calcular_facturacion(contrato.id, PERIODO)
    assert calculo["descuento"] == 100_000
    assert calculo["subtotal"] == 900_000
    assert calculo["valor_iva"] == 171_000
    assert calculo["total_facturado"] == 1_071_000


@pytest.mark.parametrize("fecha, dia, esperada", [
    (datetime(2038, 5, 31), 15, datetime(2038, 6, 15)),
    (datetime(2038, 5, 10), 15, datetime(2038, 5, 15)),
    (datetime(2038, 1, 31), 31, datetime(2038, 2, 28)),
    (datetime(2038, 12, 20), 5, datetime(2039, 1, 5)),
])
def test_fecha_vencimiento_por_dia_maximo_de_pago(fecha, dia, esperada):
    assert fecha_vencimiento_factura(fecha, dia) == esperada
    assert fecha_vencimiento_factura(fecha, None) is None


def test_factura_generada_toma_el_vencimiento_del_contrato():
    contrato = _contrato("CT-VENCE", dia_maximo_pago=15)
    _con_equipo_y_lectura(contrato)
    factura = generar_facturacion(contrato.id, PERIODO, "F-CT-VENCE", datetime(2038, 5, 31), EstadoFactura.PENDIENTE)
    assert factura.fecha_vencimiento == datetime(2038, 6, 15)
    assert factura.subtotal == 1_000_000


def test_detalle_del_contrato():
    contrato = _contrato("CT-FICHA", fecha_fin=datetime(2038, 12, 31), descuento_mensual=50_000,
                         toner_incluido=True, tiempo_respuesta_horas=8)
    _con_equipo_y_lectura(contrato)
    detalle = detalle_contrato(contrato.id, hoy=datetime(2038, 12, 1))
    assert detalle["duracion_meses"] == 12
    assert detalle["dias_para_vencer"] == 30
    assert detalle["valor_mensual"] == {
        "moneda": "COP", "valor_mensual_base": 1_000_000, "otros_cargos_mensuales": 0,
        "descuento_mensual": 50_000, "valor_antes_iva": 950_000, "porcentaje_iva": 19,
        "valor_iva": 180_500, "valor_total": 1_130_500,
    }
    assert detalle["cantidad_equipos"] == 1
    assert detalle["equipos"][0]["modelo"] == "MX-1"
    assert detalle["contrato"]["toner_incluido"] is True
    assert detalle_contrato(999999) is None


def test_api_contrato_completo(client):
    UsuariosRepositorio.agregar(
        nombre_usuario="comercial.contratos@test.com", email="comercial.contratos@test.com",
        rol=RolUsuario.EJECUTIVO_COMERCIAL, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "comercial.contratos@test.com", "contrasena": "Clave123!"})

    base = {
        # Paso 22: el comercial no puede dejarlo activo; lo deja en aprobacion.
        "numero_contrato": "CT-API", "cliente_id": 1, "estado_contrato": "en_aprobacion",
        "tipo_contrato": "outsourcing", "forma_legalizacion": "orden_de_compra",
        "fecha_inicio": "2038-01-01", "fecha_fin": "2038-06-30", "valor_mensual_base": 500000,
        "paginas_bn_incluidas": 1000, "paginas_color_incluidas": 0,
        "valor_pagina_adicional_bn": 30, "valor_pagina_adicional_color": 0,
        "dia_maximo_pago": 10, "preventivo_incluido": "Si", "frecuencia_preventivo": "trimestral",
        "toner_incluido": "No", "tiempo_respuesta_horas": 4,
    }
    creado = client.post("/api/contratos", json=base)
    assert creado.status_code == 200, creado.text
    contrato_id = creado.json()["registro"]["id"]

    detalle = client.get(f"/api/contratos-detalle/{contrato_id}").json()
    assert detalle["duracion_meses"] == 6
    assert detalle["contrato"]["preventivo_incluido"] is True
    assert detalle["contrato"]["toner_incluido"] is False
    assert detalle["contrato"]["dia_maximo_pago"] == 10

    malo = client.post("/api/contratos", json={**base, "numero_contrato": "CT-API-2", "dia_maximo_pago": 40})
    assert malo.status_code == 400
    assert client.get("/api/contratos-detalle/999999").status_code == 404
