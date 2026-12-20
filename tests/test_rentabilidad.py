# Pruebas de rentabilidad completa por contrato y por mes (Etapa B, paso 10).
import json
from datetime import datetime

from passlib.context import CryptContext

from base_de_datos import SessionLocal
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Costos import Costos
from Modulos.Equipos import Equipos
from Modulos.Facturacion import Facturacion
from Modulos.Lecturas import Lecturas
from Modulos.enums import EstadoAprobacion, EstadoFactura, RolUsuario, TipoCosto
from Persistencia.RentabilidadRepositorio import RentabilidadRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Servicio.RentabilidadAutomatica import calcular_mes, calcular_rentabilidad, clasificar
from tests.conftest import asegurar_referencias, asegurar_referencias_de

contexto_password = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _guardar(*objetos):
    asegurar_referencias_de(*objetos)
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


def _contrato(numero, periodo, paginas_bn=1500, ingreso=200000, costos=None, anulada=False):
    """Contrato con una lectura de 'paginas_bn' en el periodo, una factura de
    'ingreso' (subtotal, + 19% IVA aparte) y los costos {tipo: valor}."""
    (contrato,) = _guardar(Contratos(
        numero_contrato=numero, cliente_id=900, estado_contrato="activo",
        fecha_inicio=datetime(2026, 1, 1), valor_mensual_base=100000,
    ))
    (equipo,) = _guardar(Equipos(numero_serie=f"SER-{numero}", estado_equipo="instalado"))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, contador_inicial_bn=0))
    if paginas_bn is not None:
        _guardar(Lecturas(
            equipo_id=equipo.id, contrato_id=contrato.id, periodo=periodo,
            medio_lectura="presencial", estado_lectura="validada", contador_bn=paginas_bn,
        ))
    if ingreso:
        _guardar(Facturacion(
            periodo=periodo, cliente_id=900, contrato_id=contrato.id, numero_factura=f"F-{numero}",
            subtotal=ingreso, porcentaje_iva=19, valor_iva=ingreso * 0.19, total_facturado=ingreso * 1.19,
            estado_factura=EstadoFactura.ANULADA if anulada else EstadoFactura.PENDIENTE,
        ))
    for tipo, valor in (costos or {}).items():
        _costo(contrato.id, periodo, tipo, valor)
    return contrato


def _costo(contrato_id, periodo, tipo, valor):
    _guardar(Costos(
        periodo=periodo, cliente_id=900, contrato_id=contrato_id, tipo_costo=tipo,
        descripcion="prueba", valor_total=valor,
    ))


def test_clasificacion_por_margen():
    assert clasificar(100, 40, 40, 15, 30) == "alta"
    assert clasificar(100, 20, 20, 15, 30) == "media"
    assert clasificar(100, 10, 10, 15, 30) == "baja"
    assert clasificar(100, -5, -5, 15, 30) == "perdida"
    assert clasificar(0, -50, 0, 15, 30) == "perdida"  # costos sin factura
    assert clasificar(0, 0, 0, 15, 30) == "sin_datos"


def test_rentabilidad_con_desglose_y_valores_por_pagina():
    contrato = _contrato("R-1", "06-2033", costos={TipoCosto.TONER: 30000, TipoCosto.REPUESTO: 20000})

    r = calcular_rentabilidad(contrato.id, "06-2033")

    assert r["ingreso_total"] == 200000  # sin el IVA
    assert r["costo_total"] == 50000
    assert r["utilidad_bruta"] == 150000
    assert r["margen"] == 75
    assert r["costos_por_tipo"] == {"toner": 30000, "repuesto": 20000}
    assert r["paginas_producidas"] == 1500
    assert r["ingreso_por_pagina"] == round(200000 / 1500, 2)
    assert r["costo_por_pagina"] == round(50000 / 1500, 2)
    assert r["clasificacion"] == "alta"


def test_factura_anulada_no_cuenta_y_sin_lectura_no_hay_valor_por_pagina():
    contrato = _contrato("R-2", "06-2033", paginas_bn=None, anulada=True,
                         costos={TipoCosto.MANO_OBRA: 10000})

    r = calcular_rentabilidad(contrato.id, "06-2033")

    assert r["ingreso_total"] == 0
    assert r["clasificacion"] == "perdida"
    assert r["paginas_producidas"] is None
    assert r["costo_por_pagina"] is None


def test_margen_minimo_configurable_cambia_la_clasificacion():
    # Margen del 20%: con minimo 15 es "media"; con minimo 25 es "baja".
    contrato = _contrato("R-3", "06-2033", costos={TipoCosto.TONER: 160000})

    assert calcular_rentabilidad(contrato.id, "06-2033")["clasificacion"] == "media"
    assert calcular_rentabilidad(contrato.id, "06-2033", margen_minimo=25)["clasificacion"] == "baja"


def test_calcular_mes_guarda_omite_y_recalcula():
    contrato = _contrato("R-4", "07-2033", costos={TipoCosto.TONER: 50000})

    previo = calcular_mes("07-2033")
    assert contrato.id in [c["contrato_id"] for c in previo["contratos"]]
    assert not RentabilidadRepositorio.obtener_por_contrato(contrato.id, "07-2033")  # no guarda

    primero = calcular_mes("07-2033", guardar=True)
    assert primero["creados"] >= 1
    (registro,) = RentabilidadRepositorio.obtener_por_contrato(contrato.id, "07-2033")
    assert registro.clasificacion == "alta"
    assert json.loads(registro.desglose_costos) == {"toner": 50000}

    # Llega un costo tarde: sin recalcular no se toca; con recalcular se actualiza.
    _costo(contrato.id, "07-2033", TipoCosto.REPARACION_MAYOR, 180000)
    assert calcular_mes("07-2033", guardar=True)["omitidos"] >= 1
    assert RentabilidadRepositorio.obtener_por_contrato(contrato.id, "07-2033")[0].costos == 50000

    calcular_mes("07-2033", guardar=True, recalcular=True)
    (registro,) = RentabilidadRepositorio.obtener_por_contrato(contrato.id, "07-2033")
    assert registro.costos == 230000
    assert registro.clasificacion == "perdida"


def _login(client, email, rol):
    UsuariosRepositorio.agregar(
        nombre_usuario=email, email=email, rol=rol, estado="Activo",
        password_hash=contexto_password.hash("Clave123!"),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    client.post("/auth/login", json={"email": email, "contrasena": "Clave123!"})


def test_api_calcular_mes_respeta_permisos(client):
    # Un solo login: /auth/login tiene limite de 10 intentos por minuto y la
    # suite completa ya hace varios.
    _contrato("R-5", "08-2033", costos={TipoCosto.TONER: 10000})
    # Paso 22: leer rentabilidad es de roles gerenciales; Gerencia lee pero
    # no calcula (escribir es de Subgerencia financiera).
    _login(client, "gerencia.rentabilidad@test.com", RolUsuario.GERENCIA)

    previo = client.get("/api/rentabilidad-calculada/08-2033")
    assert previo.status_code == 200
    assert previo.json()["resumen"]["por_clasificacion"]["alta"] >= 1
    assert client.post("/api/rentabilidad-calculada/08-2033", json={}).status_code == 403
    assert client.get("/api/rentabilidad-calculada/13-2033").status_code == 400  # periodo invalido
