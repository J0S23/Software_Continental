"""agregar IVA y otros cargos a contratos

Revision ID: a7c3e91b2d40
Revises: f34714ea9ba5
Create Date: 2026-12-11 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c3e91b2d40'
down_revision: Union[str, Sequence[str], None] = 'f34714ea9ba5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default para que los contratos que ya existen queden con un valor
    # valido (la columna es NOT NULL): sin IVA incluido, 19% y sin otros cargos.
    # batch_alter_table porque SQLite no permite ALTER de columnas directamente.
    with op.batch_alter_table('contratos') as batch_op:
        batch_op.add_column(sa.Column('incluye_iva', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column('porcentaje_iva', sa.Float(), nullable=False, server_default='19'))
        batch_op.add_column(sa.Column('otros_cargos_mensuales', sa.Float(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('contratos') as batch_op:
        batch_op.drop_column('otros_cargos_mensuales')
        batch_op.drop_column('porcentaje_iva')
        batch_op.drop_column('incluye_iva')