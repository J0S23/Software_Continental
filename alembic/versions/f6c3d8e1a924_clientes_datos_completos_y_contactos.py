"""clientes con datos completos (seccion 3) y tabla contactos_cliente

Revision ID: f6c3d8e1a924
Revises: e5b2c7d4a813
Create Date: 2026-12-19 06:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6c3d8e1a924'
down_revision: Union[str, Sequence[str], None] = 'e5b2c7d4a813'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS_CLIENTE = [
    ('nombre_comercial', sa.String()),
    ('digito_verificacion', sa.String()),
    ('regimen_tributario', sa.String()),
    ('sector_economico', sa.String()),
    ('actividad_principal', sa.String()),
    ('pagina_web', sa.String()),
    ('cupo_credito', sa.Float()),
    ('responsable_cartera', sa.String()),
    ('observaciones_financieras', sa.String()),
]


def upgrade() -> None:
    """Upgrade schema."""
    # Todas opcionales: los clientes que ya existen quedan con NULL.
    # Funciona igual en Postgres y en SQLite (batch_alter_table).
    with op.batch_alter_table('clientes') as batch_op:
        for nombre, tipo in COLUMNAS_CLIENTE:
            batch_op.add_column(sa.Column(nombre, tipo, nullable=True))

    op.create_table(
        'contactos_cliente',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cliente_id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(), nullable=False),
        sa.Column('cargo', sa.String(), nullable=True),
        sa.Column('area', sa.String(), nullable=True),
        sa.Column('telefono', sa.String(), nullable=True),
        sa.Column('celular', sa.String(), nullable=True),
        sa.Column('correo', sa.String(), nullable=True),
        sa.Column('tipo_contacto', sa.String(), nullable=True),
        sa.Column('contacto_principal', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('observaciones', sa.String(), nullable=True),
        sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_contactos_cliente_id', 'contactos_cliente', ['id'])
    op.create_index('ix_contactos_cliente_cliente_id', 'contactos_cliente', ['cliente_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_contactos_cliente_cliente_id', table_name='contactos_cliente')
    op.drop_index('ix_contactos_cliente_id', table_name='contactos_cliente')
    op.drop_table('contactos_cliente')
    with op.batch_alter_table('clientes') as batch_op:
        for nombre, _ in reversed(COLUMNAS_CLIENTE):
            batch_op.drop_column(nombre)
