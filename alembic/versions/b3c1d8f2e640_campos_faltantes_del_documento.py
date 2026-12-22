"""campos que faltaban del documento de requerimientos

- historial.motivo: motivo del cambio (seccion 21).
- mantenimientos_preventivos: toner revisado, estado del equipo despues,
  recomendaciones, firma y evidencia (seccion 13.1).
- equipos_respaldo: estado del equipo principal y del respaldo al retiro
  (seccion 14).
- rentabilidad.accion_sugerida: en observacion, para renegociar o para
  finalizar (seccion 15.3).

Revision ID: b3c1d8f2e640
Revises: a8b0e6c9d17f
Create Date: 2026-12-21 23:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b3c1d8f2e640'
down_revision: Union[str, Sequence[str], None] = 'a8b0e6c9d17f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS = {
    'historial': [('motivo', sa.String())],
    'mantenimientos_preventivos': [
        ('toner_revisado', sa.Boolean()),
        ('estado_equipo_despues', sa.String()),
        ('recomendaciones_tecnicas', sa.String()),
        ('firma_cliente', sa.String()),
        ('evidencia', sa.String()),
    ],
    'equipos_respaldo': [
        ('estado_equipo_principal', sa.String()),
        ('estado_respaldo_retiro', sa.String()),
    ],
    'rentabilidad': [('accion_sugerida', sa.String())],
}


def upgrade() -> None:
    for tabla, columnas in COLUMNAS.items():
        for nombre, tipo in columnas:
            op.add_column(tabla, sa.Column(nombre, tipo, nullable=True))


def downgrade() -> None:
    for tabla, columnas in COLUMNAS.items():
        with op.batch_alter_table(tabla) as batch_op:
            for nombre, _ in columnas:
                batch_op.drop_column(nombre)
