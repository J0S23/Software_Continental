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
from base_de_datos import Base, SesionLocal, crear_tablas, motor
from configuracion import limiter
from Modulos.enums import EstadoAprobacion, RolUsuario
from Modulos.IntentosAcceso import IntentoAcceso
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
    with SesionLocal() as sesion:
        sesion.query(IntentoAcceso).delete()
        sesion.commit()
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

    if UsuariosRepositorio.obtener_por_email(email):
        return {"email": email, "password": password}
    UsuariosRepositorio.agregar(
        nombre_usuario=email,
        email=email,
        rol=RolUsuario.ADMINISTRADOR_GENERAL,
        estado="Activo",
        password_hash=contexto_password.hash(password),
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )

    return {"email": email, "password": password}


# --- Paso 23: llaves foraneas reales ----------------------------------------
# Muchas pruebas usan ids inventados (cliente 4701, contrato 7701...) porque
# antes la base no revisaba que existieran. Con llaves foraneas eso falla, asi
# que estas pruebas crean primero el registro "padre" minimo con ese mismo id.
# Los padres quedan en estados que no cuentan en informes ni alertas (contrato
# anulado sin fechas, equipo retirado, factura anulada).

def _padre(tabla, registro_id):
    from Modulos.Clientes import Clientes
    from Modulos.Contratos import Contratos
    from Modulos.Equipos import Equipos
    from Modulos.Facturacion import Facturacion
    from Modulos.enums import EstadoFactura

    if tabla == "clientes":
        return Clientes(id=registro_id, nombre=f"Cliente de prueba {registro_id}")
    if tabla == "contratos":
        return Contratos(id=registro_id, numero_contrato=f"PRUEBA-{registro_id}", estado_contrato="anulado")
    if tabla == "equipos":
        return Equipos(id=registro_id, numero_serie=f"PRUEBA-{registro_id}", estado_equipo="retirado")
    if tabla == "facturacion":
        return Facturacion(id=registro_id, numero_factura=f"PRUEBA-{registro_id}", estado_factura=EstadoFactura.ANULADA)
    raise ValueError(tabla)


def asegurar_referencias(clientes=(), contratos=(), equipos=(), facturas=()):
    """Crea (si no existen) los clientes, contratos, equipos y facturas con
    esos ids. Acepta un id suelto o una lista. En Postgres mueve la secuencia
    del id para que los registros que se creen despues no choquen."""
    from sqlalchemy import text
    from base_de_datos import SesionLocal

    def lista(valor):
        if valor is None:
            return []
        return [valor] if isinstance(valor, int) else [v for v in valor if v is not None]

    pedidos = {"clientes": lista(clientes), "contratos": lista(contratos),
               "equipos": lista(equipos), "facturacion": lista(facturas)}
    sesion = SesionLocal()
    try:
        for tabla, ids in pedidos.items():
            creados = False
            for registro_id in ids:
                modelo = type(_padre(tabla, 0))
                if sesion.get(modelo, registro_id) is None:
                    sesion.add(_padre(tabla, registro_id))
                    sesion.flush()
                    creados = True
            if creados and not ES_SQLITE:
                sesion.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('{tabla}', 'id'), (SELECT MAX(id) FROM {tabla}))"
                ))
        sesion.commit()
    finally:
        sesion.close()


def asegurar_referencias_de(*objetos):
    """Igual que asegurar_referencias, leyendo cliente_id, contrato_id,
    equipo_id y factura_id de objetos del ORM o de diccionarios."""
    def valor(objeto, campo):
        return objeto.get(campo) if isinstance(objeto, dict) else getattr(objeto, campo, None)

    asegurar_referencias(
        clientes=[valor(o, "cliente_id") for o in objetos],
        contratos=[valor(o, "contrato_id") for o in objetos],
        equipos=[valor(o, "equipo_id") for o in objetos],
        facturas=[valor(o, "factura_id") for o in objetos],
    )
