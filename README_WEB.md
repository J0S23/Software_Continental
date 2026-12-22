# Gestor de Datos Continental

Aplicacion web local construida con FastAPI, SQLite y JavaScript vanilla para registrar datos operacionales de Continental.

## Requisitos

- Python 3.8+
- Dependencias de `requirements.txt`

## Instalacion

```bash
pip install -r requirements.txt
```

## Ejecutar

```bash
python app.py
```

Abre en el navegador:

```text
http://127.0.0.1:5000/
```

FastAPI no abre el navegador automaticamente; el servidor queda activo en la terminal.

## Tipos disponibles

Los define `catalogo_modelos.py` (CRUD generico en `/api/{tipo}`):

- `clientes` (Clientes)
- `contactos_cliente` (Contactos de cliente)
- `sedes` (Sedes)
- `equipos` (Equipos)
- `tipos_insumo` (Consumibles)
- `costos_estandar` (Costos estandar)
- `contratos` (Contratos)
- `contrato_equipos` (Equipos por Contrato)
- `repuestos` (Repuestos)
- `servicios` (Servicios)
- `correctivos` (Correctivos)
- `mantenimientos_preventivos` (Mantenimientos Preventivos)
- `costos` (Costos)
- `cartera` (Cartera)
- `pagos` (Pagos)
- `compromisos_pago` (Compromisos de pago)
- `entregas_toner` (Entregas de Toner)
- `facturacion` (Facturacion)
- `actas` (Actas de instalacion, cambio y retiro)
- `equipos_respaldo` (Equipos de Respaldo)
- `usuarios` (Usuarios)
- `lecturas` (Lecturas)
- `rentabilidad` (Rentabilidad)

## API

| Metodo | Ruta | Descripcion |
| --- | --- | --- |
| `GET` | `/` | Interfaz web |
| `GET` | `/api/tipos` | Lista de tipos disponibles |
| `GET` | `/api/configuracion` | Campos usados por el frontend |
| `GET` | `/api/{tipo}` | Lista registros del tipo indicado |
| `POST` | `/api/{tipo}` | Crea un registro |
| `PUT` | `/api/{tipo}/{id}` | Edita un registro |
| `DELETE` | `/api/{tipo}/{id}` | Elimina un registro |

Ejemplo para crear un cliente:

```json
{
  "cliente_id": "CLI-001",
  "nombre": "Cliente de ejemplo S.A.S.",
  "tipo_cliente": "empresa_privada",
  "estado_cliente": "activo",
  "condicion_pago": "Credito 30 dias",
  "estado_cartera_cliente": "Al dia"
}
```

Para editar un cliente, envia los mismos campos con `PUT`. Si agregas `motivo_cambio`, el texto queda en el historial:

```text
PUT /api/clientes/1
```

## Base de datos

La aplicacion funciona con SQLite (por defecto) o con PostgreSQL. El motor se elige con la variable `CONTINENTAL_DATABASE_URL` del archivo `.env`; no hay que tocar codigo.

- **SQLite (por defecto):** si la variable esta vacia, se usa el archivo `continental_app.db`. Ese archivo contiene datos de la app, asi que no se debe borrar como parte de una limpieza normal.
- **PostgreSQL:** es el motor previsto para cuando el sistema deje de correr solo en una maquina local.

### Usar PostgreSQL

1. Levantar un servidor Postgres. La forma mas simple en desarrollo es Docker (ver `docker-compose.yml`, que pide la clave por la variable `POSTGRES_PASSWORD`):

```bash
docker compose up -d
```

2. Instalar dependencias (incluye el driver `psycopg`):

```bash
pip install -r requirements.txt
```

3. En `.env`, apuntar la aplicacion al servidor (formato en `.env.example`; la clave sin espacios ni comillas):

```text
CONTINENTAL_DATABASE_URL=postgresql+psycopg://continental:TU_CLAVE@localhost:5432/continental
```

4. Con la base de Postgres recien creada y vacia, crear las tablas con Alembic **antes de arrancar la app** (la migracion base `f6d9e4a7b58c` crea el esquema completo y las siguientes lo llevan a la version actual):

```bash
alembic upgrade head
```

Si la app ya arranco sobre la base vacia (`crear_tablas()` crea las tablas pero no la marca de Alembic), marcala con `alembic stamp head`. Si la base ya tiene tablas y esta marcada, `alembic upgrade head` aplica solo las migraciones pendientes.

**Bases anteriores al paso 23:** las 14 migraciones viejas se juntaron en la migracion base, que conserva el id de la ultima (`f6d9e4a7b58c`). Una base que ya estaba en `f6d9e4a7b58c` sigue normal con `alembic upgrade head`. Una base en una version mas vieja debe subir primero a `f6d9e4a7b58c` con el codigo de main anterior al paso 23. La migracion `a8b0e6c9d17f` se detiene sin cambiar nada si hay registros obligatorios que apuntan a datos inexistentes (por ejemplo pagos de una factura borrada) y dice cuales son.

5. Crear el usuario administrador: `python crear_admin_inicial.py`. Si ese administrador olvida su contraseña y no hay otro que se la restablezca: `python crear_admin_inicial.py --restablecer`.

### Pruebas con PostgreSQL

Por defecto `pytest` usa SQLite temporal. Para correrlas sobre Postgres, crear una base aparte cuyo nombre contenga `test` (las pruebas borran todas sus tablas) y definir:

```bash
TEST_DATABASE_URL=postgresql+psycopg://continental:TU_CLAVE@localhost:5432/continental_test pytest
```

En PowerShell: `$env:TEST_DATABASE_URL="..."; pytest`.

### Al desplegar

- `CONTINENTAL_ENTORNO=produccion` cuando el servidor ya tenga HTTPS. Enciende la cookie `Secure` y HSTS, y apaga `/docs`.
- El proxy (Caddy, nginx) debe pasar la cabecera `Host` original: la app la compara con `Origin` para rechazar peticiones de otros sitios.
- Si el proxy corre en otra maquina o contenedor, define `FORWARDED_ALLOW_IPS` con su IP al arrancar uvicorn. Sin eso, el limite de intentos ve a todos los usuarios como si fueran uno solo. Nunca uses `*` si la app se puede alcanzar sin pasar por el proxy.

- Solo el servidor de la aplicacion debe poder llegar a Postgres; los usuarios entran por la aplicacion, no a la base.
- `CONTINENTAL_SECRET_KEY` debe ser la misma en todas las instancias de la app.
- La carpeta `adjuntos/` vive en disco: necesita almacenamiento persistente.
- Respaldos: `docker exec continental-pg pg_dump -U continental continental > respaldo.sql`.

## Migraciones

Los cambios de esquema (agregar/quitar columnas o tablas) van por Alembic, no a mano:

```bash
alembic revision --autogenerate -m "descripcion del cambio"
```

Revisa siempre el archivo generado en `alembic/versions/` antes de aplicarlo. Autogenerate compara los modelos contra la base real completa, asi que si hay diferencias previas sin migrar (drift) las va a incluir tambien -- no solo el cambio que queres hacer. Si el archivo trae de mas, edita `upgrade()`/`downgrade()` a mano para dejar solo lo que corresponde a este cambio, y deja el resto del drift para una migracion aparte y deliberada. Cuando el archivo refleja solo lo que queres:

```bash
alembic upgrade head
```

`crear_tablas()` (en `base_de_datos.py`, llamada desde `app.py` al arrancar) sigue existiendo, pero queda solo para levantar una base nueva y vacia en desarrollo o pruebas: crea las tablas que falten y nunca modifica una tabla que ya existe. No sirve para aplicar cambios de esquema a una base con datos -- eso es trabajo de Alembic.

## Organizacion

`app.py` queda como punto de entrada: monta los routers, importa los modelos que no tienen CRUD generico (para que `crear_tablas()` los registre) y arranca uvicorn. La configuracion de tablas y campos vive en `catalogo_modelos.py`, las operaciones de base de datos en `servicios_datos.py`, las rutas de pagina en `routers/paginas.py`, las rutas de datos en `routers/datos.py`, y la conexion a la base (Postgres o SQLite) en `base_de_datos.py`, junto con los tipos `Dinero` y `PrecioPorPagina` para valores en pesos. Los modelos SQLAlchemy de cada entidad viven en `Modulos/`.

```text
Continental.py/
|-- app.py                 punto de entrada
|-- base_de_datos.py       conexion, sesiones y tipos de dinero
|-- catalogo_modelos.py    tipos y campos del CRUD generico
|-- servicios_datos.py     operaciones del CRUD generico
|-- configuracion.py       variables de entorno
|-- alembic/               migraciones
|-- routers/               rutas HTTP
|-- Modulos/               modelos SQLAlchemy, enums y permisos
|-- Persistencia/          repositorios (acceso a datos)
|-- Servicio/              calculos y reglas de negocio
|-- templates/             index.html
|-- static/                style.css, fuentes y js/
`-- tests/                 pruebas (pytest)
```
