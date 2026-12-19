# Hoja de vida de un equipo (ver Servicio/resumen_equipo.py).
# Se registra ANTES de routers/datos.py para que el catch-all /api/{tipo}/{id}
# no intercepte esta ruta.
from fastapi import APIRouter, Depends, HTTPException

from routers.auth import get_current_user
from Servicio.resumen_equipo import ficha_equipo

router = APIRouter()


@router.get("/api/equipos-detalle/{equipo_id}")
async def obtener_ficha_equipo(equipo_id: int, usuario=Depends(get_current_user)):
    """Seccion 5: datos generales, contador actual, ultima lectura,
    mantenimientos, fallas, valor/depreciacion y documentos del equipo."""
    ficha = ficha_equipo(equipo_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")
    return {"success": True, **ficha}
