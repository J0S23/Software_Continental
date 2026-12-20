# Rentabilidad calculada por contrato (ver Servicio/RentabilidadAutomatica.py).
# Se registra ANTES de routers/datos.py para que el catch-all /api/{tipo} no
# intercepte estas rutas.
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from Modulos.Permisos import verificar_permiso_escritura, verificar_permiso_lectura
from Persistencia.ContratosRepositorio import ContratosRepositorio
from routers.auth import get_current_user
from Servicio.RentabilidadAutomatica import calcular_mes, calcular_rentabilidad

router = APIRouter()


class CalcularMesRequest(BaseModel):
    # False: si un contrato ya tiene rentabilidad guardada del periodo, se deja.
    # True: se actualiza con el calculo nuevo (ej. llego una factura tarde).
    recalcular: bool = False
    margen_minimo: Optional[float] = None
    margen_alto: Optional[float] = None


@router.get("/api/rentabilidad-calculada/{periodo}")
async def previsualizar_rentabilidad_mes(
    periodo: str,
    margen_minimo: Optional[float] = None,
    margen_alto: Optional[float] = None,
    usuario=Depends(get_current_user),
):
    """Rentabilidad de todos los contratos del periodo, SIN guardar."""
    verificar_permiso_lectura("rentabilidad", usuario)
    return {"success": True, **calcular_mes(periodo, margen_minimo=margen_minimo, margen_alto=margen_alto)}


@router.post("/api/rentabilidad-calculada/{periodo}")
async def guardar_rentabilidad_mes(periodo: str, datos: CalcularMesRequest, usuario=Depends(get_current_user)):
    """Calcula y guarda la rentabilidad del mes para todos los contratos."""
    verificar_permiso_escritura("rentabilidad", usuario)
    resultado = calcular_mes(
        periodo,
        guardar=True,
        recalcular=datos.recalcular,
        margen_minimo=datos.margen_minimo,
        margen_alto=datos.margen_alto,
    )
    return {
        "success": True,
        "message": (
            f"Rentabilidad de {periodo}: {resultado['creados']} creada(s), "
            f"{resultado['actualizados']} actualizada(s), {resultado['omitidos']} sin cambios."
        ),
        **resultado,
    }


@router.get("/api/rentabilidad-calculada/{periodo}/contrato/{contrato_id}")
async def rentabilidad_de_contrato(
    periodo: str,
    contrato_id: int,
    margen_minimo: Optional[float] = None,
    margen_alto: Optional[float] = None,
    usuario=Depends(get_current_user),
):
    """Detalle de un contrato: desglose por tipo de costo y valores por pagina."""
    verificar_permiso_lectura("rentabilidad", usuario)
    if not ContratosRepositorio.obtener_por_id(contrato_id):
        raise HTTPException(status_code=404, detail="El contrato no existe")
    return {"success": True, **calcular_rentabilidad(contrato_id, periodo, margen_minimo, margen_alto)}
