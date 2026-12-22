# CRUD generico para cualquier tipo definido en catalogo_modelos.CATALOGO_DATOS:
# GET/POST/PUT/DELETE /api/{tipo}[/{registro_id}]. El {tipo} en la URL (p. ej.
# "clientes", "equipos") selecciona la configuracion y el repositorio a usar.
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from Persistencia.HistorialRepositorio import HistorialRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from catalogo_modelos import (
    obtener_configuracion_tipo,
    obtener_configuracion_frontend,
    obtener_tipos,
)
from Modulos.Permisos import (
    es_aprobacion,
    verificar_aprobacion_contrato,
    verificar_permiso_eliminar,
    verificar_permiso_escritura,
    verificar_permiso_historial,
    verificar_permiso_lectura,
)
from Persistencia.ContratosRepositorio import ContratosRepositorio
from routers.auth import get_current_user
from servicios_datos import (
    actualizar_registro,
    crear_registro,
    eliminar_registro as borrar_registro,
    listar_registros,
    normalizar_payload,
    obtener_campos,
    obtener_modelo,
    serializar,
)

router = APIRouter()


async def _leer_objeto(request):
    try:
        datos = await request.json()
    except (ValueError, RecursionError) as exc:  # incluye JSON mal escrito y texto que no es UTF-8
        raise HTTPException(status_code=400, detail="El cuerpo de la peticion no es un JSON valido") from exc
    if not isinstance(datos, dict):
        raise HTTPException(status_code=400, detail="Se esperaba un objeto JSON con los campos del registro")
    return datos


def revisar_aprobacion(tipo, usuario, valores, registro_id=None):
    """Paso 22 (seccion 20.2, "Aprobar contratos"): dejar un contrato activo
    desde prospecto o en aprobacion (o crearlo ya activo) solo lo hacen
    Gerencia, Coordinacion de renta y Administrador general. Al aprobar se
    pone la fecha de aprobacion si no la traen."""
    if tipo.lower() != "contratos" or "estado_contrato" not in valores:
        return
    anterior = None
    if registro_id is not None:
        contrato = ContratosRepositorio.obtener_por_id(registro_id)
        anterior = contrato.estado_contrato if contrato else None
    verificar_aprobacion_contrato(usuario, anterior, valores["estado_contrato"])
    if es_aprobacion(anterior, valores["estado_contrato"]) and not valores.get("fecha_aprobacion"):
        valores["fecha_aprobacion"] = datetime.utcnow()


@router.get("/api/tipos")
async def get_tipos(usuario=Depends(get_current_user)):
    return obtener_tipos()


@router.get("/api/configuracion")
async def get_configuracion(usuario=Depends(get_current_user)):
    return obtener_configuracion_frontend()


@router.get("/api/{tipo}")
async def obtener_registros(tipo: str, skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
                            usuario=Depends(get_current_user)):
    # Catch-all de 2 segmentos: por eso app.py registra este router al final,
    # despues de exportacion/alertas/facturacion_automatica.
    configuracion = obtener_configuracion_tipo(tipo)
    verificar_permiso_lectura(tipo, usuario)
    modelo = obtener_modelo(configuracion)
    campos = obtener_campos(configuracion)
    total = len(listar_registros(modelo))
    registros = listar_registros(modelo, skip=skip, limit=limit)

    return {
        "success": True,
        "total": total,
        "datos": [serializar(registro, campos) for registro in registros],
    }

@router.post("/api/{tipo}")
async def agregar_registro(tipo: str, request: Request, usuario=Depends(get_current_user)):
    verificar_permiso_escritura(tipo, usuario)
    configuracion = obtener_configuracion_tipo(tipo)
    modelo = obtener_modelo(configuracion)
    campos = obtener_campos(configuracion)
    datos = await _leer_objeto(request)
    valores = normalizar_payload(configuracion, datos)
    revisar_aprobacion(tipo, usuario, valores)
    registro = crear_registro(modelo, valores, usuario_id=usuario.id, tipo_entidad=tipo)

    return {
        "success": True,
        "message": "Registro agregado",
        "registro": serializar(registro, campos),
    }


@router.put("/api/{tipo}/{registro_id}")
async def editar_registro(tipo: str, registro_id: int, request: Request, usuario=Depends(get_current_user)):
    verificar_permiso_escritura(tipo, usuario)
    configuracion = obtener_configuracion_tipo(tipo)
    modelo = obtener_modelo(configuracion)
    campos = obtener_campos(configuracion)
    datos = await _leer_objeto(request)
    valores = normalizar_payload(configuracion, datos)
    revisar_aprobacion(tipo, usuario, valores, registro_id)
    # Seccion 21: motivo del cambio, opcional. No es un campo del registro: solo queda en el historial.
    motivo = str(datos.get("motivo_cambio") or "").replace("\x00", "").strip()[:500] or None
    registro = actualizar_registro(
        modelo, registro_id, valores, usuario_id=usuario.id, tipo_entidad=tipo, motivo=motivo
    )

    if not registro:
        raise HTTPException(status_code=404, detail="Registro no encontrado")

    return {
        "success": True,
        "message": "Registro actualizado",
        "registro": serializar(registro, campos),
    }


@router.delete("/api/{tipo}/{registro_id}")
async def eliminar_registro(tipo: str, registro_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_eliminar(usuario)
    configuracion = obtener_configuracion_tipo(tipo)
    modelo = obtener_modelo(configuracion)

    if not borrar_registro(modelo, registro_id, usuario_id=usuario.id, tipo_entidad=tipo):
        raise HTTPException(status_code=404, detail="Registro no encontrado")

    return {"success": True, "message": "Registro eliminado"}

@router.get("/api/historial/{tipo}/{entidad_id}")
async def obtener_historial(tipo: str, entidad_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_historial(tipo, usuario)
    registros = HistorialRepositorio.obtener_por_entidad(tipo, entidad_id)
    # Una sola consulta para todos los usuarios (en vez de una por entrada de
    # historial) y se arma el nombre para mostrar en vez del id crudo.
    nombres_por_usuario_id = {
        u.id: u.nombre_usuario or u.email for u in UsuariosRepositorio.obtener_todos()
    }
    return {
        "success": True,
        "historial": [
            {
                "id": r.id, "accion": r.accion, "campo": r.campo,
                "valor_anterior": r.valor_anterior, "valor_nuevo": r.valor_nuevo, "motivo": r.motivo,
                "usuario_id": r.usuario_id,
                "usuario": nombres_por_usuario_id.get(r.usuario_id, f"Usuario #{r.usuario_id}"),
                "fecha": r.fecha.isoformat() if r.fecha else None,
            }
            for r in registros
        ],
    }