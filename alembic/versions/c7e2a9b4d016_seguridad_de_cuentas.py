"""seguridad de cuentas

- usuarios.email en minusculas y unico.
- usuarios.version_sesion: invalida las cookies viejas.
- usuarios.debe_cambiar_contrasena: tras una clave temporal.
- tabla intentos_acceso: bloqueo por intentos fallidos.

Si hay dos cuentas con el mismo correo la migracion se detiene sin cambiar
nada y dice cuales son: hay que borrar la que sobre.

Revision ID: c7e2a9b4d016
Revises: b3c1d8f2e640
Create Date: 2026-12-22 00:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7e2a9b4d016'
down_revision: Union[str, Sequence[str], None] = 'b3c1d8f2e640'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conexion = op.get_bind()
    repetidos = conexion.execute(sa.text(
        "SELECT LOWER(TRIM(email)), COUNT(*) FROM usuarios WHERE email IS NOT NULL "
        "GROUP BY LOWER(TRIM(email)) HAVING COUNT(*) > 1"
    )).all()
    if repetidos:
        raise RuntimeError(
            "Hay cuentas con el mismo correo; borra la que sobre y vuelve a correr la migracion: "
            + ", ".join(f"{correo} ({cantidad})" for correo, cantidad in repetidos)
        )
    op.execute("UPDATE usuarios SET email = LOWER(TRIM(email)) WHERE email IS NOT NULL")
    # Desde ahora solo entra quien este "Activo": las cuentas sin estado seguian entrando.
    op.execute("UPDATE usuarios SET estado = 'Activo' WHERE estado IS NULL OR TRIM(estado) = ''")
    op.add_column('usuarios', sa.Column('version_sesion', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('usuarios', sa.Column('debe_cambiar_contrasena', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index(op.f('ix_usuarios_email'), 'usuarios', ['email'], unique=True)
    op.create_table(
        'intentos_acceso',
        sa.Column('clave', sa.String(), nullable=False),
        sa.Column('conteo', sa.Integer(), nullable=False),
        sa.Column('bloqueado_hasta', sa.DateTime(), nullable=True),
        sa.Column('ultimo', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('clave'),
    )


def downgrade() -> None:
    op.drop_table('intentos_acceso')
    op.drop_index(op.f('ix_usuarios_email'), table_name='usuarios')
    with op.batch_alter_table('usuarios') as batch_op:
        batch_op.drop_column('debe_cambiar_contrasena')
        batch_op.drop_column('version_sesion')
