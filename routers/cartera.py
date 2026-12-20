# Cartera calculada con facturas y pagos (ver Servicio/cartera_calculada.py).
# Se registra ANTES de routers/datos.py, como los demas routers, para que el
# catch-all /api/{tipo} no intercepte estas rutas.
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from Modulos.Permisos import verificar_permiso_lectura
from routers.auth import get_current_user
from Servicio.cartera_calculada import cartera_por_cliente, cartera_por_factura
from Servicio.compromisos_pago import compromisos_evaluados
from Servicio.resumen_cliente import resumen_financiero_cliente

router = APIRouter()


@router.get("/api/cartera-calculada/facturas")
async def obtener_cartera_por_factura(
    cliente_id: Optional[int] = None, solo_con_saldo: bool = True, usuario=Depends(get_current_user)
):
    """Estado de cuenta por factura: facturado, pagado, saldo, dias de mora y edad."""
    verificar_permiso_lectura("cartera", usuario)
    facturas = cartera_por_factura(cliente_id=cliente_id, solo_con_saldo=solo_con_saldo)
    facturas.sort(key=lambda f: f["dias_mora"], reverse=True)
    return {"success": True, "total": len(facturas), "facturas": facturas}


@router.get("/api/cartera-calculada/clientes")
async def obtener_cartera_por_cliente(usuario=Depends(get_current_user)):
    """Resumen de cartera por cliente: saldo total, facturas vencidas y mora maxima."""
    verificar_permiso_lectura("cartera", usuario)
    clientes = sorted(cartera_por_cliente(), key=lambda c: c["saldo_pendiente"], reverse=True)
    return {"success": True, "total": len(clientes), "clientes": clientes}


@router.get("/api/cartera-calculada/compromisos")
async def obtener_compromisos(usuario=Depends(get_current_user)):
    """Compromisos de pago con su estado calculado (pendiente, cumplido, incumplido, cancelado)."""
    verificar_permiso_lectura("cartera", usuario)
    compromisos = sorted(compromisos_evaluados(), key=lambda c: c["fecha_compromiso"] or "")
    return {"success": True, "total": len(compromisos), "compromisos": compromisos}


@router.get("/api/cartera-calculada/clientes/{cliente_id}")
async def obtener_resumen_financiero_cliente(cliente_id: int, usuario=Depends(get_current_user)):
    """Seccion 3.3: saldo, facturas vencidas, dias promedio de pago, historial
    de pagos, cupo de credito y contactos del cliente."""
    verificar_permiso_lectura("cartera", usuario)
    resumen = resumen_financiero_cliente(cliente_id)
    if resumen is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return {"success": True, "resumen": resumen}
