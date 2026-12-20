"""correctivos en su propia tabla (seccion 13.2)

Pasa a "correctivos" las filas de "servicios" que eran casos de mantenimiento
correctivo (mantenimiento=CORRECTIVO y con algun dato del caso: falla, fechas,
diagnostico o estado). Conserva el id, asi los adjuntos, el historial y las
alertas descartadas siguen apuntando al mismo caso. Las filas de "servicios"
sin datos de caso (servicios ofrecidos en general) se quedan donde estan.
Las columnas de correctivo de "servicios" quedan sin uso; se borran en el
paso 23 (limpieza del esquema).

Revision ID: d4a7b2c5e368
Revises: c3f6a1b4d257
Create Date: 2026-12-20 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4a7b2c5e368'
down_revision: Union[str, Sequence[str], None] = 'c3f6a1b4d257'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _texto(columna):
    # Texto vacio o el "N.A" que deja la importacion de Excel cuentan como vacio.
    return f"NULLIF(NULLIF({columna}, ''), 'N.A')"


ES_CASO = (
    "CAST(mantenimiento AS VARCHAR) = 'CORRECTIVO' AND ("
    f"{_texto('falla_reportada')} IS NOT NULL OR {_texto('diagnostico')} IS NOT NULL "
    f"OR {_texto('estado_caso')} IS NOT NULL OR fecha_solicitud IS NOT NULL "
    "OR fecha_atencion IS NOT NULL OR fecha_solucion IS NOT NULL)"
)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'correctivos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('cliente_id', sa.Integer(), nullable=True),
        sa.Column('contrato_id', sa.Integer(), nullable=True),
        sa.Column('equipo_id', sa.Integer(), nullable=True),
        sa.Column('fecha_solicitud', sa.DateTime(), nullable=True),
        sa.Column('medio_solicitud', sa.String(), nullable=True),
        sa.Column('falla_reportada', sa.String(), nullable=True),
        sa.Column('prioridad', sa.String(), nullable=True),
        sa.Column('tecnico_asignado', sa.String(), nullable=True),
        sa.Column('fecha_atencion', sa.DateTime(), nullable=True),
        sa.Column('fecha_solucion', sa.DateTime(), nullable=True),
        sa.Column('diagnostico', sa.String(), nullable=True),
        sa.Column('actividad_realizada', sa.String(), nullable=True),
        sa.Column('repuestos_utilizados', sa.String(), nullable=True),
        sa.Column('costo_repuestos', sa.Float(), nullable=True),
        sa.Column('costo_mano_obra', sa.Float(), nullable=True),
        sa.Column('costo_desplazamiento', sa.Float(), nullable=True),
        sa.Column('requiere_respaldo', sa.Boolean(), nullable=True),
        sa.Column('estado_final_equipo', sa.String(), nullable=True),
        sa.Column('observaciones', sa.String(), nullable=True),
        sa.Column('firma_cliente', sa.String(), nullable=True),
        sa.Column('evidencia', sa.String(), nullable=True),
        sa.Column('estado_caso', sa.String(), nullable=True),
        sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
    )
    for columna in ('id', 'cliente_id', 'contrato_id', 'equipo_id'):
        op.create_index(f'ix_correctivos_{columna}', 'correctivos', [columna])

    op.execute(
        "INSERT INTO correctivos (id, cliente_id, contrato_id, equipo_id, fecha_solicitud, falla_reportada, "
        "prioridad, fecha_atencion, fecha_solucion, diagnostico, costo_repuestos, costo_mano_obra, "
        "costo_desplazamiento, requiere_respaldo, observaciones, estado_caso, fecha_creacion) "
        f"SELECT id, cliente_id, contrato_id, equipo_id, fecha_solicitud, {_texto('falla_reportada')}, "
        f"{_texto('prioridad')}, fecha_atencion, fecha_solucion, {_texto('diagnostico')}, costo_repuestos, "
        "costo_mano_obra, costo_desplazamiento, "
        "CASE WHEN LOWER(requiere_respaldo) IN ('si', 'sí', 'true', '1') THEN TRUE "
        "WHEN LOWER(requiere_respaldo) IN ('no', 'false', '0') THEN FALSE ELSE NULL END, "
        f"COALESCE({_texto('descripcion')}, {_texto('descripcion_mantenimiento')}), "
        f"{_texto('estado_caso')}, fecha_creacion "
        f"FROM servicios WHERE {ES_CASO}"
    )
    # Adjuntos e historial de esos casos pasan al tipo nuevo (mismo id).
    for tabla in ('adjuntos', 'historial'):
        op.execute(
            f"UPDATE {tabla} SET tipo_entidad = 'correctivos' "
            "WHERE tipo_entidad = 'servicios' AND entidad_id IN (SELECT id FROM correctivos)"
        )
    op.execute("DELETE FROM servicios WHERE id IN (SELECT id FROM correctivos)")

    if op.get_bind().dialect.name == 'postgresql':
        # Se insertaron ids a mano: el contador de ids debe seguir desde el mayor.
        op.execute(
            "SELECT setval(pg_get_serial_sequence('correctivos', 'id'), "
            "COALESCE((SELECT MAX(id) FROM correctivos), 0) + 1, false)"
        )


COLUMNAS_A_SERVICIOS = (
    "cliente_id, equipo_id, nombre_servicio, descripcion, precio, mantenimiento, "
    "repuestos_incluidos, toner_incluido, toner_respaldo_sitio, equipo_respaldo_incluido, estado, "
    "fecha_creacion, contrato_id, fecha_solicitud, falla_reportada, prioridad, fecha_atencion, "
    "fecha_solucion, diagnostico, costo_repuestos, costo_mano_obra, costo_desplazamiento, "
    "requiere_respaldo, estado_caso"
)
VALORES_DESDE_CORRECTIVOS = (
    "COALESCE(cliente_id, 0), equipo_id, 'Correctivo', observaciones, 0, 'CORRECTIVO', "
    "'No', 'No', 'No', 'No', 'Activo', fecha_creacion, contrato_id, fecha_solicitud, falla_reportada, "
    "prioridad, fecha_atencion, fecha_solucion, diagnostico, costo_repuestos, costo_mano_obra, "
    "costo_desplazamiento, CASE WHEN requiere_respaldo THEN 'Si' WHEN NOT requiere_respaldo THEN 'No' END, "
    "estado_caso"
)


def downgrade() -> None:
    """Downgrade schema."""
    # Los correctivos cuyo id sigue libre en "servicios" vuelven con el mismo id
    # (y se les devuelven adjuntos e historial). Los creados despues de la
    # migracion pueden chocar con un id de "servicios": esos vuelven con un id nuevo.
    libres = "id NOT IN (SELECT id FROM servicios)"
    for tabla in ('adjuntos', 'historial'):
        op.execute(
            f"UPDATE {tabla} SET tipo_entidad = 'servicios' WHERE tipo_entidad = 'correctivos' "
            f"AND entidad_id IN (SELECT id FROM correctivos WHERE {libres})"
        )
    # Primero los que chocan, con id = id + el mayor id de las dos tablas (asi no
    # pueden chocar con nada); luego los libres con su mismo id.
    op.execute(
        f"INSERT INTO servicios (id, {COLUMNAS_A_SERVICIOS}) "
        "SELECT id + (SELECT MAX(m) FROM (SELECT MAX(id) AS m FROM servicios "
        "UNION ALL SELECT MAX(id) FROM correctivos) AS maximos), "
        f"{VALORES_DESDE_CORRECTIVOS} FROM correctivos WHERE id IN (SELECT id FROM servicios)"
    )
    op.execute(
        f"INSERT INTO servicios (id, {COLUMNAS_A_SERVICIOS}) "
        f"SELECT id, {VALORES_DESDE_CORRECTIVOS} FROM correctivos WHERE {libres}"
    )
    if op.get_bind().dialect.name == 'postgresql':
        op.execute(
            "SELECT setval(pg_get_serial_sequence('servicios', 'id'), "
            "COALESCE((SELECT MAX(id) FROM servicios), 0) + 1, false)"
        )
    for columna in ('id', 'cliente_id', 'contrato_id', 'equipo_id'):
        op.drop_index(f'ix_correctivos_{columna}', table_name='correctivos')
    op.drop_table('correctivos')
