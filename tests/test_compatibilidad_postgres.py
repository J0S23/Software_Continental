# Pruebas de lo que cambio al pasar a PostgreSQL. Corren con SQLite (por
# defecto) y con Postgres (TEST_DATABASE_URL=...): deben pasar en los dos.
import os
import subprocess
import sys
from pathlib import Path

from base_de_datos import SessionLocal
from Modulos.Sedes import Sedes
from Persistencia.SedesRepositorio import SedesRepositorio
from servicios_datos import listar_registros
from tests.conftest import asegurar_referencias, asegurar_referencias_de

RAIZ = Path(__file__).resolve().parent.parent


def test_listado_generico_sale_ordenado_por_id_aunque_se_edite_un_registro():
    # En Postgres, sin ORDER BY, la fila editada pasaba al final de la lista.
    asegurar_referencias(clientes=970)
    db = SessionLocal()
    try:
        sedes = [Sedes(nombre_sede=f"ORDEN-{i}", cliente_id=970) for i in range(3)]
        db.add_all(sedes)
        db.commit()
        ids = [s.id for s in sedes]
        sedes[0].nombre_sede = "ORDEN-0-editada"
        db.commit()
    finally:
        db.close()

    listado = [r.id for r in listar_registros(SedesRepositorio) if r.id in ids]
    assert listado == sorted(ids)


def _alembic(url, *argumentos):
    entorno = {**os.environ, "CONTINENTAL_DATABASE_URL": url, "CONTINENTAL_SECRET_KEY": "x"}
    resultado = subprocess.run(
        [sys.executable, "-m", "alembic", *argumentos],
        cwd=RAIZ, env=entorno, capture_output=True, text=True, check=True,
    )
    return resultado.stdout + resultado.stderr


def test_alembic_en_base_vacia_crea_tablas_y_queda_marcada(tmp_path):
    # Antes, en SQLite la marca de version se perdia (no habia COMMIT) y en
    # Postgres las migraciones sobre una base existente no se guardaban.
    url = f"sqlite:///{tmp_path / 'vacia.db'}"
    _alembic(url, "upgrade", "head")
    assert "(head)" in _alembic(url, "current")
    # Si a alembic/env.py le falta un modelo, la siguiente migracion automatica propone BORRAR su tabla.
    _alembic(url, "check")

    # Bajar y volver a subir una migracion tambien queda guardado.
    _alembic(url, "downgrade", "-1")
    assert "(head)" not in _alembic(url, "current")
    _alembic(url, "upgrade", "head")
    assert "(head)" in _alembic(url, "current")
