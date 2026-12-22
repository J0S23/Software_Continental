from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from base_de_datos import logger
from Modulos.Permisos import verificar_permiso_descartar_alertas
from Persistencia.AlertaEstadoRepositorio import AlertaEstadoRepositorio
from routers.auth import get_current_user
from Servicio.Alertas import generar_alertas, tipo_visible_para

router = APIRouter()


def _serializar_estado(estado):
    return {
        "id": f"{estado.tipo}:{estado.referencia_id}",
        "tipo": estado.tipo,
        "referencia_id": estado.referencia_id,
        "mensaje": estado.mensaje,
        "nivel": estado.nivel,
        "leida": estado.leida,
        "guardada": estado.guardada,
        "descartada": estado.descartada,
        "fecha_actualizacion": estado.fecha_actualizacion.isoformat() if estado.fecha_actualizacion else None,
    }


class EstadoAlertaRequest(BaseModel):
    tipo: str = Field(max_length=100)
    referencia_id: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)
    leida: Optional[bool] = None
    guardada: Optional[bool] = None
    descartada: Optional[bool] = None


@router.get("/api/alertas")
async def obtener_alertas(incluir_descartadas: bool = False, usuario=Depends(get_current_user)):
    return generar_alertas(incluir_descartadas=incluir_descartadas, usuario=usuario)


@router.post("/api/alertas/estado")
async def actualizar_estado_alerta(datos: EstadoAlertaRequest, usuario=Depends(get_current_user)):
    """Marca una alerta como leida/guardada/descartada (upsert). Los campos
    que no se envian no se modifican.

    El estado es comun a toda la empresa, asi que solo se acepta sobre alertas
    que el usuario puede ver, y el mensaje sale del sistema: antes se guardaba
    el que mandara el navegador."""
    if datos.descartada:
        verificar_permiso_descartar_alertas(usuario)
    alerta = next(
        (a for a in generar_alertas(incluir_descartadas=True, usuario=usuario)["alertas"]
         if a["tipo"] == datos.tipo and a["referencia_id"] == datos.referencia_id),
        None,
    )
    if alerta is None:
        # Puede ser una guardada cuya condicion ya se resolvio.
        previa = AlertaEstadoRepositorio.obtener_por_alerta(datos.tipo, datos.referencia_id)
        if previa is None or not tipo_visible_para(datos.tipo, usuario):
            raise HTTPException(status_code=404, detail="Alerta no encontrada")
    estado = AlertaEstadoRepositorio.marcar(
        tipo=datos.tipo,
        referencia_id=datos.referencia_id,
        mensaje=alerta["mensaje"] if alerta else None,
        nivel=alerta["nivel"] if alerta else None,
        leida=datos.leida,
        guardada=datos.guardada,
        descartada=datos.descartada,
    )
    if datos.descartada is not None:
        logger.info("Alerta %s:%s descartada=%s por usuario_id=%s",
                    estado.tipo, estado.referencia_id, datos.descartada, usuario.id)
    return {"success": True, "estado": _serializar_estado(estado)}


@router.get("/api/alertas/guardadas")
async def obtener_alertas_guardadas(usuario=Depends(get_current_user)):
    guardadas = [e for e in AlertaEstadoRepositorio.obtener_guardadas() if tipo_visible_para(e.tipo, usuario)]
    return {"success": True, "alertas": [_serializar_estado(estado) for estado in guardadas]}
