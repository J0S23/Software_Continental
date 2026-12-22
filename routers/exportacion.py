#DECISION DE DISEÑO: Se separan dos tipos de exportacion en este mismo router:
#  1. Informes calculados (general/cliente/equipo/cartera/tecnico): PDF con
#     reportlab (ya existia) + Excel con openpyxl (nuevo). Cada uno arma su
#     propio documento porque la forma de cada informe es distinta
#     (indicador/valor vs listas de sub-registros).
#  2. Exportador GENERICO de bases completas (seccion 23: "descargar base de
#     clientes/contratos/lecturas/rentabilidad"): reutiliza la capa de datos
#     generica (catalogo_modelos + servicios_datos) para volcar CUALQUIER
#     tipo del catalogo a Excel sin logica especifica por modulo -- exactamente
#     la idea que ya estaba anotada en este archivo antes de implementarla.

import io
from datetime import datetime

from typing import Optional
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, ListFlowable, ListItem,
)

from catalogo_modelos import obtener_configuracion_tipo
from Modulos.Permisos import verificar_permiso_exportar, verificar_permiso_informes
from routers.auth import get_current_user
from seguridad import descarga
from servicios_datos import listar_registros, obtener_campos, obtener_modelo, serializar
from Servicio.comparativos import comparativo, rankings
from Servicio.Informes_mensuales import (
    informe_general,
    informe_por_cliente,
    informe_por_equipo,
    informe_cartera,
    informe_tecnico,
)

router = APIRouter()


def _moneda(valor):
    if valor is None:
        return "N/D"
    return f"$ {valor:,.0f}".replace(",", ".")


def _porcentaje(valor):
    return f"{valor:.1f}%" if valor is not None else "N/D"


# ============================= PDF: informes =============================

def _tabla_indicadores(filas):
    tabla = Table(filas, colWidths=[9 * cm, 6 * cm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263445")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d8dee6")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tabla


def _tabla_lista(encabezados, filas, anchos=None):
    """Tabla generica para PDFs con varias filas de datos (cartera/tecnico),
    a diferencia de _tabla_indicadores que es siempre 'indicador: valor'."""
    tabla = Table([encabezados] + filas, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263445")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d8dee6")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return tabla


def _doc_base(horizontal=False):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(letter) if horizontal else letter, topMargin=2 * cm, bottomMargin=2 * cm,
        **({"leftMargin": 1.5 * cm, "rightMargin": 1.5 * cm} if horizontal else {}),
    )
    return buffer, doc


def _pdf_informe_general(periodo, datos):
    buffer, doc = _doc_base()
    estilos = getSampleStyleSheet()
    story = [
        Paragraph("Informe Mensual General - Continental", estilos["Title"]),
        Paragraph(f"Periodo: {periodo}", estilos["Normal"]),
        Paragraph(f"Generado: {datetime.utcnow().strftime('%d/%m/%Y %H:%M')} UTC", estilos["Normal"]),
        Spacer(1, 16),
    ]

    filas = [
        ["Indicador", "Valor"],
        ["Contratos activos", datos["total_contratos"]],
        ["Clientes", datos["total_clientes"]],
        ["Equipos", datos["total_equipos"]],
        ["Facturado del mes", _moneda(datos["facturado_mes"])],
        ["Facturado fijo", _moneda(datos["facturado_fijo"])],
        ["Facturado por adicionales", _moneda(datos["facturado_adicionales"])],
        ["Recaudado del mes", _moneda(datos["recaudado_mes"])],
        ["Cartera pendiente", _moneda(datos["cartera_pendiente"])],
        ["Costos del mes", _moneda(datos["costos_mes"])],
        ["Utilidad bruta", _moneda(datos["utilidad_bruta"])],
        ["Margen promedio", _porcentaje(datos["margen_promedio"])],
        ["Toneres entregados", datos["toneres_entregados"] if datos["toneres_entregados"] is not None else "N/D"],
        ["Preventivos programados", datos["preventivos_del_mes"]],
        ["Preventivos realizados", datos["preventivos_realizados"]],
        ["Correctivos del mes", datos["correctivos_del_mes"] if datos["correctivos_del_mes"] is not None else "N/D"],
        ["Contratos por vencer (60 dias)", datos["contratos_por_vencer"]],
        ["Clientes en mora", datos["clientes_en_mora"]],
        ["Equipos con fallas recurrentes", datos["equipos_fallas_recurrentes"]],
        ["Paginas producidas", datos["paginas_producidas"]],
        ["Paginas adicionales", datos["paginas_adicionales"]],
        ["Contratos con baja rentabilidad", datos["contratos_baja_rentabilidad"]],
    ]
    if datos.get("empresa"):
        story.insert(2, Paragraph(f"Empresa: {datos['empresa']}", estilos["Normal"]))
    story.append(_tabla_indicadores(filas))
    story.append(Spacer(1, 20))

    story.append(Paragraph("Recomendaciones", estilos["Heading2"]))
    if datos["recomendaciones"]:
        items = [ListItem(Paragraph(r, estilos["Normal"])) for r in datos["recomendaciones"]]
        story.append(ListFlowable(items, bulletType="bullet"))
    else:
        story.append(Paragraph("Sin recomendaciones para este periodo.", estilos["Normal"]))

    doc.build(story)
    buffer.seek(0)
    return buffer


def _pdf_informe_cliente(periodo, cliente_id, datos):
    buffer, doc = _doc_base()
    estilos = getSampleStyleSheet()
    story = [
        Paragraph(f"Informe por Cliente #{cliente_id}", estilos["Title"]),
        Paragraph(f"Periodo: {periodo}", estilos["Normal"]),
        Spacer(1, 16),
    ]

    filas = [
        ["Indicador", "Valor"],
        ["Estado del cliente", datos["estado_general"] or "N/D"],
        ["Contratos activos", datos["contratos_activos"]],
        ["Equipos instalados", datos["equipos_instalados"] if datos["equipos_instalados"] is not None else "N/D"],
        ["Valor mensual contratado", _moneda(datos["valor_mensual_contratado"])],
        ["Consumo del mes", datos["consumo"]],
        ["Paginas incluidas", datos["paginas_incluidas"]],
        ["Paginas adicionales", datos["paginas_adicionales"]],
        ["Facturado", _moneda(datos["facturado"])],
        ["Pagado", _moneda(datos["pagado"])],
        ["Saldo pendiente", _moneda(datos["saldo"])],
        ["Costos", _moneda(datos["costos"])],
        ["Utilidad", _moneda(datos["utilidad"])],
        ["Margen", _porcentaje(datos["margen"])],
        ["Novedades tecnicas", Paragraph(escape(datos["novedades_tecnicas"]), estilos["Normal"])],
    ]
    story.append(_tabla_indicadores(filas))

    doc.build(story)
    buffer.seek(0)
    return buffer


def _filas_informe_equipo(datos, moneda=lambda v: v, porcentaje=lambda v: v, vacio=None):
    """Seccion 16.3, las mismas filas para el PDF (con formato) y el Excel (valores)."""
    def valor(clave, formato=lambda v: v):
        return formato(datos[clave]) if datos[clave] not in (None, "") else vacio

    return [
        ["Codigo interno", valor("codigo")],
        ["Marca", valor("marca")],
        ["Modelo", valor("modelo")],
        ["Numero de serie", valor("numero_serie")],
        ["Cliente actual", valor("cliente_id")],
        ["Contrato actual", valor("contrato_id")],
        ["Contador actual B/N", valor("contador_actual_bn")],
        ["Contador actual color", valor("contador_actual_color")],
        ["Consumo mensual B/N", valor("consumo_mensual_bn")],
        ["Consumo mensual color", valor("consumo_mensual_color")],
        ["Ingreso generado (sin IVA)", valor("ingreso_generado", moneda)],
        ["Costos directos", valor("costos", moneda)],
        ["Costo total (con su parte del contrato)", valor("costo_total", moneda)],
        ["Utilidad", valor("utilidad", moneda)],
        ["Rentabilidad (%)", valor("rentabilidad", porcentaje)],
        ["Fallas del mes", valor("numero_fallas")],
        ["Preventivos realizados", valor("mantenimientos_preventivos")],
        ["Estado tecnico", valor("estado_tecnico")],
        ["Recomendacion", valor("recomendacion")],
    ]


def _pdf_informe_equipo(periodo, equipo_id, datos):
    buffer, doc = _doc_base()
    estilos = getSampleStyleSheet()
    story = [
        Paragraph(f"Informe por Equipo #{equipo_id}", estilos["Title"]),
        Paragraph(f"Periodo: {periodo}", estilos["Normal"]),
        Spacer(1, 16),
    ]

    filas = [["Indicador", "Valor"]] + _filas_informe_equipo(datos, _moneda, _porcentaje, "N/D")
    story.append(_tabla_indicadores(filas))

    doc.build(story)
    buffer.seek(0)
    return buffer


ENCABEZADOS_CARTERA = [
    "Cliente", "Emitidas", "Pagadas", "Vencidas", "Saldo", "Mora (d)", "Estado",
    "Compromisos", "Responsable", "Recomendacion",
]


def _texto_compromisos(c):
    texto = f"{c['compromisos_pago']} vigente(s)"
    return texto + (f", {c['compromisos_incumplidos']} incumplido(s)" if c["compromisos_incumplidos"] else "")


def _pdf_informe_cartera(periodo, datos):
    buffer, doc = _doc_base(horizontal=True)
    estilos = getSampleStyleSheet()
    celda = ParagraphStyle("celda", parent=estilos["Normal"], fontSize=8, leading=9.5)
    story = [
        Paragraph("Informe de Cartera - Continental", estilos["Title"]),
        Paragraph(f"Periodo: {periodo}", estilos["Normal"]),
        Spacer(1, 16),
    ]

    encabezados = ENCABEZADOS_CARTERA
    filas = [
        [
            c["cliente_id"], c["facturas_emitidas"], c["facturas_pagadas"], c["facturas_vencidas"],
            _moneda(c["saldo_pendiente"]), c["dias_mora_max"], c["estado"],
            _texto_compromisos(c), Paragraph(escape(c["responsable_seguimiento"] or "N/D"), celda),
            Paragraph(escape(c["recomendacion"]), celda),
        ]
        for c in datos["clientes"]
    ]

    if filas:
        story.append(_tabla_lista(encabezados, filas, [40, 44, 42, 46, 74, 40, 88, 62, 90, 160]))
    else:
        story.append(Paragraph("Sin facturas registradas para este periodo.", estilos["Normal"]))

    doc.build(story)
    buffer.seek(0)
    return buffer


def _pdf_informe_tecnico(periodo, datos):
    buffer, doc = _doc_base()
    estilos = getSampleStyleSheet()
    story = [
        Paragraph("Informe Tecnico - Continental", estilos["Title"]),
        Paragraph(f"Periodo: {periodo}", estilos["Normal"]),
        Spacer(1, 16),
    ]

    filas_indicadores = [
        ["Indicador", "Valor"],
        ["Correctivos del mes", datos["correctivos_del_mes"]],
        ["Tiempo promedio de respuesta (dias)", round(datos["tiempo_promedio_respuesta"], 1) if datos["tiempo_promedio_respuesta"] is not None else "N/D"],
        ["Tiempo promedio de solucion (dias)", round(datos["tiempo_promedio_solucion"], 1) if datos["tiempo_promedio_solucion"] is not None else "N/D"],
    ] + _filas_tiempos_servicio(datos, "N/D")
    for estado, cantidad in datos["preventivos_por_estado"].items():
        filas_indicadores.append([f"Preventivos '{estado}'", cantidad])
    story.append(_tabla_indicadores(filas_indicadores))
    story.append(Spacer(1, 20))

    if datos["equipos_con_mas_fallas"]:
        story.append(Paragraph("Equipos con mas fallas", estilos["Heading2"]))
        filas = [[str(e["equipo_id"]), str(e["fallas"])] for e in datos["equipos_con_mas_fallas"]]
        story.append(_tabla_lista(["Equipo", "Fallas"], filas))
        story.append(Spacer(1, 16))

    if datos["repuestos_mas_usados"]:
        story.append(Paragraph("Repuestos mas usados", estilos["Heading2"]))
        filas = [[r["descripcion"], str(r["cantidad"])] for r in datos["repuestos_mas_usados"]]
        story.append(_tabla_lista(["Repuesto", "Cantidad"], filas))

    doc.build(story)
    buffer.seek(0)
    return buffer


def _filas_tiempos_servicio(datos, vacio):
    # Paso 17: tiempos en horas y cumplimiento contra lo comprometido en los contratos.
    t = datos.get("tiempos_servicio") or {}

    def valor(clave):
        return t.get(clave) if t.get(clave) is not None else vacio

    return [
        ["Tiempo promedio de respuesta (horas)", valor("tiempo_promedio_respuesta_horas")],
        ["Tiempo promedio de solucion (horas)", valor("tiempo_promedio_solucion_horas")],
        ["Cumplimiento de respuesta (%)", valor("cumplimiento_respuesta_porcentaje")],
        ["Cumplimiento de solucion (%)", valor("cumplimiento_solucion_porcentaje")],
        ["Correctivos abiertos fuera de tiempo", t.get("abiertos_vencidos", 0)],
    ]


@router.get("/api/informes/{periodo}/pdf")
async def exportar_informe_general_pdf(periodo: str, empresa: Optional[str] = None, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    try:
        datos = informe_general(periodo, empresa)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    buffer = _pdf_informe_general(periodo, datos)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers=descarga(f"informe_general_{periodo}.pdf"),
    )


@router.get("/api/informes/{periodo}/cliente/{cliente_id}/pdf")
async def exportar_informe_cliente_pdf(periodo: str, cliente_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    try:
        datos = informe_por_cliente(periodo, cliente_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if datos["estado_general"] is None and datos["facturado"] == 0 and datos["costos"] == 0:
        raise HTTPException(status_code=404, detail="Cliente no encontrado o sin datos en el periodo")

    buffer = _pdf_informe_cliente(periodo, cliente_id, datos)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers=descarga(f"informe_cliente_{cliente_id}_{periodo}.pdf"),
    )


@router.get("/api/informes/{periodo}/equipo/{equipo_id}/pdf")
async def exportar_informe_equipo_pdf(periodo: str, equipo_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    try:
        datos = informe_por_equipo(periodo, equipo_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if datos is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    buffer = _pdf_informe_equipo(periodo, equipo_id, datos)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers=descarga(f"informe_equipo_{equipo_id}_{periodo}.pdf"),
    )


@router.get("/api/informes/{periodo}/cartera/pdf")
async def exportar_informe_cartera_pdf(periodo: str, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    try:
        datos = informe_cartera(periodo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    buffer = _pdf_informe_cartera(periodo, datos)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers=descarga(f"informe_cartera_{periodo}.pdf"),
    )


@router.get("/api/informes/{periodo}/tecnico/pdf")
async def exportar_informe_tecnico_pdf(periodo: str, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    try:
        datos = informe_tecnico(periodo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    buffer = _pdf_informe_tecnico(periodo, datos)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers=descarga(f"informe_tecnico_{periodo}.pdf"),
    )


# ============================ Excel: informes ============================

ESTILO_ENCABEZADO_FONT = Font(bold=True, color="FFFFFF")
ESTILO_ENCABEZADO_FILL = PatternFill(start_color="263445", end_color="263445", fill_type="solid")


def _excel_hoja_indicadores(wb, nombre_hoja, filas):
    """filas: lista de [indicador, valor]. Crea/usa una hoja con encabezado
    'Indicador'/'Valor', igual estructura que _tabla_indicadores en PDF."""
    hoja = wb.active if wb.active.title == "Sheet" else wb.create_sheet(nombre_hoja)
    hoja.title = nombre_hoja
    hoja.append(["Indicador", "Valor"])
    for celda in hoja[1]:
        celda.font = ESTILO_ENCABEZADO_FONT
        celda.fill = ESTILO_ENCABEZADO_FILL
    for fila in filas:
        hoja.append(_celdas(fila))
    hoja.column_dimensions["A"].width = 32
    hoja.column_dimensions["B"].width = 20
    return hoja


def _celdas(fila):
    """openpyxl no acepta caracteres de control: se quitan para que un texto
    raro no impida exportar toda la tabla."""
    return [ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in fila]


def _excel_hoja_tabla(wb, nombre_hoja, encabezados, filas, primera=False):
    hoja = wb.active if primera and wb.active.title == "Sheet" else wb.create_sheet(nombre_hoja)
    hoja.title = nombre_hoja if primera else hoja.title
    hoja.append(encabezados)
    for celda in hoja[1]:
        celda.font = ESTILO_ENCABEZADO_FONT
        celda.fill = ESTILO_ENCABEZADO_FILL
    for fila in filas:
        hoja.append(_celdas(fila))
    for columna in hoja.columns:
        letra = columna[0].column_letter
        hoja.column_dimensions[letra].width = 18
    return hoja


def _excel_a_bytes(wb):
    # Un texto que empieza por "=" quedaria como formula y se ejecutaria al abrir
    # el archivo (ej. un cliente llamado =HYPERLINK(...)). Se guarda como texto,
    # sin cambiar el dato, y quotePrefix evita que Excel lo convierta al editarlo.
    for hoja in wb.worksheets:
        for fila in hoja.iter_rows():
            for celda in fila:
                if isinstance(celda.value, str) and celda.value[:1] in ("=", "+", "-", "@"):
                    celda.data_type = "s"
                    celda.quotePrefix = True
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def _streaming_excel(buffer, nombre_archivo):
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=descarga(nombre_archivo),
    )


@router.get("/api/informes/{periodo}/excel")
async def exportar_informe_general_excel(periodo: str, empresa: Optional[str] = None, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    try:
        datos = informe_general(periodo, empresa)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    wb = Workbook()
    filas = [
        ["Contratos activos", datos["total_contratos"]],
        ["Clientes", datos["total_clientes"]],
        ["Equipos", datos["total_equipos"]],
        ["Facturado del mes", datos["facturado_mes"]],
        ["Facturado fijo", datos["facturado_fijo"]],
        ["Facturado por adicionales", datos["facturado_adicionales"]],
        ["Recaudado del mes", datos["recaudado_mes"]],
        ["Cartera pendiente", datos["cartera_pendiente"]],
        ["Costos del mes", datos["costos_mes"]],
        ["Utilidad bruta", datos["utilidad_bruta"]],
        ["Margen promedio (%)", datos["margen_promedio"]],
        ["Toneres entregados", datos["toneres_entregados"]],
        ["Preventivos programados", datos["preventivos_del_mes"]],
        ["Preventivos realizados", datos["preventivos_realizados"]],
        ["Correctivos del mes", datos["correctivos_del_mes"]],
        ["Contratos por vencer (60 dias)", datos["contratos_por_vencer"]],
        ["Clientes en mora", datos["clientes_en_mora"]],
        ["Equipos con fallas recurrentes", datos["equipos_fallas_recurrentes"]],
        ["Paginas producidas", datos["paginas_producidas"]],
        ["Paginas adicionales", datos["paginas_adicionales"]],
        ["Contratos con baja rentabilidad", datos["contratos_baja_rentabilidad"]],
        ["Empresa", datos["empresa"] or "Todas"],
    ]
    _excel_hoja_indicadores(wb, "Informe General", filas)

    if datos["recomendaciones"]:
        hoja = wb.create_sheet("Recomendaciones")
        hoja.append(["Recomendacion"])
        for celda in hoja[1]:
            celda.font = ESTILO_ENCABEZADO_FONT
            celda.fill = ESTILO_ENCABEZADO_FILL
        for r in datos["recomendaciones"]:
            hoja.append([r])
        hoja.column_dimensions["A"].width = 70

    return _streaming_excel(_excel_a_bytes(wb), f"informe_general_{periodo}.xlsx")


@router.get("/api/informes/{periodo}/cliente/{cliente_id}/excel")
async def exportar_informe_cliente_excel(periodo: str, cliente_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    try:
        datos = informe_por_cliente(periodo, cliente_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if datos["estado_general"] is None and datos["facturado"] == 0 and datos["costos"] == 0:
        raise HTTPException(status_code=404, detail="Cliente no encontrado o sin datos en el periodo")

    wb = Workbook()
    filas = [
        ["Estado del cliente", datos["estado_general"]],
        ["Contratos activos", datos["contratos_activos"]],
        ["Equipos instalados", datos["equipos_instalados"]],
        ["Valor mensual contratado", datos["valor_mensual_contratado"]],
        ["Consumo del mes", datos["consumo"]],
        ["Paginas incluidas", datos["paginas_incluidas"]],
        ["Paginas adicionales", datos["paginas_adicionales"]],
        ["Facturado", datos["facturado"]],
        ["Pagado", datos["pagado"]],
        ["Saldo pendiente", datos["saldo"]],
        ["Costos", datos["costos"]],
        ["Utilidad", datos["utilidad"]],
        ["Margen (%)", datos["margen"]],
        ["Novedades tecnicas", datos["novedades_tecnicas"]],
    ]
    _excel_hoja_indicadores(wb, f"Cliente {cliente_id}", filas)
    return _streaming_excel(_excel_a_bytes(wb), f"informe_cliente_{cliente_id}_{periodo}.xlsx")


@router.get("/api/informes/{periodo}/equipo/{equipo_id}/excel")
async def exportar_informe_equipo_excel(periodo: str, equipo_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    try:
        datos = informe_por_equipo(periodo, equipo_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if datos is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    wb = Workbook()
    filas = _filas_informe_equipo(datos)
    _excel_hoja_indicadores(wb, f"Equipo {equipo_id}", filas)
    return _streaming_excel(_excel_a_bytes(wb), f"informe_equipo_{equipo_id}_{periodo}.xlsx")


@router.get("/api/informes/{periodo}/cartera/excel")
async def exportar_informe_cartera_excel(periodo: str, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    try:
        datos = informe_cartera(periodo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    wb = Workbook()
    encabezados = ENCABEZADOS_CARTERA
    filas = [
        [
            c["cliente_id"], c["facturas_emitidas"], c["facturas_pagadas"], c["facturas_vencidas"],
            c["saldo_pendiente"], c["dias_mora_max"], c["estado"],
            _texto_compromisos(c), c["responsable_seguimiento"], c["recomendacion"],
        ]
        for c in datos["clientes"]
    ]
    _excel_hoja_tabla(wb, "Cartera", encabezados, filas, primera=True)
    return _streaming_excel(_excel_a_bytes(wb), f"informe_cartera_{periodo}.xlsx")


@router.get("/api/informes/{periodo}/tecnico/excel")
async def exportar_informe_tecnico_excel(periodo: str, usuario=Depends(get_current_user)):
    verificar_permiso_exportar(usuario)
    try:
        datos = informe_tecnico(periodo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    wb = Workbook()
    filas_indicadores = [
        ["Correctivos del mes", datos["correctivos_del_mes"]],
        ["Tiempo promedio de respuesta (dias)", datos["tiempo_promedio_respuesta"]],
        ["Tiempo promedio de solucion (dias)", datos["tiempo_promedio_solucion"]],
    ] + _filas_tiempos_servicio(datos, None)
    for estado, cantidad in datos["preventivos_por_estado"].items():
        filas_indicadores.append([f"Preventivos '{estado}'", cantidad])
    _excel_hoja_indicadores(wb, "Resumen tecnico", filas_indicadores)

    if datos["equipos_con_mas_fallas"]:
        filas = [[e["equipo_id"], e["fallas"]] for e in datos["equipos_con_mas_fallas"]]
        _excel_hoja_tabla(wb, "Equipos con mas fallas", ["Equipo", "Fallas"], filas)

    if datos["repuestos_mas_usados"]:
        filas = [[r["descripcion"], r["cantidad"]] for r in datos["repuestos_mas_usados"]]
        _excel_hoja_tabla(wb, "Repuestos mas usados", ["Repuesto", "Cantidad"], filas)

    return _streaming_excel(_excel_a_bytes(wb), f"informe_tecnico_{periodo}.xlsx")


# ============== Comparativo mes a mes y rankings (paso 21) ==============

def _valor_indicador(valor, unidad):
    if valor is None:
        return "N/D"
    if unidad == "dinero":
        return _moneda(valor)
    if unidad == "porcentaje":
        return _porcentaje(valor)
    return f"{valor:,.0f}".replace(",", ".")


def _variacion_texto(valor, en):
    if valor is None:
        return "N/D"
    return f"{valor:+.1f} pts" if en == "puntos" else f"{valor:+.1f}%"


def _filas_comparativo(datos, texto=True):
    """Filas del comparativo: en texto para el PDF, en numeros para el Excel."""
    filas = []
    for i in datos["indicadores"]:
        if texto:
            filas.append([
                i["etiqueta"], _valor_indicador(i["actual"], i["unidad"]),
                _valor_indicador(i["mes_anterior"], i["unidad"]), _variacion_texto(i["variacion_mes"], i["variacion_en"]),
                _valor_indicador(i["acumulado_anio"], i["unidad"]) if i["acumulado_anio"] is not None else "-",
                _variacion_texto(i["variacion_acumulada"], i["variacion_en"]),
            ])
        else:
            filas.append([
                i["etiqueta"], i["actual"], i["mes_anterior"], i["variacion_mes"],
                i["acumulado_anio"], i["base_acumulada"], i["variacion_acumulada"],
                "puntos" if i["variacion_en"] == "puntos" else "%",
            ])
    return filas


ENCABEZADOS_RANKING_CLIENTE = ["Cliente", "Nombre", "Ingreso sin IVA", "Costo", "Utilidad", "Margen %"]
ENCABEZADOS_RANKING_EQUIPO = ["Equipo", "Serial", "Ingreso sin IVA", "Costo", "Utilidad", "Margen %"]
SECCIONES_RANKING = (
    ("clientes_mas_rentables", "Clientes mas rentables", "cliente"),
    ("clientes_menos_rentables", "Clientes menos rentables", "cliente"),
    ("equipos_mas_rentables", "Equipos mas rentables", "equipo"),
    ("equipos_menos_rentables", "Equipos menos rentables", "equipo"),
)


def _filas_ranking(filas, tipo, texto=True):
    salida = []
    for f in filas:
        ident = [f["cliente_id"], f["nombre"] or "-"] if tipo == "cliente" else [f["equipo_id"], f["serial"] or "-"]
        if texto:
            salida.append(ident + [_moneda(f["ingreso"]), _moneda(f["costo"]), _moneda(f["utilidad"]), _porcentaje(f["margen"])])
        else:
            salida.append(ident + [f["ingreso"], f["costo"], f["utilidad"], f["margen"]])
    return salida


def _datos_comparativo(periodo, empresa, alcance):
    try:
        return comparativo(periodo, empresa), rankings(periodo, alcance, empresa)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/informes/{periodo}/comparativo/pdf")
async def exportar_comparativo_pdf(
    periodo: str, empresa: Optional[str] = None, alcance: str = "mes", usuario=Depends(get_current_user),
):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    datos, ranking = _datos_comparativo(periodo, empresa, alcance)
    buffer, doc = _doc_base()
    estilos = getSampleStyleSheet()
    story = [
        Paragraph("Comparativo mes a mes - Continental", estilos["Title"]),
        Paragraph(f"Periodo: {periodo} (contra {datos['periodo_anterior']}) · Empresa: {datos['empresa'] or 'Todas'}",
                  estilos["Normal"]),
        Spacer(1, 12),
        _tabla_lista(["Indicador", "Mes", "Mes anterior", "Variacion", f"Acumulado {datos['anio']}", "Var. acumulada"],
                     _filas_comparativo(datos)),
        Spacer(1, 6),
        Paragraph("Cartera, contratos y equipos son saldos al cierre: su variacion acumulada es contra el cierre del "
                  "año anterior. El margen varia en puntos.", estilos["Italic"]),
    ]
    titulo_alcance = "del mes" if alcance == "mes" else f"de enero a {periodo}"
    for clave, titulo, tipo in SECCIONES_RANKING:
        story += [Spacer(1, 14), Paragraph(f"{titulo} ({titulo_alcance})", estilos["Heading3"])]
        filas = _filas_ranking(ranking[clave], tipo)
        encabezados = ENCABEZADOS_RANKING_CLIENTE if tipo == "cliente" else ENCABEZADOS_RANKING_EQUIPO
        story.append(_tabla_lista(encabezados, filas) if filas else Paragraph("Sin datos.", estilos["Normal"]))
    story += [Spacer(1, 14), Paragraph(f"Equipos con mas fallas ({titulo_alcance})", estilos["Heading3"])]
    fallas = [[e["equipo_id"], e["serial"] or "-", e["correctivos"]] for e in ranking["equipos_mas_fallas"]]
    story.append(_tabla_lista(["Equipo", "Serial", "Correctivos"], fallas) if fallas else Paragraph("Sin datos.", estilos["Normal"]))
    doc.build(story)
    buffer.seek(0)
    return StreamingResponse(
        buffer, media_type="application/pdf",
        headers=descarga(f"comparativo_{periodo}.pdf"),
    )


@router.get("/api/informes/{periodo}/comparativo/excel")
async def exportar_comparativo_excel(
    periodo: str, empresa: Optional[str] = None, alcance: str = "mes", usuario=Depends(get_current_user),
):
    verificar_permiso_exportar(usuario)
    verificar_permiso_informes(usuario)
    datos, ranking = _datos_comparativo(periodo, empresa, alcance)
    wb = Workbook()
    _excel_hoja_tabla(wb, "Comparativo", [
        "Indicador", periodo, datos["periodo_anterior"], "Variacion mes", f"Acumulado {datos['anio']}",
        "Base acumulada", "Variacion acumulada", "Variacion en",
    ], _filas_comparativo(datos, texto=False), primera=True)
    for clave, titulo, tipo in SECCIONES_RANKING:
        encabezados = ENCABEZADOS_RANKING_CLIENTE if tipo == "cliente" else ENCABEZADOS_RANKING_EQUIPO
        _excel_hoja_tabla(wb, titulo, encabezados, _filas_ranking(ranking[clave], tipo, texto=False))
    _excel_hoja_tabla(wb, "Equipos con mas fallas", ["Equipo", "Serial", "Correctivos"],
                      [[e["equipo_id"], e["serial"], e["correctivos"]] for e in ranking["equipos_mas_fallas"]])
    return _streaming_excel(_excel_a_bytes(wb), f"comparativo_{periodo}.xlsx")


# ================= Excel: exportador generico de bases completas =================

@router.get("/api/exportar/{tipo}/excel")
async def exportar_base_completa_excel(tipo: str, usuario=Depends(get_current_user)):
    """Descarga la tabla completa de cualquier tipo del catalogo (seccion 23:
    'descargar base de clientes/contratos/lecturas', y ahora tambien
    rentabilidad, ver catalogo_modelos.py). No requiere logica especifica por
    modulo: usa la misma capa generica que ya usa el CRUD de routers/datos.py."""
    verificar_permiso_exportar(usuario, tipo)
    configuracion = obtener_configuracion_tipo(tipo)
    modelo = obtener_modelo(configuracion)
    campos = obtener_campos(configuracion)
    registros = listar_registros(modelo)

    encabezados = ["id"] + [c["nombre"] for c in campos]
    filas = []
    for registro in registros:
        serializado = serializar(registro, campos)
        filas.append([serializado.get(clave) for clave in encabezados])

    wb = Workbook()
    _excel_hoja_tabla(wb, tipo[:31], encabezados, filas, primera=True)  # 31 = limite de Excel para nombres de hoja
    return _streaming_excel(_excel_a_bytes(wb), f"{tipo}.xlsx")