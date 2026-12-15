# Pruebas de multiempresa (Etapa B, paso 7).
from datetime import datetime

from base_de_datos import SessionLocal
from Modulos.ContratoEquipo import ContratoEquipo
from Modulos.Contratos import Contratos
from Modulos.Equipos import Equipos
from Modulos.Lecturas import Lecturas
from Modulos.enums import EmpresaFacturadora, EstadoFactura
from Servicio.FacturacionAutomatica import generar_facturacion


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


def _contrato_de(numero, empresa):
    (contrato,) = _guardar(Contratos(
        numero_contrato=numero, cliente_id=1, estado_contrato="activo",
        fecha_inicio=datetime(2026, 1, 1), valor_mensual_base=100000,
        empresa_facturadora=empresa,
    ))
    (equipo,) = _guardar(Equipos(numero_serie=f"SER-{numero}", estado_equipo="instalado"))
    _guardar(ContratoEquipo(contrato_id=contrato.id, equipo_id=equipo.id, contador_inicial_bn=0))
    _guardar(Lecturas(
        equipo_id=equipo.id, contrato_id=contrato.id, periodo="05-2027",
        medio_lectura="presencial", estado_lectura="validada",
        contador_bn=100, fecha_lectura=datetime(2027, 6, 1),
    ))
    return contrato


def test_existe_asesorias_y_servicios_continental():
    assert EmpresaFacturadora("Asesorías y Servicios Continental")


def test_factura_toma_la_empresa_del_contrato():
    contrato = _contrato_de("ME-1", EmpresaFacturadora.ASESORIAS_SERVICIOS_CONTINENTAL)

    factura = generar_facturacion(
        contrato.id, "05-2027", numero_factura="F-ME-1",
        fecha_factura=datetime(2027, 6, 2), estado_factura=EstadoFactura.PENDIENTE,
    )

    assert factura.empresa_factura == EmpresaFacturadora.ASESORIAS_SERVICIOS_CONTINENTAL


def test_empresa_elegida_al_generar_gana_sobre_la_del_contrato():
    contrato = _contrato_de("ME-2", EmpresaFacturadora.ASESORIAS_SERVICIOS_CONTINENTAL)

    factura = generar_facturacion(
        contrato.id, "05-2027", numero_factura="F-ME-2",
        fecha_factura=datetime(2027, 6, 2), estado_factura=EstadoFactura.PENDIENTE,
        empresa_factura=EmpresaFacturadora.CONTINENTAL_LTDA,
    )

    assert factura.empresa_factura == EmpresaFacturadora.CONTINENTAL_LTDA
