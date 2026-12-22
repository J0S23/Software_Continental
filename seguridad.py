# Defensas HTTP comunes a toda la app (se conectan en app.py):
#   - limite de tamaño del cuerpo, para que nadie llene la memoria del servidor;
#   - rechazo de escrituras que vienen de otro sitio web (CSRF);
#   - cabeceras de seguridad, y "no guardar en cache" para datos y descargas.
# Tambien limita que puede abrir reportlab al armar un PDF.
import re
from urllib.parse import urlsplit

from reportlab import rl_config
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from configuracion import ORIGENES_PERMITIDOS, PRODUCCION

# Un Paragraph de reportlab entiende <img src="...">: sin esto, un texto guardado
# por un usuario podia hacer que el servidor visitara una URL. La defensa es
# escapar los textos (ver routers/actas.py); esto ademas impide las URL.
rl_config.trustedSchemes = ["data"]
rl_config.trustedHosts = ["sin-hosts-permitidos.invalid"]

LIMITE_CUERPO = 1 * 1024 * 1024
LIMITE_CUERPO_ARCHIVOS = 11 * 1024 * 1024  # 10 MB del archivo + el resto del formulario
RUTAS_CON_ARCHIVOS = ("/api/adjuntos", "/api/importar/")
RUTAS_DOCUMENTACION = ("/docs", "/redoc")
METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}

CABECERAS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
# Solo se carga lo que sirve la propia app: un script inyectado no corre.
CSP = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


def descarga(nombre):
    """Cabecera para bajar un archivo. Lo que no sea letra, numero o guion se
    cambia por "_": el nombre puede traer texto escrito por un usuario."""
    base, _, extension = nombre.rpartition(".")
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", base)
    return {"Content-Disposition": f'attachment; filename="{limpio}.{extension}"'}


def _origen_ajeno(cabeceras):
    """True si el navegador dice que la peticion viene de otro sitio. Los
    clientes que no son navegadores no mandan estas cabeceras ni cookies ajenas."""
    origen = cabeceras.get("origin")
    if origen is None:
        return cabeceras.get("sec-fetch-site") == "cross-site"
    if origen in ORIGENES_PERMITIDOS:
        return False
    return urlsplit(origen).netloc.lower() != (cabeceras.get("host") or "").lower()


class SeguridadMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        ruta = scope["path"]
        cabeceras = Headers(scope=scope)
        limite = LIMITE_CUERPO_ARCHIVOS if ruta.startswith(RUTAS_CON_ARCHIVOS) else LIMITE_CUERPO
        mensaje_limite = f"La peticion supera el limite de {limite // (1024 * 1024)} MB"
        es_https = PRODUCCION or scope.get("scheme") == "https"

        recibido = 0

        async def enviar(mensaje):
            if recibido > limite:
                return  # la respuesta la da el rechazo de abajo
            await enviar_con_cabeceras(mensaje)

        async def enviar_con_cabeceras(mensaje):
            if mensaje["type"] == "http.response.start":
                salida = MutableHeaders(scope=mensaje)
                for nombre, valor in CABECERAS.items():
                    salida.setdefault(nombre, valor)
                if not ruta.startswith(RUTAS_DOCUMENTACION):
                    salida.setdefault("Content-Security-Policy", CSP)
                if ruta.startswith(("/api", "/auth")):
                    salida.setdefault("Cache-Control", "no-store")
                if es_https:
                    salida.setdefault("Strict-Transport-Security", "max-age=31536000")
            await send(mensaje)

        async def rechazar(codigo, detalle):
            respuesta = JSONResponse({"success": False, "detail": detalle}, status_code=codigo)
            await respuesta(scope, receive, enviar_con_cabeceras)

        if scope["method"] not in METODOS_SEGUROS and _origen_ajeno(cabeceras):
            return await rechazar(403, "Peticion rechazada: viene de otro sitio.")

        declarado = cabeceras.get("content-length", "")
        if declarado.isdigit() and int(declarado) > limite:
            return await rechazar(413, mensaje_limite)

        async def recibir():
            # Sin Content-Length (envio por partes) se cuenta lo que va llegando.
            nonlocal recibido
            mensaje = await receive()
            recibido += len(mensaje.get("body", b""))
            if recibido > limite:
                raise HTTPException(status_code=413, detail=mensaje_limite)
            return mensaje

        try:
            await self.app(scope, recibir, enviar)
        except Exception:
            if recibido <= limite:
                raise
        if recibido > limite:
            await rechazar(413, mensaje_limite)
