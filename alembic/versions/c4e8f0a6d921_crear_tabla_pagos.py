"""crear tabla pagos

Revision ID: c4e8f0a6d921
Revises: b81d5c2e7f13
Create Date: 2026-12-15 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4e8f0a6d921'
down_revision: Union[str, Sequence[str], None] = 'b81d5c2e7f13'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'pagos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('factura_id', sa.Integer(), nullable=False),
        sa.Column('cliente_id', sa.Integer(), nullable=True),
        sa.Column('contrato_id', sa.Integer(), nullable=True),
        sa.Column('fecha_pago', sa.DateTime(), nullable=False),
        sa.Column('valor', sa.Float(), nullable=False),
        sa.Column('medio_pago', sa.String(), nullable=True),
        sa.Column('referencia', sa.String(), nullable=True),
        sa.Column('observaciones', sa.String(), nullable=True),
        sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_pagos_id', 'pagos', ['id'])
    op.create_index('ix_pagos_factura_id', 'pagos', ['factura_id'])
    op.create_index('ix_pagos_cliente_id', 'pagos', ['cliente_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_pagos_cliente_id', table_name='pagos')
    op.drop_index('ix_pagos_factura_id', table_name='pagos')
    op.drop_index('ix_pagos_id', table_name='pagos')
    op.drop_table('pagos')
