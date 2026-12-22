# Costos estandar (paso 20, seccion 11.3): resumen de los valores vigentes y
# del costo promedio de toner por referencia. Las filas se editan por el CRUD
# generico /api/costos_estandar. Se registra ANTES de routers/datos.py porque
# este tiene una ruta comodin de 2 segmentos (/api/{tipo}/{id}).
from fastapi import APIRouter, Depends

from Modulos.Permisos import verificar_permiso_lectura
from routers.auth import get_current_user
from Servicio.costos_estandar import resumen

router = APIRouter()


@router.get("/api/costos/estandar")
def ver_costos_estandar(usuario=Depends(get_current_user)):
    verificar_permiso_lectura("costos_estandar", usuario)
    return resumen()
