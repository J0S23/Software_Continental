"""actas de instalacion, cambio y retiro (seccion 7)

Crea la tabla "actas" y copia alli los registros de "cambios_retiros" (con
numero CAM-MIG-<id> o RET-MIG-<id>). "cambios_retiros" no se toca: sale del
menu pero sus datos quedan; se borra en el paso 23 (limpieza del esquema).

Revision ID: e5c8d3f6a479
Revises: d4a7b2c5e368
Create Date: 2026-12-20 03:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5c8d3f6a479'
down_revision: Union[str, Sequence[str], None] = 'd4a7b2c5e368'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDICES = (
    ('ix_actas_id', ['id'], False),
    ('ix_actas_numero_acta', ['numero_acta'], True),
    ('ix_actas_tipo_acta', ['tipo_acta'], False),
    ('ix_actas_contrato_id', ['contrato_id'], False),
    ('ix_actas_equipo_id', ['equipo_id'], False),
)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'actas',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('numero_acta', sa.String(), nullable=False),
        sa.Column('tipo_acta', sa.String(), nullable=False),
        sa.Column('cliente_id', sa.Integer(), nullable=True),
        sa.Column('contrato_id', sa.Integer(), nullable=True),
        sa.Column('equipo_id', sa.Integer(), nullable=False),
        sa.Column('equipo_nuevo_id', sa.Integer(), nullable=True),
        sa.Column('sede', sa.String(), nullable=True),
        sa.Column('direccion', sa.String(), nullable=True),
        sa.Column('fecha_acta', sa.DateTime(), nullable=False),
        sa.Column('tecnico_responsable', sa.String(), nullable=True),
        sa.Column('persona_cliente', sa.String(), nullable=True),
        sa.Column('cargo_persona_cliente', sa.String(), nullable=True),
        sa.Column('contador_bn', sa.Integer(), nullable=True),
        sa.Column('contador_color', sa.Integer(), nullable=True),
        sa.Column('contador_escaner', sa.Integer(), nullable=True),
        sa.Column('contador_nuevo_bn', sa.Integer(), nullable=True),
        sa.Column('contador_nuevo_color', sa.Integer(), nullable=True),
        sa.Column('contador_nuevo_escaner', sa.Integer(), nullable=True),
        sa.Column('accesorios', sa.String(), nullable=True),
        sa.Column('toner_consumibles', sa.String(), nullable=True),
        sa.Column('estado_fisico', sa.String(), nullable=True),
        sa.Column('pruebas_realizadas', sa.String(), nullable=True),
        sa.Column('capacitacion_realizada', sa.Boolean(), nullable=True),
        sa.Column('motivo', sa.String(), nullable=True),
        sa.Column('recomendacion_tecnica', sa.String(), nullable=True),
        sa.Column('observaciones', sa.String(), nullable=True),
        sa.Column('firma_cliente', sa.String(), nullable=True),
        sa.Column('firma_tecnico', sa.String(), nullable=True),
        sa.Column('evidencia', sa.String(), nullable=True),
        sa.Column('asignacion_id', sa.Integer(), nullable=True),
        sa.Column('lectura_final_id', sa.Integer(), nullable=True),
        sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
    )
    for nombre, columnas, unico in INDICES:
        op.create_index(nombre, 'actas', columnas, unique=unico)

    op.execute(
        "INSERT INTO actas (numero_acta, tipo_acta, cliente_id, contrato_id, equipo_id, equipo_nuevo_id, "
        "fecha_acta, tecnico_responsable, persona_cliente, contador_bn, motivo, observaciones, fecha_creacion) "
        "SELECT CASE WHEN LOWER(tipo_evento) = 'cambio' THEN 'CAM-MIG-' ELSE 'RET-MIG-' END || CAST(id AS VARCHAR), "
        "LOWER(tipo_evento), cliente_id, contrato_id, equipo_id, equipo_reemplazo_id, "
        "COALESCE(fecha_evento, fecha_creacion, CURRENT_TIMESTAMP), tecnico_responsable, persona_recibe, "
        "contador_final, motivo, observaciones, fecha_creacion "
        "FROM cambios_retiros WHERE equipo_id IS NOT NULL AND LOWER(tipo_evento) IN ('cambio', 'retiro')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    for nombre, _, _ in reversed(INDICES):
        op.drop_index(nombre, table_name='actas')
    op.drop_table('actas')
