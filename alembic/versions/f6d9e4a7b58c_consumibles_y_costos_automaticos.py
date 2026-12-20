"""catalogo de consumibles, costos estandar y costos automaticos (secciones 11 y 12)

- tipos_insumo: campos del catalogo de consumibles (12.1). El stock pasa a
  stock_disponible y se inicia con las unidades "disponibles" de insumos.
- entregas_toner: serial, referencia y fecha de la entrega anterior (12.2).
- correctivos: tipo_desplazamiento. equipos_respaldo: costo_estimado.
- costos: origen y origen_id para los costos generados solos.
- costos_estandar: tabla nueva con las 5 claves de 11.3 en 0.
- Genera en costos las filas de las entregas, correctivos y respaldos que ya
  existen, salvo cuando ya hay un costo digitado a mano del mismo tipo, equipo
  y periodo (para no contarlo dos veces).

Revision ID: f6d9e4a7b58c
Revises: e5c8d3f6a479
Create Date: 2026-12-20 06:00:00

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6d9e4a7b58c'
down_revision: Union[str, Sequence[str], None] = 'e5c8d3f6a479'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS_CONSUMIBLE = (
    ('codigo', sa.String()), ('referencia', sa.String()), ('marca', sa.String()),
    ('modelos_compatibles', sa.String()), ('tipo_consumible', sa.String()), ('color', sa.String()),
    ('stock_disponible', sa.Float()), ('proveedor', sa.String()), ('estado', sa.String()),
)
COSTOS_ESTANDAR = (
    ('visita_tecnica', 'Costo promedio por visita tecnica (mano de obra)', 'por visita'),
    ('desplazamiento_local', 'Costo promedio por desplazamiento local', 'por desplazamiento'),
    ('desplazamiento_fuera_ciudad', 'Costo promedio por desplazamiento fuera de ciudad', 'por desplazamiento'),
    ('depreciacion_mensual_equipo', 'Costo mensual estimado de depreciacion del equipo', 'por equipo al mes'),
    ('costo_por_pagina', 'Costo estimado por pagina (referencia)', 'por pagina'),
)
# Nombres de TipoCosto como los guarda SQLAlchemy (el nombre del miembro del Enum).
# Van como literal en el SQL para que Postgres los convierta al tipo enum.
TONER, REPUESTO, MANO_OBRA, DESPLAZAMIENTO, RESPALDO = (
    'TONER', 'REPUESTO', 'MANO_OBRA', 'DESPLAZAMIENTO', 'EQUIPO_RESPALDO',
)


def _periodo(fecha):
    if isinstance(fecha, str):
        fecha = datetime.fromisoformat(fecha[:19])
    fecha = fecha or datetime.utcnow()
    return f"{fecha.month:02d}-{fecha.year}"


def _insertar_costo(conn, tipo, origen, origen_id, fila):
    conn.execute(sa.text(
        "INSERT INTO costos (fecha_costo, periodo, cliente_id, contrato_id, equipo_id, tipo_costo, descripcion, "
        "cantidad, valor_unitario, valor_total, responsable, soporte, origen, origen_id, fecha_creacion) "
        f"VALUES (:fecha, :periodo, :cliente, :contrato, :equipo, '{tipo}', :descripcion, :cantidad, :unitario, "
        ":total, :responsable, :soporte, :origen, :origen_id, :creacion)"
    ), {**fila, "origen": origen, "origen_id": origen_id, "creacion": datetime.utcnow()})


def _generar_costos_existentes(conn):
    manuales = {
        (equipo, periodo, tipo)
        for equipo, periodo, tipo in conn.execute(sa.text(
            "SELECT equipo_id, periodo, CAST(tipo_costo AS VARCHAR) FROM costos WHERE origen IS NULL"
        ))
    }

    def ya_registrado(equipo, periodo, tipo):
        return (equipo, periodo, tipo) in manuales

    for e in conn.execute(sa.text(
        "SELECT e.id, e.fecha_entrega, e.periodo, e.cliente_id, e.contrato_id, e.equipo_id, e.cantidad, "
        "e.costo_unitario, e.costo_total, e.persona_entrega, e.evidencia_recibido, t.nombre "
        "FROM entregas_toner e LEFT JOIN tipos_insumo t ON t.id = e.tipo_insumo_id "
        "WHERE COALESCE(e.costo_total, 0) > 0"
    )).fetchall():
        periodo = e.periodo or _periodo(e.fecha_entrega)
        if ya_registrado(e.equipo_id, periodo, TONER):
            continue
        _insertar_costo(conn, TONER, 'entrega_toner', e.id, {
            "fecha": e.fecha_entrega, "periodo": periodo, "cliente": e.cliente_id, "contrato": e.contrato_id,
            "equipo": e.equipo_id, "descripcion": f"Entrega de {e.nombre or 'consumible'} (entrega {e.id})",
            "cantidad": e.cantidad or 0, "unitario": e.costo_unitario or 0, "total": e.costo_total,
            "responsable": e.persona_entrega or 'automatico', "soporte": e.evidencia_recibido,
        })

    for c in conn.execute(sa.text(
        "SELECT id, fecha_solicitud, fecha_creacion, cliente_id, contrato_id, equipo_id, tecnico_asignado, "
        "repuestos_utilizados, costo_repuestos, costo_mano_obra, costo_desplazamiento FROM correctivos"
    )).fetchall():
        fecha = c.fecha_solicitud or c.fecha_creacion
        periodo = _periodo(fecha)
        partes = (
            (REPUESTO, c.costo_repuestos, c.repuestos_utilizados or f"Repuestos correctivo {c.id}"),
            (MANO_OBRA, c.costo_mano_obra, f"Mano de obra correctivo {c.id}"),
            (DESPLAZAMIENTO, c.costo_desplazamiento, f"Desplazamiento correctivo {c.id}"),
        )
        for tipo, valor, descripcion in partes:
            if not valor or valor <= 0 or ya_registrado(c.equipo_id, periodo, tipo):
                continue
            _insertar_costo(conn, tipo, 'correctivo', c.id, {
                "fecha": fecha, "periodo": periodo, "cliente": c.cliente_id, "contrato": c.contrato_id,
                "equipo": c.equipo_id, "descripcion": descripcion, "cantidad": 1, "unitario": valor,
                "total": valor, "responsable": c.tecnico_asignado or 'automatico', "soporte": f"Correctivo {c.id}",
            })

    for r in conn.execute(sa.text(
        "SELECT id, fecha_instalacion, cliente_id, contrato_id, equipo_principal_id, equipo_respaldo_id, "
        "tecnico_responsable, costo_asociado FROM equipos_respaldo WHERE COALESCE(costo_asociado, 0) > 0"
    )).fetchall():
        periodo = _periodo(r.fecha_instalacion)
        if ya_registrado(r.equipo_principal_id, periodo, RESPALDO):
            continue
        _insertar_costo(conn, RESPALDO, 'equipo_respaldo', r.id, {
            "fecha": r.fecha_instalacion, "periodo": periodo, "cliente": r.cliente_id, "contrato": r.contrato_id,
            "equipo": r.equipo_principal_id,
            "descripcion": f"Equipo de respaldo {r.equipo_respaldo_id} (asignacion {r.id})",
            "cantidad": 1, "unitario": r.costo_asociado, "total": r.costo_asociado,
            "responsable": r.tecnico_responsable or 'automatico', "soporte": None,
        })


def upgrade() -> None:
    """Upgrade schema."""
    conn = op.get_bind()

    with op.batch_alter_table('tipos_insumo') as batch:
        for nombre, tipo in COLUMNAS_CONSUMIBLE:
            batch.add_column(sa.Column(nombre, tipo, nullable=True))
        batch.create_index('ix_tipos_insumo_codigo', ['codigo'], unique=False)
        batch.create_index('ix_tipos_insumo_referencia', ['referencia'], unique=False)

    # Stock inicial = unidades disponibles (o sin estado) de la tabla insumos.
    op.execute(
        "UPDATE tipos_insumo SET stock_disponible = (SELECT COUNT(*) FROM insumos i "
        "WHERE i.tipo_insumo_id = tipos_insumo.id AND (i.estado IS NULL OR TRIM(i.estado) = '' "
        "OR LOWER(TRIM(i.estado)) = 'disponible'))"
    )
    op.execute("UPDATE tipos_insumo SET estado = CASE WHEN stock_disponible > 0 THEN 'activo' ELSE 'agotado' END")
    op.execute("UPDATE tipos_insumo SET referencia = nombre WHERE referencia IS NULL")
    op.execute(
        "UPDATE tipos_insumo SET tipo_consumible = CASE WHEN LOWER(nombre) LIKE '%toner%' "
        "OR LOWER(nombre) LIKE '%tóner%' THEN 'toner' ELSE 'otro' END"
    )

    with op.batch_alter_table('entregas_toner') as batch:
        batch.add_column(sa.Column('serial', sa.String(), nullable=True))
        batch.add_column(sa.Column('referencia', sa.String(), nullable=True))
        batch.add_column(sa.Column('fecha_entrega_anterior', sa.DateTime(), nullable=True))
    op.execute("UPDATE entregas_toner SET serial = (SELECT numero_serie FROM equipos WHERE equipos.id = entregas_toner.equipo_id)")
    op.execute(
        "UPDATE entregas_toner SET referencia = (SELECT COALESCE(referencia, nombre) FROM tipos_insumo "
        "WHERE tipos_insumo.id = entregas_toner.tipo_insumo_id)"
    )
    op.execute(
        "UPDATE entregas_toner SET fecha_entrega_anterior = (SELECT MAX(a.fecha_entrega) FROM entregas_toner a "
        "WHERE a.equipo_id = entregas_toner.equipo_id AND a.fecha_entrega < entregas_toner.fecha_entrega)"
    )

    with op.batch_alter_table('correctivos') as batch:
        batch.add_column(sa.Column('tipo_desplazamiento', sa.String(), nullable=True))

    with op.batch_alter_table('equipos_respaldo') as batch:
        batch.add_column(sa.Column('costo_estimado', sa.Boolean(), nullable=True, server_default=sa.false()))

    with op.batch_alter_table('costos') as batch:
        batch.add_column(sa.Column('origen', sa.String(), nullable=True))
        batch.add_column(sa.Column('origen_id', sa.Integer(), nullable=True))
        batch.create_index('ix_costos_origen', ['origen'], unique=False)
        batch.create_index('ix_costos_origen_id', ['origen_id'], unique=False)

    op.create_table(
        'costos_estandar',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('clave', sa.String(), nullable=False),
        sa.Column('descripcion', sa.String(), nullable=True),
        sa.Column('valor', sa.Float(), nullable=False),
        sa.Column('unidad', sa.String(), nullable=True),
        sa.Column('observaciones', sa.String(), nullable=True),
        sa.Column('fecha_actualizacion', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_costos_estandar_id', 'costos_estandar', ['id'], unique=False)
    op.create_index('ix_costos_estandar_clave', 'costos_estandar', ['clave'], unique=True)
    for clave, descripcion, unidad in COSTOS_ESTANDAR:
        conn.execute(sa.text(
            "INSERT INTO costos_estandar (clave, descripcion, valor, unidad, fecha_actualizacion) "
            "VALUES (:clave, :descripcion, 0, :unidad, :fecha)"
        ), {"clave": clave, "descripcion": descripcion, "unidad": unidad, "fecha": datetime.utcnow()})

    _generar_costos_existentes(conn)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM costos WHERE origen IS NOT NULL")
    op.drop_index('ix_costos_estandar_clave', table_name='costos_estandar')
    op.drop_index('ix_costos_estandar_id', table_name='costos_estandar')
    op.drop_table('costos_estandar')

    with op.batch_alter_table('costos') as batch:
        batch.drop_index('ix_costos_origen_id')
        batch.drop_index('ix_costos_origen')
        batch.drop_column('origen_id')
        batch.drop_column('origen')

    with op.batch_alter_table('equipos_respaldo') as batch:
        batch.drop_column('costo_estimado')

    with op.batch_alter_table('correctivos') as batch:
        batch.drop_column('tipo_desplazamiento')

    with op.batch_alter_table('entregas_toner') as batch:
        batch.drop_column('fecha_entrega_anterior')
        batch.drop_column('referencia')
        batch.drop_column('serial')

    with op.batch_alter_table('tipos_insumo') as batch:
        batch.drop_index('ix_tipos_insumo_referencia')
        batch.drop_index('ix_tipos_insumo_codigo')
        for nombre, _ in reversed(COLUMNAS_CONSUMIBLE):
            batch.drop_column(nombre)
