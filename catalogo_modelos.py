# Catalogo central: describe, por cada "tipo" de dato (clientes, equipos,
# contratos, etc.), que repositorio lo maneja y que campos acepta el frontend
# generico. routers/datos.py y servicios_datos.py usan esta configuracion para
# exponer un CRUD generico (GET/POST/PUT/DELETE /api/{tipo}) sin necesitar un
# router dedicado por entidad.
from fastapi import HTTPException

from Persistencia.ClientesRepositorio import ClientesRepositorio
from Persistencia.CarteraRepositorio import CarteraRepositorio
from Persistencia.PagosRepositorio import PagosRepositorio
from Persistencia.CompromisosPagoRepositorio import CompromisosPagoRepositorio
from Persistencia.ContratosRepositorio import ContratosRepositorio
from Persistencia.ContratoEquipoRepositorio import ContratoEquipoRepositorio
from Persistencia.CambiosRetiroRepositorio import CambiosRetiroRepositorio
from Persistencia.ActasRepositorio import ActasRepositorio
from Persistencia.CostosRepositorio import CostosRepositorio
from Persistencia.CostosEstandarRepositorio import CLAVES_COSTO_ESTANDAR, CostosEstandarRepositorio
from Persistencia.EquiposRespaldoRepositorio import EquiposRespaldoRepositorio
from Persistencia.LecturasRepositorio import LecturasRepositorio
from Persistencia.EntregasTonerRepositorio import EntregasTonerRepositorio
from Persistencia.MantenimientosPreventivosRepositorio import MantenimientosPreventivosRepositorio
from Persistencia.RentabilidadRepositorio import RentabilidadRepositorio
from Persistencia.SedesRepositorio import SedesRepositorio
from Modulos.enums import (
    EstadoCliente,
    TipoCliente,
    TipoCosto,
    EstadoFactura,
    EmpresaFacturadora,
    RolUsuario,
)
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.FacturacionRepositorio import FacturacionRepositorio
from Persistencia.InsumosRepositorio import InsumosRepositorio
from Persistencia.TiposInsumoRepositorio import TiposInsumoRepositorio
from Persistencia.RepuestosRepositorio import RepuestosRepositorio
from Persistencia.ServicioRepositorio import ServicioRepositorio
from Persistencia.CorrectivosRepositorio import CorrectivosRepositorio
from Persistencia.UsuariosRepositorio import UsuariosRepositorio
from Persistencia.ContactosClienteRepositorio import ContactosClienteRepositorio
from Modulos.ContactosCliente import TIPOS_CONTACTO
from Servicio.reglas_contratos import (
    ESTADOS_CONTRATO,
    TIPOS_CONTRATO,
    FORMAS_LEGALIZACION,
    FRECUENCIAS_PREVENTIVO,
    FORMAS_PAGO,
)
from Servicio.reglas_equipos import (
    TIPOS_EQUIPO,
    TECNOLOGIAS,
    COLOR,
    FUNCIONES,
    ESTADOS_EQUIPO,
    ESTADOS_TECNICOS,
    RECOMENDACIONES,
)
from Servicio.reglas_actas import (
    ESTADOS_FISICOS as ESTADOS_FISICOS_ACTA,
    RECOMENDACIONES as RECOMENDACIONES_ACTA,
    TIPOS_ACTA,
)
from Servicio.reglas_correctivos import (
    ESTADOS_CASO,
    ESTADOS_FINALES_EQUIPO,
    MEDIOS_SOLICITUD,
    PRIORIDADES as PRIORIDADES_CORRECTIVO,
    TIPOS_DESPLAZAMIENTO,
)
from Servicio.reglas_consumibles import (
    COLORES_CONSUMIBLE,
    ESTADOS_CONSUMIBLE,
    MOTIVOS_ENTREGA,
    TIPOS_CONSUMIBLE,
)
from Servicio.reglas_lecturas import (
    ESTADOS_MANUALES as ESTADOS_LECTURA_MANUALES,
    MEDIOS_LECTURA,
)

# Opciones de la seccion 3.3. Se guardan como texto (no Enum de la base): los
# clientes viejos pueden tener otro texto y no se rompen.
CONDICIONES_PAGO = ["Contado", "Credito 15 dias", "Credito 30 dias", "Credito 45 dias", "Otra"]
ESTADOS_CARTERA_CLIENTE = ["Al dia", "Vencido", "Suspendido", "En acuerdo de pago"]


def campo(nombre, etiqueta, tipo="text", opciones=None, requerido=True, solo_lectura=False):
    # Describe un campo de formulario: lo usa tanto el frontend (para renderizar
    # el input) como servicios_datos.normalizar_payload (para validar/convertir).
    # solo_lectura (paso 20): se muestra en la tabla y en la exportacion pero no
    # sale en el formulario ni en la importacion; lo calcula el sistema.
    configuracion = {
        "nombre": nombre,
        "etiqueta": etiqueta,
        "label": etiqueta,
        "tipo": tipo,
        "requerido": False if solo_lectura else requerido,
    }
    if solo_lectura:
        configuracion["solo_lectura"] = True

    if opciones:
        configuracion["opciones"] = opciones

    return configuracion


def opciones_enum(tipo_enum):
    # Lista de valores validos (strings) para un campo tipo "select" respaldado por un Enum.
    return [item.value for item in tipo_enum]


CATALOGO_DATOS = {
    "clientes": {
        "etiqueta": "Clientes",
        "modelo": ClientesRepositorio,
        "campos": [
            # Seccion 3.1: informacion basica.
            campo("cliente_id", "Codigo interno"),
            campo("nombre", "Razon social"),
            campo("nombre_comercial", "Nombre comercial", requerido=False),
            campo("tipo_cliente", "Tipo de cliente", "select", opciones_enum(TipoCliente)),
            campo("nit", "NIT o identificacion", requerido=False),
            campo("digito_verificacion", "Digito de verificacion", requerido=False),
            campo("regimen_tributario", "Regimen tributario", requerido=False),
            campo("sector_economico", "Sector economico", requerido=False),
            campo("actividad_principal", "Actividad principal", requerido=False),
            campo("ciudad", "Ciudad", requerido=False),
            campo("departamento", "Departamento", requerido=False),
            campo("direccion_principal", "Direccion principal", requerido=False),
            campo("telefono", "Telefono fijo", requerido=False),
            campo("celular", "Celular", requerido=False),
            campo("correo", "Correo principal", requerido=False),
            campo("pagina_web", "Pagina web", requerido=False),
            campo("estado_cliente", "Estado", "select", opciones_enum(EstadoCliente)),
            campo("multiempresa", "Empresa que factura", "select",
                  opciones_enum(EmpresaFacturadora), requerido=False),
            campo("vendedor_comercial", "Vendedor comercial", requerido=False),
            # Seccion 3.3: informacion financiera (lo calculado -- saldo, facturas
            # vencidas, dias promedio de pago, historial -- sale de
            # /api/cartera-calculada/clientes/{id}, no se digita).
            campo("condicion_pago", "Condicion de pago", "select", CONDICIONES_PAGO),
            campo("cupo_credito", "Cupo de credito aprobado", "number", requerido=False),
            campo("estado_cartera_cliente", "Estado de cartera", "select", ESTADOS_CARTERA_CLIENTE),
            campo("responsable_cartera", "Responsable de cartera", requerido=False),
            campo("observaciones_financieras", "Observaciones financieras", requerido=False),
            campo("notas_internas", "Notas internas", requerido=False),
        ],
        "enumeraciones": {
            "tipo_cliente": TipoCliente,
            "estado_cliente": EstadoCliente,
            "multiempresa": EmpresaFacturadora,
        },
    },
    "contactos_cliente": {
        "etiqueta": "Contactos de cliente",
        "modelo": ContactosClienteRepositorio,
        "campos": [
            campo("cliente_id", "Cliente", "number"),
            campo("nombre", "Nombre del contacto"),
            campo("cargo", "Cargo", requerido=False),
            campo("area", "Area", requerido=False),
            campo("telefono", "Telefono", requerido=False),
            campo("celular", "Celular", requerido=False),
            campo("correo", "Correo", requerido=False),
            campo("tipo_contacto", "Tipo de contacto", "select", TIPOS_CONTACTO, requerido=False),
            campo("contacto_principal", "Contacto principal", "boolean", ["Si", "No"], requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "sedes": {
        "etiqueta": "Sedes",
        "modelo": SedesRepositorio,
        "campos": [
            campo("cliente_id", "Cliente", "number"),
            campo("codigo_sede", "Codigo de sede", requerido=False),
            campo("nombre_sede", "Nombre de la sede"),
            campo("ciudad", "Ciudad", requerido=False),
            campo("departamento", "Departamento", requerido=False),
            campo("direccion", "Direccion", requerido=False),
            campo("piso_oficina_area", "Piso, oficina o area", requerido=False),
            campo("persona_responsable", "Persona responsable en sitio", requerido=False),
            campo("telefono_contacto", "Telefono de contacto", requerido=False),
            campo("correo_contacto", "Correo de contacto", requerido=False),
            campo("horario_atencion", "Horario de atencion", requerido=False),
            campo("condiciones_ingreso", "Condiciones especiales de ingreso", requerido=False),
            campo("observaciones_acceso", "Observaciones de acceso", requerido=False),
            campo("estado_sede", "Estado de la sede", "select",
                  ["activa", "inactiva", "cerrada"], requerido=False),
        ],
    },
    "equipos": {
        "etiqueta": "Equipos",
        "modelo": EquiposRepositorio,
        "campos": [
            # Seccion 5.1: informacion general.
            campo("codigo_interno", "Codigo interno", requerido=False),
            campo("tipo_equipo", "Tipo de equipo", "select", TIPOS_EQUIPO),
            campo("marca", "Marca", requerido=False),
            campo("modelo", "Modelo", requerido=False),
            campo("numero_serie", "Numero de serie"),
            campo("tecnologia", "Tecnologia", "select", TECNOLOGIAS),
            campo("color", "Color", "select", COLOR),
            campo("funciones", "Funciones (separadas por coma: " + ", ".join(FUNCIONES) + ")", requerido=False),
            campo("velocidad_ppm", "Velocidad aproximada (paginas por minuto)", "number", requerido=False),
            campo("tamano_papel", "Tamano de papel soportado", requerido=False),
            campo("capacidad_mensual", "Capacidad recomendada mensual (paginas)", "number", requerido=False),
            campo("anio_fabricacion", "Ano de fabricacion", "number", requerido=False),
            campo("fecha_ingreso", "Fecha de compra o ingreso al inventario", "date", requerido=False),
            campo("proveedor", "Proveedor", requerido=False),
            campo("valor_adquisicion", "Valor de adquisicion", "number", requerido=False),
            campo("valor_estimado_actual", "Valor estimado actual", "number", requerido=False),
            campo("vida_util_meses", "Vida util estimada (meses)", "number", requerido=False),
            campo("estado_equipo", "Estado del equipo", "select", ESTADOS_EQUIPO),
            campo("ubicacion_actual", "Ubicacion actual", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
            # Seccion 5.2: informacion tecnica (contador actual, ultima lectura,
            # mantenimientos y fallas se calculan: ver /api/equipos-detalle/{id}).
            campo("estado_tecnico", "Estado tecnico", "select", ESTADOS_TECNICOS),
            campo("recomendacion_tecnica", "Recomendacion tecnica", "select", RECOMENDACIONES, requerido=False),
            campo("toner", "Toner o consumible compatible", requerido=False),
            campo("unidad_imagen", "Unidad de imagen compatible", requerido=False),
            campo("rend_orig", "Rendimiento original", "number", requerido=False),
            campo("rend_gen", "Rendimiento generico", "number", requerido=False),
            campo("contador_inicial_bn", "Contador inicial B/N", "number", requerido=False),
            campo("contador_inicial_color", "Contador inicial color", "number", requerido=False),
            campo("contador_inicial_escaner", "Contador inicial escaner (si aplica)", "number", requerido=False),
            campo("observaciones_tecnicas", "Observaciones tecnicas", requerido=False),
            campo("cliente_id", "Cliente actual", "number", requerido=False),
            campo("contrato_id", "Contrato actual", "number", requerido=False),
        ],
    },
    "insumos": {
        # Paso 20: sale del menu y de la importacion; el stock vive en el
        # catalogo de consumibles (tipos_insumo.stock_disponible). Se borra en el paso 23.
        "etiqueta": "Insumos",
        "modelo": InsumosRepositorio,
        "campos": [
            campo("tipo_insumo_id", "Tipo de insumo", "number"),
            campo("color", "Color", requerido=False),
            campo("estado", "Estado", requerido=False),
        ],
    },
    "tipos_insumo": {
        # Catalogo de consumibles (seccion 12.1, paso 20). Las entregas de toner
        # descuentan stock_disponible; el estado pasa solo a agotado/activo.
        "etiqueta": "Consumibles",
        "modelo": TiposInsumoRepositorio,
        "campos": [
            campo("codigo", "Codigo del consumible", requerido=False),
            campo("nombre", "Nombre o descripcion"),
            campo("referencia", "Referencia"),
            campo("marca", "Marca", requerido=False),
            campo("modelos_compatibles", "Compatible con modelos (separados por coma; vacio = cualquiera)", requerido=False),
            campo("tipo_consumible", "Tipo", "select", TIPOS_CONSUMIBLE),
            campo("color", "Color", "select", COLORES_CONSUMIBLE, requerido=False),
            campo("precio", "Costo unitario", "number"),
            campo("stock_disponible", "Stock disponible", "number", requerido=False),
            campo("stock_minimo", "Stock minimo", "number", requerido=False),
            campo("proveedor", "Proveedor", requerido=False),
            campo("estado", "Estado (vacio = segun stock)", "select", ESTADOS_CONSUMIBLE, requerido=False),
        ],
    },
    "costos_estandar": {
        # Seccion 11.3 (paso 20): valores que se usan cuando un costo no se digita.
        "etiqueta": "Costos estandar",
        "modelo": CostosEstandarRepositorio,
        "campos": [
            campo("clave", "Costo estandar", "select", list(CLAVES_COSTO_ESTANDAR)),
            campo("valor", "Valor", "number"),
            campo("descripcion", "Descripcion", solo_lectura=True),
            campo("unidad", "Unidad", solo_lectura=True),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "contratos": {
        "etiqueta": "Contratos",
        "modelo": ContratosRepositorio,
        "campos": [
            # Seccion 6.1: informacion general.
            campo("numero_contrato", "Numero de contrato"),
            campo("cliente_id", "Cliente", "number"),
            campo("sede_id", "Sede principal (id)", "number", requerido=False),
            campo("estado_contrato", "Estado del contrato", "select", ESTADOS_CONTRATO),
            campo("tipo_contrato", "Tipo de contrato", "select", TIPOS_CONTRATO),
            campo("forma_legalizacion", "Forma de legalizacion", "select", FORMAS_LEGALIZACION),
            campo("numero_orden_compra", "Numero de orden de compra", requerido=False),
            campo("ejecutivo_comercial", "Ejecutivo comercial", requerido=False),
            campo("responsable_operativo", "Responsable operativo", requerido=False),
            campo("poliza_contrato", "Póliza de contrato", requerido=False),
            campo("poliza_seriedad", "Póliza de seriedad", requerido=False),
            # Legado: contratos nuevos deberian usar el tipo "contrato_equipos" para asociar uno o varios equipos en vez de este campo unico.
            campo("equipo_id", "Equipo (legado, usar 'Equipos por Contrato')", "number", requerido=False),
            campo("fecha_aprobacion", "Fecha de aprobacion", "date", requerido=False),
            campo("fecha_inicio", "Fecha de inicio", "date"),
            campo("fecha_instalacion", "Fecha de instalacion", "date", requerido=False),
            campo("fecha_fin", "Fecha de fin", "date", requerido=False),
            campo("duracion_meses", "Duracion en meses (vacio = se calcula de las fechas)", "number", requerido=False),
            campo("fecha_proxima_renovacion", "Fecha de proxima renovacion", "date", requerido=False),
            campo("observaciones_contractuales", "Observaciones contractuales", requerido=False),
            # Seccion 6.3: condiciones economicas (moneda siempre COP).
            campo("valor_mensual_base", "Valor mensual base", "number"),
            campo("paginas_bn_incluidas", "Paginas B/N incluidas", "number"),
            campo("paginas_color_incluidas", "Paginas color incluidas", "number"),
            campo("valor_pagina_adicional_bn", "Valor pagina adicional B/N", "number"),
            campo("valor_pagina_adicional_color", "Valor pagina adicional color", "number"),
            campo("escaneos_incluidos", "Escaneos incluidos", "number", requerido=False),
            campo("valor_escaneo_adicional", "Valor escaneo adicional", "number", requerido=False),
            campo("otros_cargos_mensuales", "Otros cargos mensuales", "number", requerido=False),
            campo("incluye_iva", "Los valores ya incluyen IVA", "boolean", ["Si", "No"], requerido=False),
            campo("porcentaje_iva", "Porcentaje de IVA (19 por defecto, 0 si es exento)", "number", requerido=False),
            campo("empresa_facturadora", "Empresa que factura", "select", opciones_enum(EmpresaFacturadora), requerido=False),
            campo("descuento_mensual", "Descuento mensual (en pesos)", "number", requerido=False),
            campo("forma_pago", "Forma de pago", "select", FORMAS_PAGO, requerido=False),
            campo("dia_corte", "Dia de corte (1-31)", "number", requerido=False),
            campo("dia_facturacion", "Dia de facturacion (1-31)", "number", requerido=False),
            campo("dia_maximo_pago", "Dia maximo de pago (1-31)", "number", requerido=False),
            campo("retenciones_aplicables", "Retenciones aplicables", requerido=False),
            campo("observaciones_economicas", "Observaciones economicas", requerido=False),
            # Seccion 6.4: condiciones de servicio.
            campo("tiempo_respuesta_horas", "Tiempo de respuesta comprometido (horas)", "number", requerido=False),
            campo("tiempo_solucion_horas", "Tiempo de solucion comprometido (horas)", "number", requerido=False),
            campo("horario_atencion", "Horario de atencion", requerido=False),
            campo("preventivo_incluido", "Mantenimiento preventivo incluido", "boolean", ["Si", "No"], requerido=False),
            campo("frecuencia_preventivo", "Frecuencia del preventivo", "select", FRECUENCIAS_PREVENTIVO, requerido=False),
            campo("correctivo_incluido", "Mantenimiento correctivo incluido", "boolean", ["Si", "No"], requerido=False),
            campo("repuestos_incluidos", "Repuestos incluidos", "boolean", ["Si", "No"], requerido=False),
            campo("toner_incluido", "Toner incluido", "boolean", ["Si", "No"], requerido=False),
            campo("toner_respaldo_en_sitio", "Toner de respaldo en sitio", "boolean", ["Si", "No"], requerido=False),
            campo("equipo_respaldo_incluido", "Equipo de respaldo incluido", "boolean", ["Si", "No"], requerido=False),
            campo("condiciones_equipo_respaldo", "Condiciones del equipo de respaldo", requerido=False),
            campo("servicios_excluidos", "Servicios excluidos", requerido=False),
            campo("condiciones_electricas", "Condiciones electricas requeridas", requerido=False),
            campo("penalidades", "Penalidades", requerido=False),
            campo("observaciones_servicio", "Observaciones de servicio", requerido=False),
            # "mantenimiento" no se expone: siempre queda Preventivo por defecto (se fija una sola vez).
        ],
        "enumeraciones": {
            "empresa_facturadora": EmpresaFacturadora,
        },
    },
    "contrato_equipos": {
        "etiqueta": "Equipos por Contrato",
        "modelo": ContratoEquipoRepositorio,
        "campos": [
            campo("contrato_id", "Contrato", "number"),
            campo("equipo_id", "Equipo", "number"),
            campo("sede", "Sede", requerido=False),
            campo("area_uso", "Area de uso", requerido=False),
            campo("fecha_instalacion", "Fecha de instalacion (vacio = hoy)", "date", requerido=False),
            campo("contador_inicial_bn", "Contador inicial B/N", "number", requerido=False),
            campo("contador_inicial_color", "Contador inicial color", "number", requerido=False),
            campo("contador_inicial_escaner", "Contador inicial escaner (si aplica)", "number", requerido=False),
            campo("usuario_responsable", "Usuario responsable", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
            # "estado_actual" no se expone: crear aqui siempre deja la asignacion en "activo". Para retirar un equipo del contrato
            # (conservando historial), usa ContratoEquipoRepositorio.retirar(), no el PUT generico.
        ],
    },
    "repuestos": {
        "etiqueta": "Repuestos",
        "modelo": RepuestosRepositorio,
        "campos": [
            campo("nombre", "Nombre"),
            campo("precio", "Precio", "number"),
        ],
    },
    "servicios": {
        "etiqueta": "Servicios",
        "modelo": ServicioRepositorio,
        "campos": [
            campo("cliente_id", "Cliente", "number"),
            campo("equipo_id", "Equipo", "number", requerido=False),
            campo("nombre_servicio", "Nombre del servicio"),
            campo("descripcion", "Descripcion", requerido=False),
            campo("precio", "Precio", "number"),
            campo("descripcion_mantenimiento", "Descripcion del mantenimiento", requerido=False),
            campo("repuestos_incluidos", "Repuestos incluidos", requerido=False),
            campo("toner_incluido", "Toner incluido", requerido=False),
            campo("toner_respaldo_sitio", "Toner respaldo sitio", requerido=False),
            campo("equipo_respaldo_incluido", "Equipo respaldo incluido", requerido=False),
            campo("estado", "Estado", requerido=False),
            # Los correctivos (seccion 13.2) tienen su propio tipo, "correctivos" (paso 18).
        ],
    },
    "correctivos": {
        "etiqueta": "Correctivos",
        "modelo": CorrectivosRepositorio,
        "campos": [
            # Seccion 13.2. Serial, tiempos de respuesta/solucion y cumplimiento se
            # calculan (ver Servicio/tiempos_servicio.py). Si no se digita cliente
            # o contrato, se toman del equipo.
            campo("equipo_id", "Equipo", "number"),
            campo("cliente_id", "Cliente (vacio = el del equipo)", "number", requerido=False),
            campo("contrato_id", "Contrato (vacio = el del equipo)", "number", requerido=False),
            campo("fecha_solicitud", "Fecha y hora de solicitud", "datetime"),
            campo("medio_solicitud", "Medio de solicitud", "select", MEDIOS_SOLICITUD, requerido=False),
            campo("falla_reportada", "Falla reportada"),
            campo("prioridad", "Prioridad", "select", PRIORIDADES_CORRECTIVO),
            campo("tecnico_asignado", "Tecnico asignado", requerido=False),
            campo("fecha_atencion", "Fecha y hora de atencion", "datetime", requerido=False),
            campo("fecha_solucion", "Fecha y hora de solucion", "datetime", requerido=False),
            campo("diagnostico", "Diagnostico", requerido=False),
            campo("actividad_realizada", "Actividad realizada", requerido=False),
            campo("repuestos_utilizados", "Repuestos utilizados", requerido=False),
            campo("costo_repuestos", "Costo de repuestos", "number", requerido=False),
            campo("costo_mano_obra", "Costo de mano de obra (vacio = visita tecnica estandar)", "number", requerido=False),
            campo("tipo_desplazamiento", "Tipo de desplazamiento", "select", TIPOS_DESPLAZAMIENTO, requerido=False),
            campo("costo_desplazamiento", "Costo de desplazamiento (vacio = estandar segun tipo)", "number", requerido=False),
            campo("requiere_respaldo", "Requiere equipo de respaldo", "boolean", ["Si", "No"], requerido=False),
            campo("estado_final_equipo", "Estado final del equipo", "select", ESTADOS_FINALES_EQUIPO, requerido=False),
            campo("estado_caso", "Estado del caso (vacio = abierto)", "select", ESTADOS_CASO, requerido=False),
            campo("firma_cliente", "Firma del cliente (nombre de quien firma)", requerido=False),
            campo("evidencia", "Evidencia (enlace o descripcion; fotos en Adjuntos)", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "mantenimientos_preventivos": {
        "etiqueta": "Mantenimientos Preventivos",
        "modelo": MantenimientosPreventivosRepositorio,
        "campos": [
            campo("equipo_id", "Equipo", "number"),
            campo("cliente_id", "Cliente", "number", requerido=False),
            campo("contrato_id", "Contrato", "number", requerido=False),
            campo("periodo", "Periodo (MM-YYYY)", requerido=False),
            campo("fecha_programada", "Fecha programada", "date"),
            campo("fecha_realizada", "Fecha realizada", "date", requerido=False),
            campo("tecnico_asignado", "Tecnico asignado", requerido=False),
            campo("actividades_realizadas", "Actividades realizadas", requerido=False),
            campo("repuestos_utilizados", "Repuestos utilizados", requerido=False),
            campo("contador_bn", "Contador B/N", "number", requerido=False),
            campo("contador_color", "Contador color", "number", requerido=False),
            campo("frecuencia_preventivo", "Frecuencia de preventivo", requerido=False),
            campo("estado", "Estado", "select",
                  ["programado", "realizado", "pendiente", "reprogramado", "cancelado"], requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "costos": {
        "etiqueta": "Costos",
        "modelo": CostosRepositorio,
        "campos": [
            campo("fecha_costo", "Fecha del costo", "date"),
            campo("periodo", "Periodo"),
            campo("cliente_id", "Cliente", "number"),
            campo("contrato_id", "Contrato", "number"),
            campo("equipo_id", "Equipo", "number"),
            campo("tipo_costo", "Tipo de costo", "select", opciones_enum(TipoCosto)),
            campo("repuesto_id", "Repuesto", "number", requerido=False),
            campo("descripcion", "Descripcion"),
            campo("cantidad", "Cantidad", "number"),
            campo("valor_unitario", "Valor unitario", "number"),
            campo("valor_total", "Valor total", "number", requerido=False),
            campo("responsable", "Responsable"),
            campo("soporte", "Soporte o documento asociado", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
            # Paso 20: los costos de entregas, correctivos y respaldos se generan solos.
            campo("generado_desde", "Generado desde", solo_lectura=True),
        ],
        "enumeraciones": {
            "tipo_costo": TipoCosto,
        },
    },
    "cartera": {
        "etiqueta": "Cartera",
        "modelo": CarteraRepositorio,
        "campos": [
            campo("cliente_id", "Cliente", "number"),
            campo("monto", "Saldo pendiente", "number"),
            campo(
                "estado",
                "Estado de cartera",
                "select",
                [
                    "al dia",
                    "vencida 1-30 dias",
                    "vencida 31-60 dias",
                    "vencida 61-90 dias",
                    "mayor a 90 dias",
                    "acuerdo de pago",
                    "cobro juridico",
                    "pagada",
                ],
            ),
        ],
    },
    "pagos": {
        "etiqueta": "Pagos",
        "modelo": PagosRepositorio,
        "campos": [
            # Cliente y contrato se toman solos de la factura (ver PagosRepositorio).
            campo("factura_id", "Factura (id)", "number"),
            campo("fecha_pago", "Fecha de pago", "date"),
            campo("valor", "Valor pagado", "number"),
            campo(
                "medio_pago",
                "Medio de pago",
                "select",
                ["transferencia", "consignacion", "cheque", "efectivo", "tarjeta", "otro"],
                requerido=False,
            ),
            campo("referencia", "Referencia o comprobante", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "compromisos_pago": {
        "etiqueta": "Compromisos de pago",
        "modelo": CompromisosPagoRepositorio,
        "campos": [
            # Con factura, el cliente se toma de la factura; sin factura, el
            # compromiso es sobre el saldo general del cliente.
            campo("cliente_id", "Cliente", "number", requerido=False),
            campo("factura_id", "Factura (id, opcional)", "number", requerido=False),
            campo("valor_comprometido", "Valor comprometido", "number"),
            campo("fecha_acuerdo", "Fecha del acuerdo", "date", requerido=False),
            campo("fecha_compromiso", "Fecha limite de pago", "date"),
            campo("responsable_seguimiento", "Responsable de seguimiento", requerido=False),
            # Cumplido/incumplido se calcula con los pagos; solo la cancelacion es manual.
            campo("cancelado", "Compromiso cancelado", "boolean", ["Si", "No"], requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "entregas_toner": {
        "etiqueta": "Entregas de Toner",
        "modelo": EntregasTonerRepositorio,
        "campos": [
            campo("fecha_entrega", "Fecha de entrega", "date", requerido=False),
            campo("periodo", "Periodo (MM-YYYY)", requerido=False),
            campo("cliente_id", "Cliente (vacio = el del equipo)", "number", requerido=False),
            campo("contrato_id", "Contrato (vacio = el del equipo)", "number", requerido=False),
            campo("equipo_id", "Equipo", "number"),
            campo("tipo_insumo_id", "Consumible entregado (id del catalogo)", "number"),
            campo("serial", "Serial", solo_lectura=True),
            campo("referencia", "Referencia", solo_lectura=True),
            campo("cantidad", "Cantidad", "number"),
            campo("costo_unitario", "Costo unitario (vacio = el del catalogo)", "number", requerido=False),
            campo("costo_total", "Costo total (vacio = cantidad x unitario)", "number", requerido=False),
            campo("persona_entrega", "Persona que entrega"),
            campo("persona_recibe", "Persona que recibe", requerido=False),
            campo("motivo", "Motivo de entrega", "select", MOTIVOS_ENTREGA, requerido=False),
            campo("contador_bn", "Contador B/N al momento", "number", requerido=False),
            campo("contador_color", "Contador color al momento", "number", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
            campo("evidencia_recibido", "Evidencia (ruta/URL)", requerido=False),
            campo("fecha_entrega_anterior", "Ultima entrega anterior", "date", solo_lectura=True),
        ],
    },
    "facturacion": {
        "etiqueta": "Facturacion",
        "modelo": FacturacionRepositorio,
        "campos": [
            campo("periodo", "Periodo"),
            campo("cliente_id", "Cliente", "number"),
            campo("contrato_id", "Contrato", "number"),
            campo("empresa_factura", "Empresa facturadora", "select", opciones_enum(EmpresaFacturadora)),
            campo("numero_factura", "Numero de factura"),
            campo("fecha_factura", "Fecha de factura", "date"),
            campo("fecha_vencimiento", "Fecha de vencimiento", "date", requerido=False),
            campo("valor_mensual_base", "Valor mensual base", "number"),
            campo("valor_adicionales_bn", "Adicionales blanco y negro", "number", requerido=False),
            campo("valor_adicionales_color", "Adicionales color", "number", requerido=False),
            campo("valor_adicionales_escaneo", "Adicionales escaneo", "number", requerido=False),
            campo("otros_cargos", "Otros cargos", "number", requerido=False),
            campo("subtotal", "Subtotal", "number", requerido=False),
            campo("incluye_iva", "Los valores ya incluyen IVA", "boolean", ["Si", "No"], requerido=False),
            campo("porcentaje_iva", "Porcentaje de IVA", "number", requerido=False),
            campo("valor_iva", "Valor IVA", "number", requerido=False),
            campo("impuesto_municipal", "Impuesto municipal", "number", requerido=False),
            campo("impuesto_departamental", "Impuesto departamental", "number", requerido=False),
            campo("impuesto_pro_deporte", "Impuesto pro deporte", "number", requerido=False),
            campo("retenciones", "Retenciones", "number", requerido=False),
            campo("total_facturado", "Total facturado", "number", requerido=False),
            campo("estado_factura", "Estado de la factura", "select", opciones_enum(EstadoFactura)),
            campo("fecha_envio", "Fecha de envio al cliente", "date", requerido=False),
            campo("medio_envio", "Medio de envio", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
        "enumeraciones": {
            "empresa_factura": EmpresaFacturadora,
            "estado_factura": EstadoFactura,
        },
    },
    "actas": {
        "etiqueta": "Actas de instalacion, cambio y retiro",
        "modelo": ActasRepositorio,
        "campos": [
            # Seccion 7. Al guardar, el acta hace el movimiento: asigna o retira el
            # equipo del contrato y, en cambio/retiro, registra la lectura final.
            campo("tipo_acta", "Tipo de acta", "select", TIPOS_ACTA),
            campo("numero_acta", "Numero de acta (vacio = consecutivo automatico)", requerido=False),
            campo("fecha_acta", "Fecha y hora", "datetime"),
            campo("equipo_id", "Equipo (instalado, o el que se retira)", "number"),
            campo("contrato_id", "Contrato (obligatorio en instalacion)", "number", requerido=False),
            campo("cliente_id", "Cliente (vacio = el del contrato)", "number", requerido=False),
            campo("equipo_nuevo_id", "Equipo que se instala (solo cambio)", "number", requerido=False),
            campo("sede", "Sede", requerido=False),
            campo("direccion", "Direccion", requerido=False),
            campo("tecnico_responsable", "Tecnico responsable"),
            campo("persona_cliente", "Persona que recibe (o entrega, en retiro)", requerido=False),
            campo("cargo_persona_cliente", "Cargo de quien recibe", requerido=False),
            campo("contador_bn", "Contador B/N (inicial en instalacion, final en cambio/retiro)", "number"),
            campo("contador_color", "Contador color (si aplica)", "number", requerido=False),
            campo("contador_escaner", "Contador escaner (si aplica)", "number", requerido=False),
            campo("contador_nuevo_bn", "Contador inicial B/N del equipo nuevo (cambio)", "number", requerido=False),
            campo("contador_nuevo_color", "Contador inicial color del equipo nuevo (cambio)", "number", requerido=False),
            campo("contador_nuevo_escaner", "Contador inicial escaner del equipo nuevo (cambio)", "number", requerido=False),
            campo("accesorios", "Accesorios entregados o recibidos", requerido=False),
            campo("toner_consumibles", "Toner o consumibles entregados o recibidos", requerido=False),
            campo("estado_fisico", "Estado fisico del equipo", "select", ESTADOS_FISICOS_ACTA, requerido=False),
            campo("pruebas_realizadas", "Pruebas realizadas", requerido=False),
            campo("capacitacion_realizada", "Capacitacion realizada", "boolean", ["Si", "No"], requerido=False),
            campo("motivo", "Motivo (cambio/retiro)", requerido=False),
            campo("recomendacion_tecnica", "Recomendacion tecnica posterior", "select", RECOMENDACIONES_ACTA,
                  requerido=False),
            campo("firma_cliente", "Firma del cliente (nombre de quien firma)", requerido=False),
            campo("firma_tecnico", "Firma del tecnico (nombre)", requerido=False),
            campo("evidencia", "Evidencia (enlace o descripcion; fotos en Adjuntos)", requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "cambios_retiros": {
    "etiqueta": "Cambios y Retiros",
    "modelo": CambiosRetiroRepositorio,
    "campos": [
        campo("equipo_id", "Equipo", "number"),
        campo("tipo_evento", "Tipo de evento", "select", ["cambio", "retiro"]),
        campo("equipo_reemplazo_id", "Equipo de reemplazo", "number", requerido=False),
        campo("cliente_id", "Cliente", "number", requerido=False),
        campo("contrato_id", "Contrato", "number", requerido=False),
        campo("contador_final", "Contador final", "number", requerido=False),
        campo("motivo", "Motivo"),
        campo("tecnico_responsable", "Tecnico responsable"),
        campo("persona_recibe", "Persona que recibe", requerido=False),
        campo("observaciones", "Observaciones", requerido=False),
    ],
},
    "equipos_respaldo": {
    "etiqueta": "Equipos de Respaldo",
    "modelo": EquiposRespaldoRepositorio,
    "campos": [
        campo("cliente_id", "Cliente", "number"),
        campo("contrato_id", "Contrato", "number", requerido=False),
        campo("equipo_principal_id", "Equipo principal", "number"),
        campo("equipo_respaldo_id", "Equipo de respaldo", "number"),
        campo("motivo", "Motivo"),
        campo("tecnico_responsable", "Tecnico responsable"),
        campo("contador_inicial_respaldo", "Contador inicial", "number", requerido=False),
        campo("fecha_estimada_retiro", "Fecha estimada de retiro", "date", requerido=False),
        campo("costo_asociado", "Costo asociado (vacio = depreciacion estimada)", "number", requerido=False),
        campo("observaciones", "Observaciones", requerido=False),
    ],
},
    "usuarios": {
        "etiqueta": "Usuarios",
        "modelo": UsuariosRepositorio,
        "campos": [
            campo("nombre_usuario", "Nombre de usuario"),
            campo("email", "Email"),
            campo("rol", "Rol", "select", opciones_enum(RolUsuario)),
            campo("estado", "Estado"),
        ],
        "enumeraciones": {
            "rol": RolUsuario,
        },
    },
    "lecturas": {
        "etiqueta": "Lecturas",
        "modelo": LecturasRepositorio,
        "campos": [
            # Seccion 8.1. Consumos, adicionales y contador anterior se calculan
            # (ver /api/lecturas-detalle/{id} y la facturacion automatica).
            campo("periodo", "Periodo (MM-YYYY)", requerido=False),
            campo("equipo_id", "Equipo", "number"),
            campo("contrato_id", "Contrato", "number", requerido=False),
            campo("cliente_id", "Cliente", "number", requerido=False),
            campo("contador_bn", "Contador actual B/N", "number"),
            campo("contador_color", "Contador actual color", "number"),
            campo("contador_escaner", "Contador actual escaner (si aplica)", "number", requerido=False),
            campo("responsable_lectura", "Responsable de la lectura"),
            campo("medio_lectura", "Medio de lectura", "select", MEDIOS_LECTURA),
            campo("evidencia_lectura", "Evidencia (enlace o descripcion; la foto va en Adjuntos)", requerido=False),
            # A mano solo pendiente/registrada; validar y observar son acciones
            # aparte (permiso "Validar lecturas") y facturada la pone la facturacion.
            campo("estado_lectura", "Estado de lectura (vacio = registrada)", "select",
                  ESTADOS_LECTURA_MANUALES, requerido=False),
            campo("observaciones", "Observaciones", requerido=False),
        ],
    },
    "rentabilidad": {
        "etiqueta": "Rentabilidad",
        "modelo": RentabilidadRepositorio,
        "campos": [
            # No requeridos: en la practica estos registros los crea
            # Servicio/RentabilidadAutomatica.generar_rentabilidad(), no el
            # formulario generico. Se exponen aqui sobre todo para que
            # /api/exportar/rentabilidad/excel funcione con la misma
            # infraestructura generica que el resto de tipos.
            campo("periodo", "Periodo (MM-YYYY)", requerido=False),
            campo("contrato_id", "Contrato", "number", requerido=False),
            campo("cliente_id", "Cliente", "number", requerido=False),
            campo("ingresos", "Ingresos", "number", requerido=False),
            campo("costos", "Costos", "number", requerido=False),
            campo("ganancia", "Ganancia", "number", requerido=False),
            campo("porcentaje_rentabilidad", "Porcentaje de rentabilidad", "number", requerido=False),
            campo("paginas_producidas", "Paginas producidas", "number", requerido=False),
            campo("ingreso_por_pagina", "Ingreso por pagina", "number", requerido=False),
            campo("costo_por_pagina", "Costo por pagina", "number", requerido=False),
            campo("clasificacion", "Clasificacion", "select",
                  ["alta", "media", "baja", "perdida", "sin_datos"], requerido=False),
        ],
    },
}



def obtener_tipos():
    # {clave_tipo: etiqueta legible} para poblar menus/selectores del frontend.
    return {clave: configuracion["etiqueta"] for clave, configuracion in CATALOGO_DATOS.items()}


def obtener_configuracion_frontend():
    # {clave_tipo: lista de campos} que el frontend usa para generar formularios.
    return {clave: configuracion["campos"] for clave, configuracion in CATALOGO_DATOS.items()}


def obtener_configuracion_tipo(tipo):
    # Busqueda case-insensitive de la config de un tipo; 404 si no existe en el catalogo.
    clave = tipo.lower()

    if clave not in CATALOGO_DATOS:
        raise HTTPException(status_code=404, detail="Tipo de dato no soportado")

    return CATALOGO_DATOS[clave]
