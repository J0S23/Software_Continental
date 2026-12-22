from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from datetime import datetime
from base_de_datos import Base, engine, Dinero
from Modulos.periodo import sincronizar_periodo_num


class Rentabilidad(Base):
    """Resultado de rentabilidad por contrato/cliente y periodo (ingresos vs.
    costos). Calculado por Servicio/RentabilidadAutomatica.py. Solo define
    columnas; acceso a datos en Persistencia/RentabilidadRepositorio.py."""

    __tablename__ = "rentabilidad"

    id = Column(Integer, primary_key=True, index=True)
    periodo = Column(String)
    # AAAAMM, lo llena Modulos/periodo.py al asignar periodo (paso 23).
    periodo_num = Column(Integer, nullable=True, index=True)
    contrato_id = Column(Integer, ForeignKey("contratos.id"), nullable=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    ingresos = Column(Dinero(), default=0)
    costos = Column(Dinero(), default=0)
    ganancia = Column(Dinero(), default=0)
    porcentaje_rentabilidad = Column(Float, default=0)
    # Paso 10: detalle que pide la seccion 15 del documento.
    paginas_producidas = Column(Integer, nullable=True)  # B/N + color del periodo (None = sin lectura)
    ingreso_por_pagina = Column(Float, nullable=True)
    costo_por_pagina = Column(Float, nullable=True)
    clasificacion = Column(String, nullable=True)  # alta / media / baja / perdida / sin_datos
    # Seccion 15.3: en_observacion / para_renegociar / para_finalizar (None = ninguna).
    accion_sugerida = Column(String, nullable=True)
    desglose_costos = Column(Text, nullable=True)  # JSON {tipo_costo: valor}
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @staticmethod
    def crear_tabla():
        Base.metadata.create_all(bind=engine)


sincronizar_periodo_num(Rentabilidad)
