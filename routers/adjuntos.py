# Sube/lista/descarga/elimina adjuntos genericos (ver Modulos/Adjuntos.py).
# Se registra ANTES de routers/datos.py por el mismo motivo que
# alertas/exportacion/facturacion_automatica: routers/datos.py define
# catch-alls GET /api/{tipo} y PUT|DELETE /api/{tipo}/{registro_id} que
# interceptarian estas rutas si se registrara primero.
import re
import uuid
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from catalogo_modelos import obtener_configuracion_tipo, obtener_tipos
from configuracion import RUTA_ADJUNTOS, limiter
from Persistencia.AdjuntosRepositorio import AdjuntosRepositorio
from Modulos.Permisos import verificar_permiso_escritura, verificar_permiso_lectura
from routers.auth import get_current_user, requerir_administrador

router = APIRouter()

# Formatos recomendados (PDF, JPG, PNG, Excel, Word): extension -> (inicio que
# debe tener el archivo, tipo con el que se devuelve). El contenido se revisa
# porque la extension la pone quien sube: un .pdf podia ser cualquier cosa. El
# tipo tampoco se toma del navegador: antes se podia guardar como text/html.
_OFFICE = "application/vnd.openxmlformats-officedocument."
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FORMATOS = {
    ".pdf": (b"%PDF-", "application/pdf"),
    ".jpg": (b"\xff\xd8\xff", "image/jpeg"),
    ".jpeg": (b"\xff\xd8\xff", "image/jpeg"),
    ".png": (b"\x89PNG\r\n\x1a\n", "image/png"),
    ".xls": (_OLE, "application/vnd.ms-excel"),
    ".doc": (_OLE, "application/msword"),
    ".xlsx": (b"PK\x03\x04", _OFFICE + "spreadsheetml.sheet"),
    ".docx": (b"PK\x03\x04", _OFFICE + "wordprocessingml.document"),
}

# Limite por archivo para no llenar el disco local por accidente.
TAMANO_MAXIMO_BYTES = 10 * 1024 * 1024


def _nombre_limpio(nombre):
    """Solo el nombre (sin carpetas ni caracteres de control), maximo 150."""
    nombre = re.sub(r"[\x00-\x1f\x7f]", "", (nombre or "").replace("\\", "/").rsplit("/", 1)[-1])
    return nombre[-150:]


def _serializar(adjunto):
    return {
        "id": adjunto.id,
        "tipo_entidad": adjunto.tipo_entidad,
        "entidad_id": adjunto.entidad_id,
        "tipo_documento": adjunto.tipo_documento,
        "nombre_original": adjunto.nombre_original,
        "content_type": adjunto.content_type,
        "tamano_bytes": adjunto.tamano_bytes,
        "subido_por": adjunto.subido_por,
        "observaciones": adjunto.observaciones,
        "fecha_subida": adjunto.fecha_subida.isoformat() if adjunto.fecha_subida else None,
        "url_descarga": f"/api/adjuntos/{adjunto.id}/descargar",
    }


@router.post("/api/adjuntos")
@limiter.limit("60/minute")
async def subir_adjunto(
    request: Request,
    tipo_entidad: str = Form(...),
    entidad_id: int = Form(...),
    tipo_documento: str = Form(None, max_length=200, pattern=r"^[^\x00]*$"),
    observaciones: str = Form(None, max_length=1000, pattern=r"^[^\x00]*$"),
    archivo: UploadFile = File(...),
    usuario=Depends(get_current_user),
):
    #Sube un archivo y crea su registro de Adjuntos. tipo_entidad debe ser una de las claves de catalogo_modelos.CATALOGO_DATOS (clientes, equipos,
    #contratos, lecturas, facturacion, etc), para poder despues listarlo con GET /api/adjuntos?tipo_entidad=...&entidad_id=...
    tipos_validos = obtener_tipos()
    if tipo_entidad in tipos_validos:
        # Paso 22: adjunta quien puede crear o editar ese tipo de registro.
        verificar_permiso_escritura(tipo_entidad, usuario)
    if tipo_entidad not in tipos_validos:
        opciones = ", ".join(sorted(tipos_validos.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"tipo_entidad invalido. Usa uno de: {opciones}",
        )

    extension = PurePosixPath(archivo.filename or "").suffix.lower()
    if extension not in FORMATOS:
        opciones = ", ".join(sorted(FORMATOS))
        raise HTTPException(
            status_code=400,
            detail=f"Extension no permitida. Usa una de: {opciones}",
        )

    # El registro debe existir (y no basta con que el tipo sea valido).
    if obtener_configuracion_tipo(tipo_entidad)["modelo"].obtener_por_id(entidad_id) is None:
        raise HTTPException(status_code=404, detail="El registro al que quieres adjuntar no existe")

    contenido = await archivo.read(TAMANO_MAXIMO_BYTES + 1)
    if len(contenido) > TAMANO_MAXIMO_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"El archivo supera el limite de {TAMANO_MAXIMO_BYTES // (1024 * 1024)} MB",
        )

    firma, tipo_contenido = FORMATOS[extension]
    if not contenido.startswith(firma):
        raise HTTPException(status_code=400, detail=f"El contenido del archivo no corresponde a un {extension}")

    # Nombre generado (no el original) para evitar colisiones y path
    # traversal; nombre_original se conserva solo como metadato a mostrar.
    nombre_archivo = f"{uuid.uuid4().hex}{extension}"
    (RUTA_ADJUNTOS / nombre_archivo).write_bytes(contenido)

    nuevo_adjunto = AdjuntosRepositorio.agregar(
        tipo_entidad=tipo_entidad,
        entidad_id=entidad_id,
        nombre_original=_nombre_limpio(archivo.filename),
        nombre_archivo=nombre_archivo,
        tipo_documento=tipo_documento,
        content_type=tipo_contenido,
        tamano_bytes=len(contenido),
        subido_por=usuario.email,
        observaciones=observaciones,
    )

    return {"success": True, "message": "Adjunto subido", "adjunto": _serializar(nuevo_adjunto)}


@router.get("/api/adjuntos")
async def listar_adjuntos(tipo_entidad: str, entidad_id: int, usuario=Depends(get_current_user)):
    verificar_permiso_lectura(tipo_entidad, usuario)
    adjuntos = AdjuntosRepositorio.obtener_por_entidad(tipo_entidad, entidad_id)
    return {"success": True, "adjuntos": [_serializar(a) for a in adjuntos]}


@router.get("/api/adjuntos/{adjunto_id}/descargar")
async def descargar_adjunto(adjunto_id: int, usuario=Depends(get_current_user)):
    adjunto = AdjuntosRepositorio.obtener_por_id(adjunto_id)
    if not adjunto:
        raise HTTPException(status_code=404, detail="Adjunto no encontrado")
    verificar_permiso_lectura(adjunto.tipo_entidad, usuario)

    ruta_archivo = RUTA_ADJUNTOS / adjunto.nombre_archivo
    if not ruta_archivo.exists():
        raise HTTPException(status_code=404, detail="El archivo ya no existe en disco")

    return FileResponse(
        ruta_archivo,
        media_type=FORMATOS.get(ruta_archivo.suffix, (b"", "application/octet-stream"))[1],
        filename=adjunto.nombre_original,
    )


@router.delete("/api/adjuntos/{adjunto_id}")
async def eliminar_adjunto(adjunto_id: int, usuario=Depends(requerir_administrador)):
    # Solo Administrador general, igual que el DELETE del resto de registros
    # (seccion 20.2: "Eliminar registros, solo para administrador").
    nombre_archivo = AdjuntosRepositorio.eliminar(adjunto_id)
    if not nombre_archivo:
        raise HTTPException(status_code=404, detail="Adjunto no encontrado")

    ruta_archivo = RUTA_ADJUNTOS / nombre_archivo
    if ruta_archivo.exists():
        ruta_archivo.unlink()

    return {"success": True, "message": "Adjunto eliminado"}