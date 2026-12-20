"""calidad de fondo (paso 23)

1. Limpieza de lo que quedo sin uso en pasos anteriores:
   - tabla "cambios_retiros" (sus datos se copiaron a "actas" en el paso 19);
   - tabla "insumos" (una fila por unidad; el stock vive en tipos_insumo desde
     el paso 20);
   - las columnas de correctivo de "servicios" (los casos estan en
     "correctivos" desde el paso 18);
   - tipos_insumo.precio pasa a llamarse costo_unitario.
2. Dinero en NUMERIC(14,2) en vez de Float (precio por pagina/escaneo
   adicional en NUMERIC(14,4)). Los valores se redondean al convertir.
3. periodo_num (AAAAMM, entero con indice) junto a cada "periodo" de texto,
   para ordenar y filtrar por periodo. Se llena aqui con el texto que ya hay;
   un periodo ilegible queda con periodo_num NULL (y se lista en la salida).
4. Llaves foraneas reales para cliente_id, contrato_id, equipo_id, factura_id,
   etc. Antes de crearlas:
   - las referencias rotas en columnas opcionales quedan en NULL (se informa
     cuantas en la salida del comando);
   - si hay referencias rotas en columnas obligatorias (pagos sin factura,
     sedes sin cliente...) la migracion se detiene y dice cuales son, para
     corregirlas a mano: no se borra ningun dato por cuenta propia.

El downgrade deshace el esquema, pero las tablas y columnas borradas vuelven
vacias: sus datos no se pueden recuperar.

Revision ID: a8b0e6c9d17f
Revises: f6d9e4a7b58c
Create Date: 2026-12-20 21:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a8b0e6c9d17f'
down_revision: Union[str, Sequence[str], None] = 'f6d9e4a7b58c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# tabla: [(columna, tabla destino, ondelete)]. Espejo de los ForeignKey de Modulos/.
LLAVES = {
    'cartera': [('cliente_id', 'clientes', None)],
    'contactos_cliente': [('cliente_id', 'clientes', None)],
    'sedes': [('cliente_id', 'clientes', None)],
    'contratos': [('cliente_id', 'clientes', None), ('sede_id', 'sedes', None)],
    'equipos': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None)],
    'facturacion': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None)],
    'rentabilidad': [('contrato_id', 'contratos', None), ('cliente_id', 'clientes', None)],
    'compromisos_pago': [('cliente_id', 'clientes', None), ('factura_id', 'facturacion', None)],
    'contrato_equipos': [('contrato_id', 'contratos', None), ('equipo_id', 'equipos', None)],
    'correctivos': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None), ('equipo_id', 'equipos', None)],
    'costos': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None), ('equipo_id', 'equipos', None), ('repuesto_id', 'repuestos', None)],
    'entregas_toner': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None), ('equipo_id', 'equipos', None), ('tipo_insumo_id', 'tipos_insumo', None)],
    'equipos_respaldo': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None), ('equipo_principal_id', 'equipos', None), ('equipo_respaldo_id', 'equipos', None)],
    'lecturas': [('equipo_id', 'equipos', None), ('contrato_id', 'contratos', None), ('cliente_id', 'clientes', None), ('validada_por_id', 'usuarios', 'SET NULL'), ('factura_id', 'facturacion', 'SET NULL')],
    'mantenimientos_preventivos': [('equipo_id', 'equipos', None), ('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None)],
    'pagos': [('factura_id', 'facturacion', None), ('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None)],
    'servicios': [('cliente_id', 'clientes', None), ('equipo_id', 'equipos', None)],
    'actas': [('cliente_id', 'clientes', None), ('contrato_id', 'contratos', None), ('equipo_id', 'equipos', None), ('equipo_nuevo_id', 'equipos', None), ('asignacion_id', 'contrato_equipos', 'SET NULL'), ('lectura_final_id', 'lecturas', 'SET NULL')],
}

# tabla: [(columna, decimales)]. Espejo de las columnas Dinero/PrecioPorPagina.
DINERO = {
    'clientes': [('cupo_credito', 2)],
    'costos_estandar': [('valor', 2)],
    'repuestos': [('precio', 2)],
    'tipos_insumo': [('costo_unitario', 2)],
    'cartera': [('monto', 2)],
    'contratos': [('valor_mensual_base', 2), ('valor_pagina_adicional_bn', 4), ('valor_pagina_adicional_color', 4), ('valor_escaneo_adicional', 4), ('otros_cargos_mensuales', 2), ('descuento_mensual', 2)],
    'equipos': [('valor_adquisicion', 2), ('valor_estimado_actual', 2)],
    'facturacion': [('valor_mensual_base', 2), ('valor_adicionales_bn', 2), ('valor_adicionales_color', 2), ('valor_adicionales_escaneo', 2), ('otros_cargos', 2), ('subtotal', 2), ('valor_iva', 2), ('impuesto_municipal', 2), ('impuesto_departamental', 2), ('impuesto_pro_deporte', 2), ('retenciones', 2), ('total_facturado', 2)],
    'rentabilidad': [('ingresos', 2), ('costos', 2), ('ganancia', 2)],
    'compromisos_pago': [('valor_comprometido', 2)],
    'correctivos': [('costo_repuestos', 2), ('costo_mano_obra', 2), ('costo_desplazamiento', 2)],
    'costos': [('valor_unitario', 2), ('valor_total', 2)],
    'entregas_toner': [('costo_unitario', 2), ('costo_total', 2)],
    'equipos_respaldo': [('costo_asociado', 2)],
    'pagos': [('valor', 2)],
    'servicios': [('precio', 2)],
}

TABLAS_CON_PERIODO = ['facturacion', 'rentabilidad', 'costos', 'entregas_toner', 'lecturas', 'mantenimientos_preventivos']

COLUMNAS_CORRECTIVO_SERVICIOS = (
    ('contrato_id', sa.Integer()), ('fecha_solicitud', sa.DateTime()), ('falla_reportada', sa.String()),
    ('prioridad', sa.String()), ('fecha_atencion', sa.DateTime()), ('fecha_solucion', sa.DateTime()),
    ('diagnostico', sa.String()), ('costo_repuestos', sa.Float()), ('costo_mano_obra', sa.Float()),
    ('costo_desplazamiento', sa.Float()), ('requiere_respaldo', sa.String()), ('estado_caso', sa.String()),
)


def _nombre_llave(tabla, columna):
    return f"fk_{tabla}_{columna}"


def _numero_periodo(texto):
    # Misma regla que Modulos/periodo.py (no se importa: una migracion no debe
    # depender del codigo de la app, que puede cambiar despues).
    try:
        partes = str(texto).strip().replace("/", "-").split("-")
        primero, segundo = int(partes[0]), int(partes[1])
        if len(partes) != 2:
            return None
    except (ValueError, IndexError):
        return None
    mes, anio = (segundo, primero) if primero > 12 else (primero, segundo)
    if not 1 <= mes <= 12 or not 2000 <= anio <= 2100:
        return None
    return anio * 100 + mes


def _huerfanas(tabla, columna, destino):
    return (
        f"{columna} IS NOT NULL AND NOT EXISTS "
        f"(SELECT 1 FROM {destino} d WHERE d.id = {tabla}.{columna})"
    )


def _columnas_obligatorias(conexion, tabla):
    return {c["name"] for c in sa.inspect(conexion).get_columns(tabla) if not c["nullable"]}


def _verificar_referencias_obligatorias(conexion):
    """Antes de tocar nada: en SQLite los cambios de esquema no se deshacen si
    la migracion falla a mitad, asi que el problema se detecta al principio."""
    problemas = []
    for tabla, llaves in LLAVES.items():
        obligatorias = _columnas_obligatorias(conexion, tabla)
        for columna, destino, _ in llaves:
            if columna not in obligatorias:
                continue
            donde = _huerfanas(tabla, columna, destino)
            cantidad = conexion.execute(sa.text(f"SELECT COUNT(*) FROM {tabla} WHERE {donde}")).scalar()
            if cantidad:
                ids = conexion.execute(sa.text(f"SELECT id FROM {tabla} WHERE {donde} ORDER BY id LIMIT 20")).scalars().all()
                problemas.append(f"{tabla}.{columna} -> {destino}: {cantidad} (ids {ids})")
    if problemas:
        raise RuntimeError(
            "Hay registros que apuntan a datos que no existen en columnas obligatorias. "
            "Corrigelos (o borralos) y vuelve a correr la migracion; no se cambio nada:\n  "
            + "\n  ".join(problemas)
        )


def _limpiar_referencias_opcionales(conexion):
    for tabla, llaves in LLAVES.items():
        obligatorias = _columnas_obligatorias(conexion, tabla)
        for columna, destino, _ in llaves:
            if columna in obligatorias:
                continue
            resultado = conexion.execute(sa.text(
                f"UPDATE {tabla} SET {columna} = NULL WHERE {_huerfanas(tabla, columna, destino)}"
            ))
            if resultado.rowcount:
                print(f"  {tabla}.{columna}: {resultado.rowcount} referencia(s) a {destino} inexistente(s) quedaron en NULL")


def _llenar_periodo_num(conexion):
    for tabla in TABLAS_CON_PERIODO:
        filas = conexion.execute(sa.text(f"SELECT id, periodo FROM {tabla} WHERE periodo IS NOT NULL AND periodo <> ''")).all()
        ilegibles = []
        for registro_id, periodo in filas:
            numero = _numero_periodo(periodo)
            if numero is None:
                ilegibles.append(registro_id)
                continue
            texto = f"{numero % 100:02d}-{numero // 100}"
            conexion.execute(sa.text(f"UPDATE {tabla} SET periodo_num = :n, periodo = :t WHERE id = :i"),
                             {"n": numero, "t": texto, "i": registro_id})
        if ilegibles:
            print(f"  {tabla}: {len(ilegibles)} periodo(s) ilegible(s) quedaron sin periodo_num (ids {ilegibles[:20]})")


def upgrade() -> None:
    conexion = op.get_bind()
    _verificar_referencias_obligatorias(conexion)

    # 1. Limpieza
    op.drop_index(op.f('ix_cambios_retiros_id'), table_name='cambios_retiros')
    op.drop_table('cambios_retiros')
    op.drop_index(op.f('ix_insumos_id'), table_name='insumos')
    op.drop_table('insumos')
    with op.batch_alter_table('servicios') as batch_op:
        for columna, _ in COLUMNAS_CORRECTIVO_SERVICIOS:
            batch_op.drop_column(columna)
    with op.batch_alter_table('tipos_insumo') as batch_op:
        batch_op.alter_column('precio', new_column_name='costo_unitario')

    # 2. Dinero: se redondea antes de cambiar el tipo, asi SQLite (que no
    # aplica la escala) y Postgres quedan con el mismo valor.
    for tabla, columnas in DINERO.items():
        for columna, decimales in columnas:
            op.execute(f"UPDATE {tabla} SET {columna} = ROUND(CAST({columna} AS NUMERIC), {decimales}) WHERE {columna} IS NOT NULL")
        with op.batch_alter_table(tabla) as batch_op:
            for columna, decimales in columnas:
                batch_op.alter_column(columna, existing_type=sa.Float(), type_=sa.Numeric(14, decimales),
                                      postgresql_using=f"ROUND({columna}::numeric, {decimales})")

    # 3. Periodo numerico
    for tabla in TABLAS_CON_PERIODO:
        with op.batch_alter_table(tabla) as batch_op:
            batch_op.add_column(sa.Column('periodo_num', sa.Integer(), nullable=True))
            batch_op.create_index(f'ix_{tabla}_periodo_num', ['periodo_num'], unique=False)
    _llenar_periodo_num(conexion)

    # 4. Llaves foraneas
    _limpiar_referencias_opcionales(conexion)
    for tabla, llaves in LLAVES.items():
        with op.batch_alter_table(tabla) as batch_op:
            for columna, destino, ondelete in llaves:
                batch_op.create_foreign_key(_nombre_llave(tabla, columna), destino, [columna], ['id'], ondelete=ondelete)


def downgrade() -> None:
    for tabla, llaves in reversed(list(LLAVES.items())):
        with op.batch_alter_table(tabla) as batch_op:
            for columna, _, _ in llaves:
                batch_op.drop_constraint(_nombre_llave(tabla, columna), type_='foreignkey')

    for tabla in TABLAS_CON_PERIODO:
        with op.batch_alter_table(tabla) as batch_op:
            batch_op.drop_index(f'ix_{tabla}_periodo_num')
            batch_op.drop_column('periodo_num')

    for tabla, columnas in DINERO.items():
        with op.batch_alter_table(tabla) as batch_op:
            for columna, decimales in columnas:
                batch_op.alter_column(columna, existing_type=sa.Numeric(14, decimales), type_=sa.Float())

    with op.batch_alter_table('tipos_insumo') as batch_op:
        batch_op.alter_column('costo_unitario', new_column_name='precio')
    with op.batch_alter_table('servicios') as batch_op:
        for columna, tipo in COLUMNAS_CORRECTIVO_SERVICIOS:
            batch_op.add_column(sa.Column(columna, tipo, nullable=True))

    op.create_table('insumos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tipo_insumo_id', sa.Integer(), nullable=True),
    sa.Column('color', sa.String(), nullable=True),
    sa.Column('estado', sa.String(), nullable=True),
    sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_insumos_id'), 'insumos', ['id'], unique=False)
    op.create_table('cambios_retiros',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('equipo_id', sa.Integer(), nullable=True),
    sa.Column('tipo_evento', sa.String(), nullable=True),
    sa.Column('equipo_reemplazo_id', sa.Integer(), nullable=True),
    sa.Column('cliente_id', sa.Integer(), nullable=True),
    sa.Column('contrato_id', sa.Integer(), nullable=True),
    sa.Column('contador_final', sa.Integer(), nullable=True),
    sa.Column('motivo', sa.String(), nullable=True),
    sa.Column('tecnico_responsable', sa.String(), nullable=True),
    sa.Column('persona_recibe', sa.String(), nullable=True),
    sa.Column('observaciones', sa.String(), nullable=True),
    sa.Column('fecha_evento', sa.DateTime(), nullable=True),
    sa.Column('fecha_creacion', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_cambios_retiros_id'), 'cambios_retiros', ['id'], unique=False)
