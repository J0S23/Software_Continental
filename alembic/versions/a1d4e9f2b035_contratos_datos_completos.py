"""contratos con datos completos (seccion 6: general, economico y servicio)

Revision ID: a1d4e9f2b035
Revises: f6c3d8e1a924
Create Date: 2026-12-19 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1d4e9f2b035'
down_revision: Union[str, Sequence[str], None] = 'f6c3d8e1a924'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS_CONTRATO = [
    # 6.1 Informacion general
    ('sede_id', sa.Integer()),
    ('ejecutivo_comercial', sa.String()),
    ('responsable_operativo', sa.String()),
    ('duracion_meses', sa.Integer()),
    ('numero_orden_compra', sa.String()),
    ('fecha_aprobacion', sa.DateTime()),
    ('fecha_instalacion', sa.DateTime()),
    ('fecha_proxima_renovacion', sa.DateTime()),
    ('observaciones_contractuales', sa.String()),
    # 6.3 Condiciones economicas
    ('descuento_mensual', sa.Float()),
    ('forma_pago', sa.String()),
    ('dia_corte', sa.Integer()),
    ('dia_facturacion', sa.Integer()),
    ('dia_maximo_pago', sa.Integer()),
    ('retenciones_aplicables', sa.String()),
    ('observaciones_economicas', sa.String()),
    # 6.4 Condiciones de servicio
    ('tiempo_respuesta_horas', sa.Integer()),
    ('tiempo_solucion_horas', sa.Integer()),
    ('horario_atencion', sa.String()),
    ('preventivo_incluido', sa.Boolean()),
    ('frecuencia_preventivo', sa.String()),
    ('correctivo_incluido', sa.Boolean()),
    ('repuestos_incluidos', sa.Boolean()),
    ('toner_incluido', sa.Boolean()),
    ('toner_respaldo_en_sitio', sa.Boolean()),
    ('equipo_respaldo_incluido', sa.Boolean()),
    ('condiciones_equipo_respaldo', sa.String()),
    ('servicios_excluidos', sa.String()),
    ('condiciones_electricas', sa.String()),
    ('penalidades', sa.String()),
    ('observaciones_servicio', sa.String()),
]


def upgrade() -> None:
    """Upgrade schema."""
    # Todas opcionales: los contratos que ya existen quedan con NULL.
    # Funciona igual en Postgres y en SQLite (batch_alter_table).
    with op.batch_alter_table('contratos') as batch_op:
        for nombre, tipo in COLUMNAS_CONTRATO:
            batch_op.add_column(sa.Column(nombre, tipo, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('contratos') as batch_op:
        for nombre, _ in reversed(COLUMNAS_CONTRATO):
            batch_op.drop_column(nombre)
