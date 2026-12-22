# Matriz de permisos por rol para el CRUD generico de routers/datos.py.
#
# Reglas fijas (no dependen de esta matriz, se aplican aparte):
#   - Lectura (GET): desde el paso 22 sigue PERMISOS_LECTURA (mas abajo); los
#     tipos que no estan ahi los lee cualquier usuario logueado.
#   - Eliminar (DELETE): solo Administrador general, para TODOS los tipos
#    "Eliminar registros, solo para administrador".
#   - "usuarios" es un caso especial: solo Administrador general puede
#     crear/editar (ademas de eliminar). No sigue la matriz de abajo porque
#     un rol no-admin editando/creando cuentas podria escalar su propio rol.
from fastapi import HTTPException

from Modulos.enums import RolUsuario

# Tipos que solo el Administrador general puede crear/editar, sin excepcion.
TIPOS_SOLO_ADMIN_ESCRITURA = {"usuarios"}

# tipo -> roles (ademas de Administrador general, que siempre puede todo)
# habilitados para crear/editar (POST/PUT) ese tipo. Un tipo del catalogo
# que no aparezca aqui (y que tampoco este en TIPOS_SOLO_ADMIN_ESCRITURA)
# queda cerrado a cualquier no-admin: falla cerrado, no abierto.
PERMISOS_CREAR_EDITAR = {
    "clientes": {RolUsuario.COORDINACION_RENTA, RolUsuario.EJECUTIVO_COMERCIAL},
    "sedes": {RolUsuario.COORDINACION_RENTA, RolUsuario.EJECUTIVO_COMERCIAL},
    "contactos_cliente": {RolUsuario.COORDINACION_RENTA, RolUsuario.EJECUTIVO_COMERCIAL},
    "equipos": {RolUsuario.COORDINACION_RENTA, RolUsuario.SERVICIO_TECNICO},
    "contrato_equipos": {RolUsuario.COORDINACION_RENTA},
    "contratos": {RolUsuario.COORDINACION_RENTA, RolUsuario.EJECUTIVO_COMERCIAL},
    "actas": {RolUsuario.SERVICIO_TECNICO, RolUsuario.COORDINACION_RENTA},
    "equipos_respaldo": {RolUsuario.SERVICIO_TECNICO},
    "lecturas": {RolUsuario.COORDINACION_RENTA, RolUsuario.SERVICIO_TECNICO},
    "servicios": {RolUsuario.SERVICIO_TECNICO},
    "correctivos": {RolUsuario.SERVICIO_TECNICO},
    "mantenimientos_preventivos": {RolUsuario.SERVICIO_TECNICO},
    "repuestos": {RolUsuario.LOGISTICA_ALMACEN, RolUsuario.SERVICIO_TECNICO},
    "tipos_insumo": {RolUsuario.LOGISTICA_ALMACEN},
    "entregas_toner": {RolUsuario.LOGISTICA_ALMACEN, RolUsuario.SERVICIO_TECNICO},
    "costos": {
        RolUsuario.SUBGERENCIA_FINANCIERA,
        RolUsuario.SERVICIO_TECNICO,
        RolUsuario.LOGISTICA_ALMACEN,
    },
    # Costos estandar de la seccion 11.3 (paso 20).
    "costos_estandar": {RolUsuario.SUBGERENCIA_FINANCIERA},
    "facturacion": {RolUsuario.FACTURACION, RolUsuario.SUBGERENCIA_FINANCIERA},
    "cartera": {RolUsuario.CARTERA, RolUsuario.SUBGERENCIA_FINANCIERA},
    "pagos": {RolUsuario.CARTERA, RolUsuario.FACTURACION, RolUsuario.SUBGERENCIA_FINANCIERA},
    "compromisos_pago": {RolUsuario.CARTERA, RolUsuario.SUBGERENCIA_FINANCIERA},
    "rentabilidad": {RolUsuario.SUBGERENCIA_FINANCIERA},
}


# Permiso "Validar lecturas" (seccion 20.2), aparte de "Registrar lecturas"
# (que es crear/editar 'lecturas' en la matriz de arriba). Valida quien revisa
# los contadores antes de facturar; Administrador general siempre puede.
ROLES_VALIDAR_LECTURAS = {RolUsuario.COORDINACION_RENTA, RolUsuario.FACTURACION}


# ---------------- Permisos de lectura y de la seccion 20.2 (paso 22) ----------------
_G = RolUsuario
# Ven todo lo financiero.
_FINANCIEROS = {_G.GERENCIA, _G.SUBGERENCIA_FINANCIERA, _G.COORDINACION_RENTA, _G.FACTURACION, _G.CARTERA}
# Ven costos y rentabilidad (margenes de la empresa).
_GERENCIALES = {_G.GERENCIA, _G.SUBGERENCIA_FINANCIERA, _G.COORDINACION_RENTA}

# tipo -> roles que lo pueden LEER (ademas de Administrador general y de los
# roles que lo pueden crear/editar, que siempre lo leen). Un tipo que no este
# aqui lo lee cualquier usuario logueado (clientes, equipos, contratos,
# lecturas, servicio tecnico, inventario...). "Consulta limitada" solo ve esos.
PERMISOS_LECTURA = {
    "usuarios": set(),
    "facturacion": _FINANCIEROS | {_G.EJECUTIVO_COMERCIAL},
    "cartera": _FINANCIEROS | {_G.EJECUTIVO_COMERCIAL},
    "compromisos_pago": _FINANCIEROS | {_G.EJECUTIVO_COMERCIAL},
    "pagos": _FINANCIEROS,
    "costos": _GERENCIALES,
    "costos_estandar": _GERENCIALES,
    "rentabilidad": _GERENCIALES,
}

# "Ver informes gerenciales": dashboard, informe general, por cliente, de
# cartera, comparativo, rankings y rentabilidad calculada. El informe tecnico,
# el de equipo y las fichas son operativos: los ve cualquiera.
ROLES_VER_INFORMES = set(_FINANCIEROS)
# "Exportar informacion": PDF/Excel de informes y bases completas a Excel
# (ademas hay que poder leer lo que se exporta).
ROLES_EXPORTAR = set(_FINANCIEROS)
# "Ver historial de cambios": estos roles, y quien puede editar ese tipo.
ROLES_VER_HISTORIAL = set(_GERENCIALES)
# "Aprobar contratos": pasar un contrato a activo desde prospecto o en aprobacion.
ROLES_APROBAR_CONTRATOS = {_G.GERENCIA, _G.COORDINACION_RENTA}
ESTADOS_POR_APROBAR = {None, "", "prospecto", "en_aprobacion"}


def _es_administrador(usuario):
    return usuario.rol == RolUsuario.ADMINISTRADOR_GENERAL


def verificar_permiso_escritura(tipo, usuario):
    """Bloquea (403) un POST/PUT sobre 'tipo' si el rol de 'usuario' no esta
    autorizado. Administrador general siempre puede, sobre cualquier tipo."""
    if _es_administrador(usuario):
        return

    clave_tipo = tipo.lower()

    if clave_tipo in TIPOS_SOLO_ADMIN_ESCRITURA:
        raise HTTPException(
            status_code=403,
            detail=f"Solo un administrador general puede crear o editar '{tipo}'",
        )

    roles_permitidos = PERMISOS_CREAR_EDITAR.get(clave_tipo)
    if not roles_permitidos or usuario.rol not in roles_permitidos:
        raise HTTPException(
            status_code=403,
            detail=f"Tu rol ({usuario.rol.value}) no tiene permiso para crear o editar '{tipo}'",
        )


def verificar_permiso_eliminar(usuario):
    """DELETE: solo Administrador general, para todos los tipos sin excepcion
    (incluye 'usuarios')."""
    if not _es_administrador(usuario):
        raise HTTPException(
            status_code=403,
            detail="Solo un administrador general puede eliminar registros",
        )

def verificar_permiso_validar_lecturas(usuario):
    """Validar u observar lecturas: Administrador general y ROLES_VALIDAR_LECTURAS."""
    if _es_administrador(usuario) or usuario.rol in ROLES_VALIDAR_LECTURAS:
        return
    raise HTTPException(
        status_code=403,
        detail=f"Tu rol ({usuario.rol.value}) no tiene permiso para validar lecturas",
    )


def _negar(usuario, accion):
    raise HTTPException(status_code=403, detail=f"Tu rol ({usuario.rol.value}) no tiene permiso para {accion}")


def puede_escribir(tipo, usuario):
    if _es_administrador(usuario):
        return True
    clave = tipo.lower()
    return clave not in TIPOS_SOLO_ADMIN_ESCRITURA and usuario.rol in PERMISOS_CREAR_EDITAR.get(clave, set())


def puede_leer(tipo, usuario):
    clave = tipo.lower()
    if _es_administrador(usuario) or clave not in PERMISOS_LECTURA:
        return True
    return usuario.rol in PERMISOS_LECTURA[clave] or puede_escribir(clave, usuario)


def verificar_permiso_lectura(tipo, usuario):
    if not puede_leer(tipo, usuario):
        _negar(usuario, f"ver '{tipo}'")


def puede_ver_informes(usuario):
    return _es_administrador(usuario) or usuario.rol in ROLES_VER_INFORMES


def verificar_permiso_informes(usuario):
    if not puede_ver_informes(usuario):
        _negar(usuario, "ver informes gerenciales")


def ocultar_financiero(informe, usuario):
    """Los informes de equipo y tecnico son operativos y los ve cualquiera, pero
    sus costos e ingresos siguen las mismas reglas que el resto: se quitan a
    quien no puede leer esos datos."""
    if puede_ver_informes(usuario):
        return informe
    ocultas = {"ingreso_generado", "costo_total", "utilidad", "rentabilidad"}
    if not puede_leer("costos", usuario):
        ocultas |= {"costos", "costos_tecnicos_por_contrato", "costo_tecnico_por_contrato"}
    return {
        clave: ocultar_financiero(valor, usuario) if isinstance(valor, dict) else valor
        for clave, valor in informe.items() if clave not in ocultas
    }


def puede_descartar_alertas(usuario):
    return usuario.rol != RolUsuario.CONSULTA_LIMITADA


def verificar_permiso_descartar_alertas(usuario):
    """Descartar una alerta la oculta para TODA la empresa: quien solo consulta
    no puede hacerlo."""
    if not puede_descartar_alertas(usuario):
        _negar(usuario, "descartar alertas")


def puede_exportar(usuario):
    return _es_administrador(usuario) or usuario.rol in ROLES_EXPORTAR


def verificar_permiso_exportar(usuario, tipo=None):
    if not puede_exportar(usuario):
        _negar(usuario, "exportar informacion")
    if tipo is not None:
        verificar_permiso_lectura(tipo, usuario)


def puede_ver_historial(tipo, usuario):
    if not puede_leer(tipo, usuario):
        return False
    return _es_administrador(usuario) or usuario.rol in ROLES_VER_HISTORIAL or puede_escribir(tipo, usuario)


def verificar_permiso_historial(tipo, usuario):
    if not puede_ver_historial(tipo, usuario):
        _negar(usuario, f"ver el historial de '{tipo}'")


def puede_aprobar_contratos(usuario):
    return _es_administrador(usuario) or usuario.rol in ROLES_APROBAR_CONTRATOS


def es_aprobacion(estado_anterior, estado_nuevo):
    """True si el cambio deja activo un contrato que no lo estaba, desde
    CUALQUIER estado: si solo contaran prospecto y en aprobacion, bastaba con
    guardarlo como "suspendido" y luego pasarlo a activo."""
    nuevo = (estado_nuevo or "").strip().lower()
    anterior = (estado_anterior or "").strip().lower()
    return nuevo == "activo" and anterior != "activo"


def verificar_aprobacion_contrato(usuario, estado_anterior, estado_nuevo):
    if es_aprobacion(estado_anterior, estado_nuevo) and not puede_aprobar_contratos(usuario):
        _negar(usuario, "aprobar contratos: dejalo en 'en_aprobacion' para que Gerencia o Coordinacion de renta lo apruebe")


def permisos_de(usuario, tipos):
    """Resumen para el frontend (no reemplaza las verificaciones del backend)."""
    return {
        "lectura": sorted(t for t in tipos if puede_leer(t, usuario)),
        "escritura": sorted(t for t in tipos if puede_escribir(t, usuario)),
        "historial": sorted(t for t in tipos if puede_ver_historial(t, usuario)),
        "eliminar": _es_administrador(usuario),
        "descartar_alertas": puede_descartar_alertas(usuario),
        "ver_informes": puede_ver_informes(usuario),
        "exportar": puede_exportar(usuario),
        "aprobar_contratos": puede_aprobar_contratos(usuario),
        "validar_lecturas": _es_administrador(usuario) or usuario.rol in ROLES_VALIDAR_LECTURAS,
    }
