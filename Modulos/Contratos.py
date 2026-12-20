from Modulos.enums import EmpresaFacturadora, TipoMantenimiento
from sqlalchemy import Boolean, Column, DateTime, Enum as SQLEnum, Float, ForeignKey, Integer, String
from datetime import datetime
from base_de_datos import Base, engine, Dinero, PrecioPorPagina


class Contratos(Base):
    """Contrato comercial con un cliente (condiciones, valores base y paginas incluidas).
    Solo define columnas; acceso a datos en Persistencia/ContratosRepositorio.py."""

    __tablename__ = "contratos"

    id = Column(Integer, primary_key=True, index=True)
    numero_contrato = Column(String)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    estado_contrato = Column(String)
    tipo_contrato = Column(String)
    forma_legalizacion = Column(String)
    poliza_contrato = Column(String, nullable=True)
    poliza_seriedad = Column(String, nullable=True)
    # Campo legado de antes de multiequipo (la fuente de verdad es
    # contrato_equipos). Sin llave foranea a proposito: equipos.contrato_id ya
    # apunta a contratos y las dos juntas formarian un ciclo.
    equipo_id = Column(Integer, nullable=True)
    mantenimiento = Column(SQLEnum(TipoMantenimiento), default=TipoMantenimiento.PREVENTIVO, nullable=False)
    fecha_inicio = Column(DateTime)
    fecha_fin = Column(DateTime, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    valor_mensual_base = Column(Dinero(), default=0)
    paginas_bn_incluidas = Column(Integer, default=0)
    paginas_color_incluidas = Column(Integer, default=0)
    valor_pagina_adicional_bn = Column(PrecioPorPagina(), default=0)
    valor_pagina_adicional_color = Column(PrecioPorPagina(), default=0)
    escaneos_incluidos = Column(Integer, nullable=True, default=0)
    valor_escaneo_adicional = Column(PrecioPorPagina(), nullable=True, default=0)
    # IVA del contrato (seccion 6.3 y 24.6). incluye_iva=True significa que los
    # valores de arriba (mensualidad y tarifas) ya traen el IVA adentro.
    incluye_iva = Column(Boolean, default=False, nullable=False)
    porcentaje_iva = Column(Float, default=19, nullable=False)
    # Cargos fijos mensuales aparte de la mensualidad (seccion 6.3).
    otros_cargos_mensuales = Column(Dinero(), default=0, nullable=False)
    # Empresa del grupo que factura y administra el contrato (seccion 24.1).
    # La facturacion automatica la usa si al generar no se elige otra.
    empresa_facturadora = Column(SQLEnum(EmpresaFacturadora), nullable=True)

    # --- Paso 14 (seccion 6 del documento). Todos opcionales: los contratos
    # que ya existen quedan con NULL. Textos con lista de opciones se guardan
    # como String (no Enum de la base) para no exigir ALTER TYPE en Postgres.
    # 6.1 Informacion general
    sede_id = Column(Integer, ForeignKey("sedes.id"), nullable=True)
    ejecutivo_comercial = Column(String, nullable=True)
    responsable_operativo = Column(String, nullable=True)
    duracion_meses = Column(Integer, nullable=True)  # se calcula de las fechas si no se digita
    numero_orden_compra = Column(String, nullable=True)
    fecha_aprobacion = Column(DateTime, nullable=True)
    fecha_instalacion = Column(DateTime, nullable=True)
    fecha_proxima_renovacion = Column(DateTime, nullable=True)
    observaciones_contractuales = Column(String, nullable=True)
    # 6.3 Condiciones economicas
    descuento_mensual = Column(Dinero(), nullable=True)  # en pesos, se resta del subtotal al facturar
    forma_pago = Column(String, nullable=True)
    dia_corte = Column(Integer, nullable=True)
    dia_facturacion = Column(Integer, nullable=True)
    dia_maximo_pago = Column(Integer, nullable=True)  # da la fecha de vencimiento de la factura
    retenciones_aplicables = Column(String, nullable=True)
    observaciones_economicas = Column(String, nullable=True)
    # 6.4 Condiciones de servicio
    tiempo_respuesta_horas = Column(Integer, nullable=True)
    tiempo_solucion_horas = Column(Integer, nullable=True)
    horario_atencion = Column(String, nullable=True)
    preventivo_incluido = Column(Boolean, nullable=True)
    frecuencia_preventivo = Column(String, nullable=True)
    correctivo_incluido = Column(Boolean, nullable=True)
    repuestos_incluidos = Column(Boolean, nullable=True)
    toner_incluido = Column(Boolean, nullable=True)
    toner_respaldo_en_sitio = Column(Boolean, nullable=True)
    equipo_respaldo_incluido = Column(Boolean, nullable=True)
    condiciones_equipo_respaldo = Column(String, nullable=True)
    servicios_excluidos = Column(String, nullable=True)
    condiciones_electricas = Column(String, nullable=True)
    penalidades = Column(String, nullable=True)
    observaciones_servicio = Column(String, nullable=True)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)