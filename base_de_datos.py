# Configuracion central de SQLAlchemy: motor, fabrica de sesiones y clase Base
# de la que heredan todos los modelos ORM del proyecto. Tambien centraliza la
# configuracion de logging de toda la app (ver `logger` mas abajo).
import logging
import math
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Numeric, create_engine, event, func, select
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.types import TypeDecorator

BASE_DIR = Path(__file__).resolve().parent

# Carga las variables del archivo .env (si existe) al entorno del proceso,
# ANTES de leer CONTINENTAL_DATABASE_URL mas abajo. Se llama aqui tambien
# (y no solo en configuracion.py) para que esto funcione sin importar el
# orden de imports -- load_dotenv() no hace nada si el .env no existe.
load_dotenv(BASE_DIR / ".env")

RUTA_LOGS = BASE_DIR / "logs"
RUTA_LOGS.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        # Rota a los 5 MB y guarda 5 archivos: el log no puede llenar el disco.
        RotatingFileHandler(RUTA_LOGS / "app.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

# Logger reutilizable para toda la app: from base_de_datos import logger.
logger = logging.getLogger("continental")

URL_BASE_DATOS = os.environ.get(
    "CONTINENTAL_DATABASE_URL", "sqlite:///./continental_app.db"
)

# check_same_thread=False porque FastAPI puede atender una request en un thread
# distinto al que abrio la conexion (SQLite por defecto lo prohibe). Otros
# motores (Postgres, MySQL, etc.) no aceptan este argumento.
CONNECT_ARGS = (
    {"check_same_thread": False} if URL_BASE_DATOS.startswith("sqlite") else {}
)
# pool_pre_ping: antes de usar una conexion guardada en el pool, verifica que
# siga viva. Con Postgres, si el servidor se reinicia (ej. docker compose
# restart) las conexiones viejas quedan muertas y la primera peticion fallaba.
motor = create_engine(URL_BASE_DATOS, connect_args=CONNECT_ARGS, pool_pre_ping=True)

if URL_BASE_DATOS.startswith("sqlite"):
    # Paso 23: SQLite no revisa las llaves foraneas si no se le pide en cada
    # conexion. Asi se comporta igual que Postgres (no deja guardar un
    # contrato de un cliente que no existe ni borrar un cliente con contratos).
    # Solo para el motor de la app: Alembic usa su propio motor, porque al
    # recrear tablas en SQLite (batch_alter_table) las llaves deben ir apagadas.
    @event.listens_for(motor, "connect")
    def _activar_llaves_foraneas(conexion, _registro):
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
SesionLocal = sessionmaker(autocommit=False, autoflush=False, bind=motor)
Base = declarative_base()


class _Decimal(TypeDecorator):
    """Columna NUMERIC exacta que en Python se lee como float (paso 23).

    La base guarda el valor exacto, sin los errores de redondeo de Float, y el
    codigo sigue sumando floats como antes (asdecimal=False). Al guardar se
    redondea a la escala, asi SQLite (que no aplica la escala) y Postgres
    terminan con el mismo valor."""

    impl = Numeric
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None or value == "":
            return None
        value = float(value)
        if not math.isfinite(value):
            # NaN pasa cualquier comparacion ("NaN > saldo" es falso) y danaria
            # las sumas de todos los informes.
            raise ValueError("El valor debe ser un numero finito")
        return round(value, self.impl.scale)


class Dinero(_Decimal):
    """Valores en pesos: Numeric(14, 2)."""

    def __init__(self):
        super().__init__(14, 2, asdecimal=False)


class PrecioPorPagina(_Decimal):
    """Precio de una pagina o escaneo adicional: Numeric(14, 4), porque puede
    tener fracciones de peso."""

    def __init__(self):
        super().__init__(14, 4, asdecimal=False)


def reservar_turno(db, clave):
    """Hace esperar a otra transaccion que pida la misma clave hasta que esta
    termine. Para reglas de "no repetido" que revisan antes de guardar: sin
    esto, dos peticiones a la vez revisan, no ven nada y guardan las dos.
    SQLite no lo necesita: solo deja escribir a uno."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(clave))))


def crear_tablas():
    # Crea las tablas que falten segun los modelos que hereden de Base.
    # No modifica tablas ya existentes (no es una migracion).
    Base.metadata.create_all(bind=motor)


# Alias de compatibilidad para archivos antiguos.
DATABASE_URL = URL_BASE_DATOS
engine = motor
SessionLocal = SesionLocal
