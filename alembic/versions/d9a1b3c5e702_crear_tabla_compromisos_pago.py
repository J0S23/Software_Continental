"""crear tabla compromisos_pago

Revision ID: d9a1b3c5e702
Revises: c4e8f0a6d921
Create Date: 2026-12-15 02:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd9a1b3c5e702'
down_revision: Union[str, Sequence[str], None] = 'c4e8f0a6d921'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'compromisos_pago',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cliente_id', sa.Integer(), nullable=False),
        sa.Column('factura_id', sa.Integer(), nullable=True),
        sa.Column('valor_comprometido', sa.Float(), nullable=False),
        sa.Column('fecha_acuerdo', sa.DateTime(), nullable=True),
        sa.Column('fecha_compromiso', sa.DateTime(), nullable=False),
        sa.Column('responsable_seguimiento', sa.String(), nullable=True),
        sa.Column('cancelado', sa.String(), nullable=True),
        sa.Column('observaciones', sa.String(), nullable=True),
        sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_compromisos_pago_id', 'compromisos_pago', ['id'])
    op.create_index('ix_compromisos_pago_cliente_id', 'compromisos_pago', ['cliente_id'])
    op.create_index('ix_compromisos_pago_factura_id', 'compromisos_pago', ['factura_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_compromisos_pago_factura_id', table_name='compromisos_pago')
    op.drop_index('ix_compromisos_pago_cliente_id', table_name='compromisos_pago')
    op.drop_index('ix_compromisos_pago_id', table_name='compromisos_pago')
    op.drop_table('compromisos_pago')
