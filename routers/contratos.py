# Ficha completa de un contrato (ver Servicio/resumen_contrato.py).
# Se registra ANTES de routers/datos.py para que el catch-all /api/{tipo} no
# intercepte esta ruta.
from fastapi import APIRouter, Depends, HTTPException

from routers.auth import get_current_user
from Servicio.resumen_contrato import detalle_contrato

router = APIRouter()


@router.get("/api/contratos-detalle/{contrato_id}")
async def obtener_detalle_contrato(contrato_id: int, usuario=Depends(get_current_user)):
    """Seccion 6: datos generales, equipos asociados, valor mensual antes de
    IVA / IVA / total, dias para vencer y condiciones de servicio."""
    detalle = detalle_contrato(contrato_id)
    if detalle is None:
        raise HTTPException(status_code=404, detail="Contrato no encontrado")
    return {"success": True, **detalle}
