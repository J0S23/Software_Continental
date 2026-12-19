"""lecturas con contador de escaner y flujo de validacion (seccion 8)

Revision ID: c3f6a1b4d257
Revises: b2e5f0a3c146
Create Date: 2026-12-19 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f6a1b4d257'
down_revision: Union[str, Sequence[str], None] = 'b2e5f0a3c146'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS_LECTURA = [
    ('contador_escaner', sa.Integer()),
    ('responsable_lectura', sa.String()),
    ('evidencia_lectura', sa.String()),
    ('observaciones', sa.String()),
    ('validada_por_id', sa.Integer()),
    ('fecha_validacion', sa.DateTime()),
    ('motivo_observacion', sa.String()),
    ('factura_id', sa.Integer()),
]


def upgrade() -> None:
    """Upgrade schema."""
    # Todas opcionales: los registros que ya existen quedan con NULL.
    # Funciona igual en Postgres y en SQLite (batch_alter_table).
    with op.batch_alter_table('lecturas') as batch_op:
        for nombre, tipo in COLUMNAS_LECTURA:
            batch_op.add_column(sa.Column(nombre, tipo, nullable=True))
    op.create_index('ix_lecturas_estado_lectura', 'lecturas', ['estado_lectura'])

    with op.batch_alter_table('equipos') as batch_op:
        batch_op.add_column(sa.Column('contador_inicial_escaner', sa.Integer(), nullable=True))
    with op.batch_alter_table('contrato_equipos') as batch_op:
        batch_op.add_column(sa.Column('contador_inicial_escaner', sa.Integer(), nullable=True))

    # Lecturas sin estado (o con el "N.A" que deja la importacion de Excel)
    # pasan a "registrada": ya tienen contadores y les falta validarse.
    op.execute(
        "UPDATE lecturas SET estado_lectura = 'registrada' "
        "WHERE estado_lectura IS NULL OR estado_lectura IN ('', 'N.A')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('contrato_equipos') as batch_op:
        batch_op.drop_column('contador_inicial_escaner')
    with op.batch_alter_table('equipos') as batch_op:
        batch_op.drop_column('contador_inicial_escaner')

    op.drop_index('ix_lecturas_estado_lectura', table_name='lecturas')
    with op.batch_alter_table('lecturas') as batch_op:
        for nombre, _ in reversed(COLUMNAS_LECTURA):
            batch_op.drop_column(nombre)
