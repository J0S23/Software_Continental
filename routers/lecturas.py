# Lecturas: calculo por lectura y flujo de validacion (paso 16, seccion 8).
# Ver Servicio/flujo_lecturas.py. Se registra ANTES de routers/datos.py para
# que el catch-all /api/{tipo} no intercepte /api/lecturas-por-validar.
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from Modulos.Permisos import verificar_permiso_validar_lecturas
from Persistencia.LecturasRepositorio import LecturasRepositorio
from routers.auth import get_current_user
from Servicio.flujo_lecturas import detalle_lectura, observar_lectura, validar_lectura, validar_lote
from Servicio.reglas_lecturas import OBSERVADA, REGISTRADA, normalizar_periodo

router = APIRouter()


class ObservarLecturaRequest(BaseModel):
    motivo: str = Field(max_length=500, pattern=r"^[^\x00]*$")


class ValidarLoteRequest(BaseModel):
    lectura_ids: List[int] = Field(max_length=2000)


def _resumen(lectura):
    return {
        "id": lectura.id,
        "estado_lectura": lectura.estado_lectura,
        "validada_por_id": lectura.validada_por_id,
        "fecha_validacion": lectura.fecha_validacion.isoformat() if lectura.fecha_validacion else None,
        "motivo_observacion": lectura.motivo_observacion,
    }


@router.get("/api/lecturas-detalle/{lectura_id}")
async def obtener_detalle_lectura(lectura_id: int, usuario=Depends(get_current_user)):
    """Seccion 8.1/8.2: contador anterior, actual y consumo de B/N, color y
    escaner de una lectura, y si se puede validar."""
    detalle = detalle_lectura(lectura_id)
    if detalle is None:
        raise HTTPException(status_code=404, detail="Lectura no encontrada")
    return {"success": True, **detalle}


@router.get("/api/lecturas-por-validar")
async def listar_lecturas_por_validar(periodo: Optional[str] = None, usuario=Depends(get_current_user)):
    """Lecturas registradas u observadas (opcionalmente de un periodo)."""
    periodo = normalizar_periodo(periodo) if periodo else None
    lecturas = LecturasRepositorio.obtener_por_estado(REGISTRADA) + LecturasRepositorio.obtener_por_estado(OBSERVADA)
    if periodo:
        lecturas = [l for l in lecturas if l.periodo == periodo]
    return {
        "success": True,
        "total": len(lecturas),
        "datos": [
            {
                "id": l.id, "equipo_id": l.equipo_id, "contrato_id": l.contrato_id, "periodo": l.periodo,
                "estado_lectura": l.estado_lectura, "contador_bn": l.contador_bn,
                "contador_color": l.contador_color, "contador_escaner": l.contador_escaner,
                "responsable_lectura": l.responsable_lectura, "motivo_observacion": l.motivo_observacion,
            }
            for l in sorted(lecturas, key=lambda l: l.id)
        ],
    }


@router.post("/api/lecturas/validar-lote")
async def validar_lecturas_en_lote(datos: ValidarLoteRequest, usuario=Depends(get_current_user)):
    verificar_permiso_validar_lecturas(usuario)
    resultado = validar_lote(datos.lectura_ids, usuario.id)
    return {
        "success": True,
        "message": f"{len(resultado['validadas'])} lectura(s) validada(s), {len(resultado['errores'])} con error",
        **resultado,
    }


@router.post("/api/lecturas/{lectura_id}/validar")
async def validar_una_lectura(lectura_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_validar_lecturas(usuario)
    try:
        lectura = validar_lectura(lectura_id, usuario.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"success": True, "message": "Lectura validada", "lectura": _resumen(lectura)}


@router.post("/api/lecturas/{lectura_id}/observar")
async def observar_una_lectura(lectura_id: int, datos: ObservarLecturaRequest, usuario=Depends(get_current_user)):
    verificar_permiso_validar_lecturas(usuario)
    try:
        lectura = observar_lectura(lectura_id, usuario.id, datos.motivo)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"success": True, "message": "Lectura observada", "lectura": _resumen(lectura)}
