# Hoja de vida de un equipo (ver Servicio/resumen_equipo.py) y devolucion de
# equipos de respaldo (seccion 14).
# Se registra ANTES de routers/datos.py para que el catch-all /api/{tipo}/{id}
# no intercepte esta ruta.
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from Modulos.Permisos import verificar_permiso_escritura
from Persistencia.EquiposRespaldoRepositorio import EquiposRespaldoRepositorio
from routers.auth import get_current_user
from Servicio.reglas_correctivos import ESTADOS_FINALES_EQUIPO
from Servicio.reglas_equipos import ESTADOS_TECNICOS
from Servicio.resumen_equipo import ficha_equipo

router = APIRouter()


class FinalizarRespaldoRequest(BaseModel):
    contador_final: Optional[int] = Field(default=None, ge=0)
    estado_equipo_principal: Optional[Literal[tuple(ESTADOS_FINALES_EQUIPO)]] = None
    estado_respaldo_retiro: Optional[Literal[tuple(ESTADOS_TECNICOS)]] = None


@router.post("/api/equipos-respaldo/{asignacion_id}/finalizar")
async def finalizar_respaldo(asignacion_id: int, datos: FinalizarRespaldoRequest, usuario=Depends(get_current_user)):
    """Seccion 14: retira el equipo de respaldo. Pone la fecha real de retiro,
    recalcula el costo por los dias usados y devuelve los dos equipos a su estado."""
    verificar_permiso_escritura("equipos_respaldo", usuario)
    asignacion = EquiposRespaldoRepositorio.finalizar(
        asignacion_id, contador_final_respaldo=datos.contador_final,
        estado_equipo_principal=datos.estado_equipo_principal,
        estado_respaldo_retiro=datos.estado_respaldo_retiro, usuario_id=usuario.id,
    )
    if asignacion is None:
        raise HTTPException(status_code=404, detail="Asignacion de respaldo no encontrada")
    return {"success": True, "message": "Respaldo devuelto", "costo_asociado": asignacion.costo_asociado}


@router.get("/api/equipos-detalle/{equipo_id}")
async def obtener_ficha_equipo(equipo_id: int, usuario=Depends(get_current_user)):
    """Seccion 5: datos generales, contador actual, ultima lectura,
    mantenimientos, fallas, valor/depreciacion y documentos del equipo."""
    ficha = ficha_equipo(equipo_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")
    return {"success": True, **ficha}
