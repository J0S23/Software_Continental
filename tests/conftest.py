import os

# Debe ir ANTES de importar cualquier modulo de la app: base_de_datos.py lee
# CONTINENTAL_DATABASE_URL al importarse (para fijar URL_BASE_DATOS) y
# configuracion.py exige CONTINENTAL_SECRET_KEY o lanza RuntimeError. Como
# load_dotenv() no sobreescribe variables ya definidas, esto tambien gana
# sobre cualquier .env real que exista en la maquina.
# Si defines TEST_DATABASE_URL (por ejemplo una base Postgres de pruebas), las
# pruebas corren en esa base. Si no, siguen usando SQLite como siempre.
URL_PRUEBAS = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_continental.db")
os.environ["CONTINENTAL_DATABASE_URL"] = URL_PRUEBAS
ES_SQLITE = URL_PRUEBAS.startswith("sqlite")
os.environ["CONTINENTAL_SECRET_KEY"] = "clave-de-pruebas-no-usar-en-produccion"

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext

from app import app
from base_de_datos import Base, crear_tablas, motor
from configuracion import limiter
from Modulos.enums import EstadoAprobacion, RolUsuario
from Persistencia.UsuariosRepositorio import UsuariosRepositorio

RUTA_BD_PRUEBA = Path(__file__).resolve().parent.parent / "test_continental.db"

# Mismo esquema de hash que routers/auth.py y crear_admin_inicial.py.
contexto_password = CryptContext(schemes=["bcrypt"], deprecated="auto")


@pytest.fixture(scope="session", autouse=True)
def preparar_base_datos():
    # Si una corrida anterior se corto (o Windows no dejo borrar el archivo),
    # queda un test_continental.db con el esquema VIEJO. crear_tablas() no
    # agrega columnas a tablas que ya existen, asi que hay que empezar limpio.
    motor.dispose()
    if ES_SQLITE:
        # SQLite: la base es un archivo, se borra el archivo.
        if RUTA_BD_PRUEBA.exists():
            RUTA_BD_PRUEBA.unlink()
    else:
        # Postgres: no hay archivo, se borran las tablas de los modelos.
        # Freno de seguridad: drop_all borra TODO, asi que la base debe ser de
        # pruebas (nombre con "test") y nunca la de desarrollo.
        assert "test" in (motor.url.database or ""), (
            "TEST_DATABASE_URL debe apuntar a una base de pruebas "
            "(el nombre debe contener 'test')"
        )
        Base.metadata.drop_all(motor)
    crear_tablas()
    yield
    # Sin dispose() el engine deja el archivo sqlite abierto y unlink() falla
    # en Windows con PermissionError (el archivo "esta siendo usado por otro
    # proceso").
    motor.dispose()
    if ES_SQLITE and RUTA_BD_PRUEBA.exists():
        RUTA_BD_PRUEBA.unlink()


@pytest.fixture(autouse=True)
def reiniciar_limite_de_login():
    # /auth/login permite 10 intentos por minuto (configuracion.limiter). La
    # suite completa hace mas logins que eso en menos de un minuto, asi que
    # cada prueba empieza con el contador en cero; si no, las ultimas
    # pruebas que inician sesion fallaban con 429 segun el orden en que corran.
    limiter.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def usuario_aprobado():
    """Crea un usuario ya aprobado (estado_aprobacion=APROBADO), igual que
    crear_admin_inicial.py, para poder probar login sin pasar por el flujo
    normal de registro + aprobacion manual. Devuelve el email y la
    contraseña en texto plano (la contraseña guardada en la base es el hash).
    """
    email = "usuario.prueba@test.com"
    password = "ClaveDePrueba123!"

    UsuariosRepositorio.agregar(
        nombre_usuario=email,
        email=email,
        rol=RolUsuario.ADMINISTRADOR_GENERAL,
        estado="Activo",
        password_hash=contexto_password.hash(password),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )

    return {"email": email, "password": password}
