from Modulos.enums import EmpresaFacturadora, TipoMantenimiento
from sqlalchemy import Boolean, Column, Integer, String, Float, DateTime, Enum as SQLEnum
from datetime import datetime
from base_de_datos import Base, engine


class Contratos(Base):
    """Contrato comercial con un cliente (condiciones, valores base y paginas incluidas).
    Solo define columnas; acceso a datos en Persistencia/ContratosRepositorio.py."""

    __tablename__ = "contratos"

    id = Column(Integer, primary_key=True, index=True)
    numero_contrato = Column(String)
    cliente_id = Column(Integer)
    estado_contrato = Column(String)
    tipo_contrato = Column(String)
    forma_legalizacion = Column(String)
    poliza_contrato = Column(String, nullable=True)
    poliza_seriedad = Column(String, nullable=True)
    # Un solo id por equipo: no se pueden tener multiequipos en el contrato
    # todavia (pendiente: tabla intermediaria contrato_equipos).
    equipo_id = Column(Integer, nullable=True)
    mantenimiento = Column(SQLEnum(TipoMantenimiento), default=TipoMantenimiento.PREVENTIVO, nullable=False)
    fecha_inicio = Column(DateTime)
    fecha_fin = Column(DateTime, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    valor_mensual_base = Column(Float, default=0)
    paginas_bn_incluidas = Column(Integer, default=0)
    paginas_color_incluidas = Column(Integer, default=0)
    valor_pagina_adicional_bn = Column(Float, default=0)
    valor_pagina_adicional_color = Column(Float, default=0)
    escaneos_incluidos = Column(Integer, nullable=True, default=0)
    valor_escaneo_adicional = Column(Float, nullable=True, default=0)
    # IVA del contrato (seccion 6.3 y 24.6). incluye_iva=True significa que los
    # valores de arriba (mensualidad y tarifas) ya traen el IVA adentro.
    incluye_iva = Column(Boolean, default=False, nullable=False)
    porcentaje_iva = Column(Float, default=19, nullable=False)
    # Cargos fijos mensuales aparte de la mensualidad (seccion 6.3).
    otros_cargos_mensuales = Column(Float, default=0, nullable=False)
    # Empresa del grupo que factura y administra el contrato (seccion 24.1).
    # La facturacion automatica la usa si al generar no se elige otra.
    empresa_facturadora = Column(SQLEnum(EmpresaFacturadora), nullable=True)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)