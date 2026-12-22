# Actas de instalacion, cambio y retiro (paso 19, seccion 7): PDF para
# imprimir y firmar. El CRUD (crear = hacer el movimiento) va por el generico
# /api/actas de routers/datos.py. Se registra ANTES de routers/datos.py.
import io
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from Persistencia.ActasRepositorio import ActasRepositorio
from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.EquiposRepositorio import EquiposRepositorio
from routers.auth import get_current_user
from seguridad import descarga
from Servicio.reglas_actas import CAMBIO, INSTALACION, RETIRO

router = APIRouter()

TITULOS = {INSTALACION: "Acta de instalacion", CAMBIO: "Acta de cambio de equipo", RETIRO: "Acta de retiro de equipo"}


def _texto(valor):
    if valor is None or valor == "":
        return "-"
    if valor is True:
        return "Si"
    if valor is False:
        return "No"
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y %H:%M")
    return str(valor).replace("_", " ")


def _equipo_texto(equipo_id):
    equipo = EquiposRepositorio.obtener_por_id(equipo_id) if equipo_id else None
    if not equipo:
        return _texto(equipo_id)
    return f"#{equipo.id} · serial {equipo.numero_serie or '-'} · {equipo.marca or ''} {equipo.modelo or ''}".strip()


def filas_acta(acta):
    """Pares (etiqueta, valor) del acta, segun su tipo (seccion 7.1, 7.2 o 7.3)."""
    cliente = ClientesRepositorio.obtener_por_id(acta.cliente_id) if acta.cliente_id else None
    contrato = ContratosRepositorio.obtener_por_id(acta.contrato_id) if acta.contrato_id else None
    filas = [
        ("Numero de acta", acta.numero_acta),
        ("Fecha y hora", acta.fecha_acta),
        ("Cliente", cliente.nombre if cliente else acta.cliente_id),
        ("Contrato", contrato.numero_contrato if contrato else acta.contrato_id),
        ("Sede", acta.sede),
        ("Direccion", acta.direccion),
    ]
    if acta.tipo_acta == INSTALACION:
        filas += [
            ("Equipo instalado", _equipo_texto(acta.equipo_id)),
            ("Contador inicial B/N", acta.contador_bn),
            ("Contador inicial color", acta.contador_color),
            ("Contador inicial escaner", acta.contador_escaner),
            ("Accesorios entregados", acta.accesorios),
            ("Toner entregado", acta.toner_consumibles),
            ("Estado fisico del equipo", acta.estado_fisico),
            ("Pruebas realizadas", acta.pruebas_realizadas),
            ("Capacitacion realizada", acta.capacitacion_realizada),
        ]
    else:
        filas += [
            ("Equipo retirado", _equipo_texto(acta.equipo_id)),
            ("Contador final B/N", acta.contador_bn),
            ("Contador final color", acta.contador_color),
            ("Contador final escaner", acta.contador_escaner),
        ]
        if acta.tipo_acta == CAMBIO:
            filas += [
                ("Equipo instalado", _equipo_texto(acta.equipo_nuevo_id)),
                ("Contador inicial B/N del nuevo", acta.contador_nuevo_bn),
                ("Contador inicial color del nuevo", acta.contador_nuevo_color),
                ("Contador inicial escaner del nuevo", acta.contador_nuevo_escaner),
            ]
        else:
            filas += [
                ("Estado fisico al retiro", acta.estado_fisico),
                ("Accesorios recibidos", acta.accesorios),
                ("Toneres o consumibles recibidos", acta.toner_consumibles),
                ("Recomendacion tecnica posterior", acta.recomendacion_tecnica),
            ]
        filas.append(("Motivo", acta.motivo))
    filas += [
        ("Tecnico responsable", acta.tecnico_responsable),
        ("Persona que entrega" if acta.tipo_acta == RETIRO else "Persona que recibe", acta.persona_cliente),
        ("Cargo", acta.cargo_persona_cliente),
        ("Observaciones", acta.observaciones),
    ]
    return [(etiqueta, _texto(valor)) for etiqueta, valor in filas]


def pdf_acta(acta):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=2 * cm, bottomMargin=2 * cm)
    estilos = getSampleStyleSheet()
    celda = estilos["BodyText"]
    tabla = Table([[etiqueta, Paragraph(escape(valor), celda)] for etiqueta, valor in filas_acta(acta)],
                  colWidths=[6 * cm, 11 * cm])
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d8dee6")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    firmas = Table(
        [["", ""], ["Firma del cliente", "Firma del tecnico"],
         [_texto(acta.firma_cliente), _texto(acta.firma_tecnico)]],
        colWidths=[8.5 * cm, 8.5 * cm], rowHeights=[1.6 * cm, None, None],
    )
    firmas.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (0, 0), 0.8, colors.black),
        ("LINEBELOW", (1, 0), (1, 0), 0.8, colors.black),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    doc.build([
        Paragraph(f"{TITULOS.get(acta.tipo_acta, 'Acta')} - Continental", estilos["Title"]),
        Spacer(1, 8), tabla, Spacer(1, 30), firmas,
    ])
    buffer.seek(0)
    return buffer


@router.get("/api/actas/{acta_id}/pdf")
async def descargar_acta_pdf(acta_id: int, usuario=Depends(get_current_user)):
    acta = ActasRepositorio.obtener_por_id(acta_id)
    if acta is None:
        raise HTTPException(status_code=404, detail="Acta no encontrada")
    return StreamingResponse(
        pdf_acta(acta), media_type="application/pdf",
        headers=descarga(f"{acta.numero_acta or f'acta_{acta.id}'}.pdf"),
    )
