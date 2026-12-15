"""agregar empresa facturadora a contratos

Revision ID: b81d5c2e7f13
Revises: a7c3e91b2d40
Create Date: 2026-12-15 00:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b81d5c2e7f13'
down_revision: Union[str, Sequence[str], None] = 'a7c3e91b2d40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# SQLAlchemy guarda en la base el NOMBRE de cada opcion del Enum (no su texto).
EMPRESA_FACTURADORA = sa.Enum(
    'CONTINENTAL_LTDA', 'ASESORIAS_SERVICIOS_CONTINENTAL', 'OTRA',
    name='empresafacturadora',
)


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable: los contratos que ya existen quedan sin empresa hasta que
    # alguien la elija. La nueva opcion del Enum no necesita migracion en
    # SQLite (se guarda como texto).
    with op.batch_alter_table('contratos') as batch_op:
        batch_op.add_column(sa.Column('empresa_facturadora', EMPRESA_FACTURADORA, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('contratos') as batch_op:
        batch_op.drop_column('empresa_facturadora')
