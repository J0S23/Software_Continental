# Pruebas del paso 23 (Etapa E): llaves foraneas reales, dinero en Numeric,
# periodo numerico y limpieza de tablas/columnas viejas. La migracion se
# prueba aparte (arriba/abajo con datos en SQLite y Postgres).
from datetime import datetime

import pytest
from passlib.context import CryptContext

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.enums import EstadoAprobacion, EstadoFactura, RolUsuario, TipoCliente, EstadoCliente
from Modulos.Lecturas import Lecturas
from Modulos.periodo import numero_periodo, texto_periodo
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from catalogo_modelos import CATALOGO_DATOS


def _login_admin(client):
    email = "admin.calidad23@test.com"
    if not UsuariosRepositorio.obtener_por_email(email):
        UsuariosRepositorio.agregar(nombre_usuario=email, email=email, rol=RolUsuario.ADMINISTRADOR_GENERAL,
                                    estado="Activo", password_hash=CryptContext(schemes=["bcrypt"]).hash("Clave123!"),
                                    estado_aprobacion=EstadoAprobacion.APROBADO)
    assert client.post("/auth/login", json={"email": email, "contrasena": "Clave123!"}).status_code == 200


def _cliente(codigo):
    return ClientesRepositorio.agregar(
        tipo_cliente=TipoCliente.EMPRESA_PRIVADA, estado_cliente=EstadoCliente.ACTIVO,
        condicion_pago="Credito 30 dias", estado_cartera_cliente="Al dia",
        nombre=f"Cliente {codigo}", cliente_id=codigo,
    )


def _contrato(numero, cliente_id):
    return ContratosRepositorio.agregar(
        numero_contrato=numero, cliente_id=cliente_id, estado_contrato="activo", tipo_contrato="renta_mensual",
        forma_legalizacion="contrato_firmado", fecha_inicio=datetime(2050, 1, 1), fecha_fin=datetime(2050, 12, 31),
        valor_mensual_base=100_000, paginas_bn_incluidas=0, paginas_color_incluidas=0,
        valor_pagina_adicional_bn=12.3456, valor_pagina_adicional_color=0,
    )


# --- Periodo numerico ---------------------------------------------------

def test_periodo_numerico():
    assert numero_periodo("03-2026") == numero_periodo("2026-3") == numero_periodo("3/2026") == 202603
    assert numero_periodo("") is None and texto_periodo(202511) == "11-2025"
    with pytest.raises(ErrorDeNegocio):
        numero_periodo("13-2026")

    equipo = EquiposRepositorio.agregar(numero_serie="CAL-EQ-1", tipo_equipo="impresora", tecnologia="laser",
                                        color="No", estado_equipo="disponible", estado_tecnico="bueno")
    nueva = LecturasRepositorio.agregar(equipo_id=equipo.id, periodo="2050-2", medio_lectura="foto",
                                        contador_bn=10, responsable_lectura="Ana")
    vieja = LecturasRepositorio.agregar(equipo_id=equipo.id, periodo="11-2049", medio_lectura="foto",
                                        contador_bn=5, responsable_lectura="Ana")
    assert (nueva.periodo, nueva.periodo_num) == ("02-2050", 205002)
    LecturasRepositorio.actualizar(vieja.id, periodo="12-2049")
    assert LecturasRepositorio.obtener_por_id(vieja.id).periodo_num == 204912

    # Ordenar por periodo_num pone diciembre de 2049 antes que febrero de 2050
    # (como texto, "02-2050" quedaba antes que "12-2049").
    ids = [l.id for l in LecturasRepositorio.obtener_por_estado(nueva.estado_lectura) if l.id in (nueva.id, vieja.id)]
    assert ids == [vieja.id, nueva.id]

    with pytest.raises(ErrorDeNegocio):
        Lecturas(equipo_id=equipo.id, periodo="sin periodo")


# --- Dinero en Numeric --------------------------------------------------

def test_dinero_se_guarda_exacto():
    cliente = _cliente("CAL-DIN")
    contrato = _contrato("CAL-DIN-1", cliente.id)
    factura = FacturacionRepositorio.agregar(
        periodo="01-2050", cliente_id=cliente.id, contrato_id=contrato.id, numero_factura="CAL-F-1",
        fecha_factura=datetime(2050, 1, 31), estado_factura=EstadoFactura.PENDIENTE,
        valor_mensual_base=0.1, otros_cargos=0.2, porcentaje_iva=0,
    )
    guardada = FacturacionRepositorio.obtener_por_id(factura.id)
    assert guardada.subtotal == 0.3 and isinstance(guardada.subtotal, float)
    # El precio por pagina guarda 4 decimales.
    assert ContratosRepositorio.obtener_por_id(contrato.id).valor_pagina_adicional_bn == 12.3456


# --- Llaves foraneas ----------------------------------------------------

def test_no_se_guarda_una_referencia_inexistente(client):
    _login_admin(client)
    respuesta = client.post("/api/contratos", json={
        "numero_contrato": "CAL-FK-1", "cliente_id": 99_999_999, "estado_contrato": "en_aprobacion",
        "tipo_contrato": "outsourcing", "forma_legalizacion": "orden_de_compra",
        "fecha_inicio": "2050-01-01", "fecha_fin": "2050-06-30", "valor_mensual_base": 1,
        "paginas_bn_incluidas": 0, "paginas_color_incluidas": 0,
        "valor_pagina_adicional_bn": 0, "valor_pagina_adicional_color": 0, "dia_maximo_pago": 10,
    })
    assert respuesta.status_code == 400
    assert "No existe el cliente con id 99999999" in respuesta.json()["detail"]

    # Aunque se salte la validacion (escritura directa), la base no lo deja.
    with pytest.raises(Exception):
        _contrato("CAL-FK-2", 99_999_998)


def test_no_se_borra_lo_que_otros_usan(client):
    _login_admin(client)
    cliente = _cliente("CAL-BOR")
    contrato = _contrato("CAL-BOR-1", cliente.id)
    respuesta = client.delete(f"/api/clientes/{cliente.id}")
    assert respuesta.status_code == 400
    assert "No se puede eliminar el cliente" in respuesta.json()["detail"] and "Contratos" in respuesta.json()["detail"]
    assert ClientesRepositorio.obtener_por_id(cliente.id) is not None

    factura = FacturacionRepositorio.agregar(
        periodo="02-2050", cliente_id=cliente.id, contrato_id=contrato.id, numero_factura="CAL-F-2",
        fecha_factura=datetime(2050, 2, 28), estado_factura=EstadoFactura.PENDIENTE, valor_mensual_base=1000,
    )
    PagosRepositorio.agregar(factura_id=factura.id, valor=500, fecha_pago=datetime(2050, 3, 1))
    assert client.delete(f"/api/facturacion/{factura.id}").status_code == 400

    # La lectura que cobro una factura no impide borrarla: queda sin factura.
    otra = FacturacionRepositorio.agregar(
        periodo="03-2050", cliente_id=cliente.id, contrato_id=contrato.id, numero_factura="CAL-F-3",
        fecha_factura=datetime(2050, 3, 31), estado_factura=EstadoFactura.PENDIENTE, valor_mensual_base=1000,
    )
    equipo = EquiposRepositorio.agregar(numero_serie="CAL-EQ-2", tipo_equipo="impresora", tecnologia="laser",
                                        color="No", estado_equipo="disponible", estado_tecnico="bueno")
    lectura = LecturasRepositorio.agregar(equipo_id=equipo.id, periodo="03-2050", medio_lectura="foto",
                                          contador_bn=1, responsable_lectura="Ana")
    db = SessionLocal()
    try:
        db.get(Lecturas, lectura.id).factura_id = otra.id  # lo hace el flujo de facturacion
        db.commit()
    finally:
        db.close()
    assert client.delete(f"/api/facturacion/{otra.id}").status_code == 200
    assert LecturasRepositorio.obtener_por_id(lectura.id).factura_id is None


# --- Limpieza -----------------------------------------------------------

def test_tablas_y_columnas_viejas_ya_no_estan(client):
    _login_admin(client)
    assert "insumos" not in CATALOGO_DATOS and "cambios_retiros" not in CATALOGO_DATOS
    assert client.get("/api/insumos").status_code in (400, 404)
    campos = [c["nombre"] for c in CATALOGO_DATOS["tipos_insumo"]["campos"]]
    assert "costo_unitario" in campos and "precio" not in campos

    db = SessionLocal()
    try:
        from Modulos.Servicio import Servicio
        assert not hasattr(Servicio, "falla_reportada") and not hasattr(Servicio, "estado_caso")
    finally:
        db.close()
