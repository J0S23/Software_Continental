# Ficha completa de un contrato (ver Servicio/resumen_contrato.py) y
# aprobacion de contratos (paso 22, seccion 20.2).
# Se registra ANTES de routers/datos.py para que el catch-all /api/{tipo} no
# intercepte estas rutas.
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException

from Modulos.Permisos import ESTADOS_POR_APROBAR, puede_aprobar_contratos
from Persistencia.ContratosRepositorio import ContratosRepositorio
from routers.auth import get_current_user
from servicios_datos import actualizar_registro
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


@router.post("/api/contratos/{contrato_id}/aprobar")
async def aprobar_contrato(contrato_id: int, usuario=Depends(get_current_user)):
    """Pasa a 'activo' un contrato en prospecto o en aprobacion y le pone la
    fecha de aprobacion. Lo pueden hacer Gerencia, Coordinacion de renta y
    Administrador general, aunque su rol no edite contratos. Queda en el historial."""
    if not puede_aprobar_contratos(usuario):
        raise HTTPException(status_code=403, detail=f"Tu rol ({usuario.rol.value}) no puede aprobar contratos")
    contrato = ContratosRepositorio.obtener_por_id(contrato_id)
    if contrato is None:
        raise HTTPException(status_code=404, detail="Contrato no encontrado")
    estado = (contrato.estado_contrato or "").strip().lower()
    if estado not in ESTADOS_POR_APROBAR:
        raise HTTPException(status_code=400, detail=f"El contrato esta '{estado}': solo se aprueba en prospecto o en aprobacion.")

    valores = {"estado_contrato": "activo"}
    if not contrato.fecha_aprobacion:
        valores["fecha_aprobacion"] = datetime.utcnow()
    actualizado = actualizar_registro(ContratosRepositorio, contrato_id, valores,
                                      usuario_id=usuario.id, tipo_entidad="contratos")
    return {"success": True, "message": f"Contrato {actualizado.numero_contrato} aprobado",
            "estado_contrato": actualizado.estado_contrato}
