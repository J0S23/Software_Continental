# Configuracion global compartida por toda la app: rutas base, clave secreta
# y limiter de rate limiting (slowapi).
import os
from pathlib import Path

from dotenv import load_dotenv
from slowapi import Limiter
from slowapi.util import get_remote_address

BASE_DIR = Path(__file__).resolve().parent

# Carga las variables del archivo .env (si existe) al entorno del proceso,
# ANTES de leer cualquier os.environ.get(...) de aqui para abajo. Si no hay
# .env (ej. en un servidor donde las variables ya se definieron a mano o via
# el orquestador de despliegue), load_dotenv() simplemente no hace nada --
# no falla ni exige que el archivo exista.
load_dotenv(BASE_DIR / ".env")

RUTA_STATIC = BASE_DIR / "static"
RUTA_TEMPLATES = BASE_DIR / "templates"
RUTA_ADJUNTOS = BASE_DIR / "adjuntos"
RUTA_ADJUNTOS.mkdir(exist_ok=True)

SECRET_KEY = os.environ.get("CONTINENTAL_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(
        "Falta la variable de entorno CONTINENTAL_SECRET_KEY. Definela en un "
        "archivo .env en la raiz del proyecto (ver .env.example) o expórtala "
        "en tu entorno antes de iniciar la aplicacion -- ya no se permite un "
        "valor por defecto, porque firma las cookies de sesion y un valor "
        "conocido permite forjarlas."
    )
if len(SECRET_KEY) < 32:
    raise RuntimeError(
        "CONTINENTAL_SECRET_KEY es muy corta (minimo 32 caracteres): una clave "
        "adivinable permite forjar la sesion de cualquier usuario. Genera una con: "
        'python -c "import secrets; print(secrets.token_hex(32))"'
    )

# "produccion" enciende lo que necesita HTTPS (cookie Secure, HSTS) y apaga la
# documentacion de la API. En el computador de desarrollo se deja sin definir.
ENTORNO = os.environ.get("CONTINENTAL_ENTORNO", "desarrollo").strip().lower()
if ENTORNO not in ("desarrollo", "produccion"):
    raise RuntimeError("CONTINENTAL_ENTORNO debe ser 'desarrollo' o 'produccion'.")
PRODUCCION = ENTORNO == "produccion"
# /docs muestra toda la API: apagada salvo que se pida, y nunca en produccion.
MOSTRAR_DOCS = not PRODUCCION and os.environ.get("CONTINENTAL_DOCS") == "1"

# Origenes permitidos para CORS. A diferencia de CONTINENTAL_SECRET_KEY, esta
# si tiene un default (no rompe nada si falta): cubre el uso local actual
# (frontend servido por la misma app en 127.0.0.1/localhost:5000).
ORIGENES_PERMITIDOS = [
    origen.strip().rstrip("/")
    for origen in (os.environ.get("CONTINENTAL_CORS_ORIGENS")
                   or "http://127.0.0.1:5000,http://localhost:5000").split(",")
    if origen.strip()
]
if "*" in ORIGENES_PERMITIDOS:
    raise RuntimeError(
        "CONTINENTAL_CORS_ORIGENS no puede ser '*': cualquier sitio web podria usar "
        "la sesion de quien lo visite. Escribe los dominios exactos."
    )

# Umbrales de clasificacion de rentabilidad por contrato (paso 10, seccion 15
# del documento). Margen = utilidad / ingreso sin IVA * 100.
#   utilidad < 0                  -> perdida
#   margen < MARGEN_MINIMO        -> baja
#   margen < MARGEN_ALTO          -> media
#   margen >= MARGEN_ALTO         -> alta
# Se cambian en el .env sin tocar codigo; la API tambien acepta
# ?margen_minimo=...&margen_alto=... para simular otros umbrales.
MARGEN_MINIMO = float(os.environ.get("CONTINENTAL_MARGEN_MINIMO", "15"))
MARGEN_ALTO = float(os.environ.get("CONTINENTAL_MARGEN_ALTO", "30"))

# Limiter global de slowapi (clave = IP del cliente). Se registra en app.py
# via app.state.limiter + SlowAPIMiddleware; se usa en routers/auth.py con
# el decorador @limiter.limit(...) sobre /auth/login.
limiter = Limiter(key_func=get_remote_address)