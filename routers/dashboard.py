# Endpoints JSON del dashboard gerencial (seccion 18 del documento de
# requerimientos). Las funciones de calculo ya existen en
# Servicio/Dashboard.py; este router solo las expone via HTTP.
# Requieren sesion iniciada (mismo criterio que routers/informes.py).
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from Modulos.Permisos import verificar_permiso_informes
from routers.auth import get_current_user
from Servicio.Dashboard import (
    dashboard_snapshot,
    serie_financiera,
    serie_costos_por_tipo,
    serie_ingresos_por_cliente,
    serie_rentabilidad_por_cliente,
    serie_cartera_por_edad,
    serie_correctivos_por_equipo,
    serie_paginas_por_cliente,
    serie_toneres_por_cliente,
)

# Cada mes recalcula todos los informes: sin tope, una sola peticion con
# meses=3000 dejaba el servidor ocupado para todos.
MESES = Query(6, ge=1, le=24)

router = APIRouter()

@router.get("/api/dashboard/{periodo}")
async def obtener_dashboard(periodo: str, empresa: Optional[str] = None, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    # empresa: "Continental Ltda.", "Asesorías y Servicios Continental" u "Otra" (vacio = todas).
    try:
        return {"success": True, "dashboard": dashboard_snapshot(periodo, empresa)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/serie-financiera")
async def obtener_serie_financiera(
    periodo: str, meses: int = MESES, empresa: Optional[str] = None, usuario=Depends(get_current_user)
):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_financiera(periodo, meses, empresa)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/costos-por-tipo")
async def obtener_costos_por_tipo(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_costos_por_tipo(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/ingresos-por-cliente")
async def obtener_ingresos_por_cliente(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_ingresos_por_cliente(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/rentabilidad-por-cliente")
async def obtener_rentabilidad_por_cliente(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_rentabilidad_por_cliente(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/cartera-por-edad")
async def obtener_cartera_por_edad(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_cartera_por_edad(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/correctivos-por-equipo")
async def obtener_correctivos_por_equipo(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_correctivos_por_equipo(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/toneres-por-cliente")
async def obtener_toneres_por_cliente(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_toneres_por_cliente(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/dashboard/{periodo}/paginas-por-cliente")
async def obtener_paginas_por_cliente(periodo: str, meses: int = MESES, usuario=Depends(get_current_user)):
    verificar_permiso_informes(usuario)
    try:
        return {"success": True, "serie": serie_paginas_por_cliente(periodo, meses)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
