# Pruebas de clientes con datos completos, contactos y resumen financiero
# (Etapa C, paso 13: seccion 3 del documento).
from datetime import datetime, timedelta

import pytest
from passlib.context import CryptContext

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Facturacion import Facturacion
from Modulos.enums import EstadoAprobacion, EstadoCliente, EstadoFactura, RolUsuario, TipoCliente
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContactosClienteRepositorio import ContactosClienteRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.Alertas import _alertas_cartera
from Servicio.resumen_cliente import resumen_financiero_cliente


def _cliente(codigo, **extra):
    return ClientesRepositorio.agregar(
        tipo_cliente=TipoCliente.EMPRESA_PRIVADA, estado_cliente=EstadoCliente.ACTIVO,
        condicion_pago="Credito 30 dias", estado_cartera_cliente="Al dia",
        nombre=f"Razon {codigo}", cliente_id=codigo, **extra,
    )


def _factura(cliente_id, numero, total, fecha, vence):
    db = SessionLocal()
    try:
        factura = Facturacion(
            periodo="01-2037", cliente_id=cliente_id, contrato_id=None, numero_factura=numero,
            subtotal=total, total_facturado=total, fecha_factura=fecha, fecha_vencimiento=vence,
            estado_factura=EstadoFactura.PENDIENTE,
        )
        db.add(factura)
        db.commit()
        db.refresh(factura)
        return factura
    finally:
        db.close()


def test_cliente_guarda_los_datos_nuevos_de_la_seccion_3():
    cliente = _cliente("CC-1", nombre_comercial="Comercial SAS", digito_verificacion="7",
                       sector_economico="Salud", pagina_web="https://ejemplo.co",
                       cupo_credito=5_000_000, responsable_cartera="Ana")
    guardado = ClientesRepositorio.obtener_por_id(cliente.id)
    assert guardado.nombre_comercial == "Comercial SAS"
    assert guardado.cupo_credito == 5_000_000
    with pytest.raises(ErrorDeNegocio):
        _cliente("CC-NEG", cupo_credito=-1)


def test_solo_un_contacto_principal_por_cliente():
    cliente = _cliente("CC-2")
    primero = ContactosClienteRepositorio.agregar(cliente_id=cliente.id, nombre="Ana",
                                                  tipo_contacto="financiero", contacto_principal=True)
    segundo = ContactosClienteRepositorio.agregar(cliente_id=cliente.id, nombre="Luis",
                                                  tipo_contacto="tecnico", contacto_principal=True)

    contactos = ContactosClienteRepositorio.obtener_por_cliente(cliente.id)
    assert [c.nombre for c in contactos] == ["Luis", "Ana"]  # el principal primero
    assert [c.contacto_principal for c in contactos] == [True, False]

    ContactosClienteRepositorio.actualizar(primero.id, contacto_principal=True)
    principales = [c.id for c in ContactosClienteRepositorio.obtener_por_cliente(cliente.id) if c.contacto_principal]
    assert principales == [primero.id]
    assert segundo.id not in principales


@pytest.mark.parametrize("datos, mensaje", [
    ({"cliente_id": 999999, "nombre": "X"}, "no existe"),
    ({"nombre": "X", "tipo_contacto": "jefe"}, "Tipo de contacto"),
    ({"nombre": "X", "correo": "sin-arroba"}, "correo"),
])
def test_contacto_invalido_se_rechaza(datos, mensaje):
    cliente = _cliente(f"CC-INV-{mensaje[:3]}")
    datos = {"cliente_id": cliente.id, **datos}
    with pytest.raises(ErrorDeNegocio, match=mensaje):
        ContactosClienteRepositorio.agregar(**datos)


def test_resumen_financiero_con_historial_de_pagos():
    hoy = datetime(2037, 6, 1)
    cliente = _cliente("CC-3", cupo_credito=100000)
    ContactosClienteRepositorio.agregar(cliente_id=cliente.id, nombre="Pagos SAS", contacto_principal=True)
    a_tiempo = _factura(cliente.id, "CC3-1", 50000, datetime(2037, 1, 1), datetime(2037, 1, 31))
    tarde = _factura(cliente.id, "CC3-2", 50000, datetime(2037, 2, 1), datetime(2037, 2, 28))
    _factura(cliente.id, "CC3-3", 150000, datetime(2037, 4, 1), datetime(2037, 4, 30))  # vencida
    PagosRepositorio.agregar(factura_id=a_tiempo.id, valor=50000, fecha_pago=datetime(2037, 1, 21))  # 20 dias
    PagosRepositorio.agregar(factura_id=tarde.id, valor=50000, fecha_pago=datetime(2037, 3, 13))  # 40 dias

    r = resumen_financiero_cliente(cliente.id, hoy=hoy)

    assert r["saldo_total_pendiente"] == 150000
    assert r["facturas_vencidas"] == 1
    assert r["dias_mora_max"] == 32
    assert r["dias_promedio_pago"] == 30
    assert r["porcentaje_pagadas_a_tiempo"] == 50
    assert r["comportamiento_pago"] == "moroso"
    assert r["excede_cupo"] is True and r["cupo_disponible"] == -50000
    assert r["contacto_principal"] == "Pagos SAS"
    assert [h["pagada_a_tiempo"] for h in r["historial_pagos"]] == [False, True]

    alertas = _alertas_cartera(hoy)
    assert any(a["tipo"] == "cliente_excede_cupo" and a["referencia_id"] == cliente.id for a in alertas)


def test_cliente_sin_facturas_no_tiene_historial():
    cliente = _cliente("CC-4")
    r = resumen_financiero_cliente(cliente.id)
    assert r["comportamiento_pago"] == "sin historial"
    assert r["dias_promedio_pago"] is None and r["saldo_total_pendiente"] == 0
    assert resumen_financiero_cliente(999999) is None


def test_api_contactos_y_resumen(client):
    cliente = _cliente("CC-API")
    UsuariosRepositorio.agregar(
        nombre_usuario="comercial.contactos@test.com", email="comercial.contactos@test.com",
        rol=RolUsuario.EJECUTIVO_COMERCIAL, estado="Activo",
        password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": "comercial.contactos@test.com", "contrasena": "Clave123!"})

    creado = client.post("/api/contactos_cliente", json={
        "cliente_id": cliente.id, "nombre": "Marta", "tipo_contacto": "compras", "contacto_principal": "Si",
    })
    assert creado.status_code == 200
    malo = client.post("/api/contactos_cliente", json={"cliente_id": cliente.id, "nombre": "X", "correo": "mal"})
    assert malo.status_code == 400

    resumen = client.get(f"/api/cartera-calculada/clientes/{cliente.id}")
    assert resumen.status_code == 200
    assert resumen.json()["resumen"]["contacto_principal"] == "Marta"
    assert client.get("/api/cartera-calculada/clientes/999999").status_code == 404
