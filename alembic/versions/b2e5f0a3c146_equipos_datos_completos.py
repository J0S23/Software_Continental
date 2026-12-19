"""equipos con datos completos (seccion 5: informacion general y tecnica)

Revision ID: b2e5f0a3c146
Revises: a1d4e9f2b035
Create Date: 2026-12-19 16:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2e5f0a3c146'
down_revision: Union[str, Sequence[str], None] = 'a1d4e9f2b035'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS_EQUIPO = [
    # 5.1 Informacion general
    ('codigo_interno', sa.String()),
    ('marca', sa.String()),
    ('funciones', sa.String()),
    ('velocidad_ppm', sa.Integer()),
    ('tamano_papel', sa.String()),
    ('capacidad_mensual', sa.Integer()),
    ('anio_fabricacion', sa.Integer()),
    ('fecha_ingreso', sa.DateTime()),
    ('proveedor', sa.String()),
    ('valor_adquisicion', sa.Float()),
    ('valor_estimado_actual', sa.Float()),
    ('vida_util_meses', sa.Integer()),
    ('ubicacion_actual', sa.String()),
    ('observaciones', sa.String()),
    # 5.2 Informacion tecnica
    ('unidad_imagen', sa.String()),
    ('observaciones_tecnicas', sa.String()),
]


def upgrade() -> None:
    """Upgrade schema."""
    # Todas opcionales: los equipos que ya existen quedan con NULL.
    # Funciona igual en Postgres y en SQLite (batch_alter_table).
    with op.batch_alter_table('equipos') as batch_op:
        for nombre, tipo in COLUMNAS_EQUIPO:
            batch_op.add_column(sa.Column(nombre, tipo, nullable=True))
    op.create_index('ix_equipos_codigo_interno', 'equipos', ['codigo_interno'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_equipos_codigo_interno', table_name='equipos')
    with op.batch_alter_table('equipos') as batch_op:
        for nombre, _ in reversed(COLUMNAS_EQUIPO):
            batch_op.drop_column(nombre)
