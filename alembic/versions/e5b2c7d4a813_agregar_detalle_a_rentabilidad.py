"""agregar detalle a rentabilidad (paginas, valores por pagina, clasificacion)

Revision ID: e5b2c7d4a813
Revises: d9a1b3c5e702
Create Date: 2026-12-15 06:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5b2c7d4a813'
down_revision: Union[str, Sequence[str], None] = 'd9a1b3c5e702'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columnas(tabla):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(tabla)}


def upgrade() -> None:
    """Upgrade schema."""
    # Todas opcionales: los registros viejos quedan con NULL hasta que se
    # recalcule el mes. Solo se agregan las que falten (crear_tablas() puede
    # haberlas creado ya si la tabla es nueva).
    nuevas = [
        sa.Column('paginas_producidas', sa.Integer(), nullable=True),
        sa.Column('ingreso_por_pagina', sa.Float(), nullable=True),
        sa.Column('costo_por_pagina', sa.Float(), nullable=True),
        sa.Column('clasificacion', sa.String(), nullable=True),
        sa.Column('desglose_costos', sa.Text(), nullable=True),
    ]
    existentes = _columnas('rentabilidad')
    faltantes = [c for c in nuevas if c.name not in existentes]
    if faltantes:
        with op.batch_alter_table('rentabilidad') as batch_op:
            for columna in faltantes:
                batch_op.add_column(columna)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('rentabilidad') as batch_op:
        batch_op.drop_column('desglose_costos')
        batch_op.drop_column('clasificacion')
        batch_op.drop_column('costo_por_pagina')
        batch_op.drop_column('ingreso_por_pagina')
        batch_op.drop_column('paginas_producidas')
