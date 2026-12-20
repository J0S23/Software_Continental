// Estado global de la SPA y reglas de permisos.
//
// Paso 22: los permisos los manda el backend en /auth/me y /auth/login
// (state.permisos, calculados con Modulos/Permisos.py). El backend los vuelve
// a exigir en cada petición; aquí solo sirven para no mostrar lo que va a
// responder 403. La matriz PERMISOS_CREAR_EDITAR de abajo queda como respaldo
// por si state.permisos todavía no llegó. Reglas:
//   - Lectura: abierta salvo los tipos financieros (facturación, cartera,
//     pagos, compromisos, costos, rentabilidad) y usuarios.
//   - Visión general e Informes: solo roles financieros y gerenciales.
//   - Eliminar: solo Administrador general, sin excepción.
//   - "usuarios": solo Administrador general puede crear/editar.
//   - Cualquier otro tipo que no aparezca en PERMISOS_CREAR_EDITAR queda
//     cerrado a no-administradores: falla cerrado.

const ADMIN_ROLE = "Administrador general";

const ROLE_OPTIONS = [
    "Administrador general",
    "Gerencia",
    "Subgerencia financiera",
    "Coordinación de renta",
    "Ejecutivo comercial",
    "Servicio técnico",
    "Logística / almacén",
    "Facturación",
    "Cartera",
    "Consulta limitada",
];

const HIDDEN_DATA_TYPES = new Set(["usuarios"]);
const IMPORTABLE_TYPES = new Set([
    "clientes", "contactos_cliente", "sedes", "equipos", "contrato_equipos", "lecturas", "contratos",
    "facturacion", "pagos", "compromisos_pago", "costos", "cartera", "rentabilidad",
    "mantenimientos_preventivos", "servicios", "correctivos", "equipos_respaldo",
    "tipos_insumo", "entregas_toner", "repuestos",
]);

const TIPOS_SOLO_ADMIN_ESCRITURA = new Set(["usuarios"]);

const PERMISOS_CREAR_EDITAR = {
    clientes: ["Coordinación de renta", "Ejecutivo comercial"],
    sedes: ["Coordinación de renta", "Ejecutivo comercial"],
    contactos_cliente: ["Coordinación de renta", "Ejecutivo comercial"],
    equipos: ["Coordinación de renta", "Servicio técnico"],
    contrato_equipos: ["Coordinación de renta"],
    contratos: ["Coordinación de renta", "Ejecutivo comercial"],
    cambios_retiros: ["Servicio técnico"],
    actas: ["Servicio técnico", "Coordinación de renta"],
    equipos_respaldo: ["Servicio técnico"],
    lecturas: ["Coordinación de renta", "Servicio técnico"],
    servicios: ["Servicio técnico"],
    correctivos: ["Servicio técnico"],
    mantenimientos_preventivos: ["Servicio técnico"],
    repuestos: ["Logística / almacén", "Servicio técnico"],
    insumos: ["Logística / almacén"],
    tipos_insumo: ["Logística / almacén"],
    entregas_toner: ["Logística / almacén", "Servicio técnico"],
    costos: ["Subgerencia financiera", "Servicio técnico", "Logística / almacén"],
    costos_estandar: ["Subgerencia financiera"],
    facturacion: ["Facturación", "Subgerencia financiera"],
    cartera: ["Cartera", "Subgerencia financiera"],
    pagos: ["Cartera", "Facturación", "Subgerencia financiera"],
    compromisos_pago: ["Cartera", "Subgerencia financiera"],
    rentabilidad: ["Subgerencia financiera"],
};

function puedeEscribir(tipo, rol) {
    if (state.permisos) return state.permisos.escritura.includes(tipo);
    if (rol === ADMIN_ROLE) return true;
    if (TIPOS_SOLO_ADMIN_ESCRITURA.has(tipo)) return false;
    const permitidos = PERMISOS_CREAR_EDITAR[tipo];
    return Boolean(permitidos && permitidos.includes(rol));
}

// Permiso "Validar lecturas" (espejo de ROLES_VALIDAR_LECTURAS en Modulos/Permisos.py).
const ROLES_VALIDAR_LECTURAS = ["Coordinación de renta", "Facturación"];

function puedeValidarLecturas(rol) {
    if (state.permisos) return Boolean(state.permisos.validar_lecturas);
    return rol === ADMIN_ROLE || ROLES_VALIDAR_LECTURAS.includes(rol);
}

function puedeEliminar(rol) {
    if (state.permisos) return Boolean(state.permisos.eliminar);
    return rol === ADMIN_ROLE;
}

function esAdmin() {
    return state.usuario?.rol === ADMIN_ROLE;
}

// Sin state.permisos se deja ver (el backend decide); con ellos, se oculta.
function puedeLeer(tipo) {
    if (esAdmin()) return true;
    return state.permisos ? state.permisos.lectura.includes(tipo) : true;
}

function puedeVerHistorial(tipo) {
    if (esAdmin()) return true;
    return state.permisos ? state.permisos.historial.includes(tipo) : true;
}

function permisoGeneral(nombre) {
    if (esAdmin()) return true;
    return state.permisos ? Boolean(state.permisos[nombre]) : false;
}

const puedeVerInformes = () => permisoGeneral("ver_informes");
const puedeExportar = () => permisoGeneral("exportar");
const puedeAprobarContratos = () => permisoGeneral("aprobar_contratos");

function vistaPermitida(view) {
    if (!state.usuario) return false;
    if (view === "usuarios") return esAdmin();
    if (view === "dashboard" || view === "informes") return puedeVerInformes();
    const grupo = grupoPorVista(view);
    // Antes de cargar /api/tipos no se sabe que tipos hay: se deja pasar.
    if (grupo && Object.keys(state.tipos).length) return tiposDelGrupo(grupo).length > 0;
    return true;
}

function primeraVistaPermitida() {
    const orden = ["dashboard", ...DATA_GROUP_VIEWS.map((g) => g.view), "informes", "alertas"];
    return orden.find(vistaPermitida) || "alertas";
}

// Los 4 grupos del catálogo de datos: cada uno tiene su propio item del
// menú, pero comparten la misma plantilla de "workspace" (#view-datos).
const DATA_GROUP_VIEWS = [
    { view: "base_comercial", title: "Base comercial", eyebrow: "Clientes y contratos", keys: ["clientes", "contactos_cliente", "sedes", "contratos", "contrato_equipos", "equipos"] },
    { view: "operacion_mensual", title: "Operación mensual", eyebrow: "Lecturas y facturación", keys: ["lecturas", "facturacion", "pagos", "compromisos_pago", "costos", "costos_estandar", "rentabilidad"] },
    { view: "servicio_tecnico", title: "Servicio técnico", eyebrow: "Mantenimiento y soporte", keys: ["actas", "correctivos", "servicios", "mantenimientos_preventivos", "equipos_respaldo"] },
    { view: "inventario", title: "Inventario", eyebrow: "Consumibles y repuestos", keys: ["tipos_insumo", "entregas_toner", "repuestos"] },
];

const VIEW_META = {
    dashboard: { title: "Visión general", eyebrow: "Principal" },
    informes: { title: "Informes", eyebrow: "Gerencia" },
    alertas: { title: "Alertas", eyebrow: "Seguimiento" },
    usuarios: { title: "Usuarios", eyebrow: "Administración" },
};
DATA_GROUP_VIEWS.forEach((grupo) => {
    VIEW_META[grupo.view] = { title: grupo.title, eyebrow: grupo.eyebrow };
});

function grupoPorVista(view) {
    return DATA_GROUP_VIEWS.find((grupo) => grupo.view === view) || null;
}

function tiposDelGrupo(grupo) {
    return grupo.keys.filter((key) => state.tipos[key] && !HIDDEN_DATA_TYPES.has(key) && puedeLeer(key));
}

const state = {
    tipos: {},
    configuracion: {},
    tipoActual: "",
    registros: [],
    skip: 0,
    total: 0,
    editingId: null,
    usuario: null,
    permisos: null,
    currentView: "dashboard",
    currentAdjuntoTarget: null,
    lastFacturaPreview: null,
    facturaPreviewKey: null,
    alertas: [],
    alertasMeta: null,
    charts: {
        financial: null, costs: null, cartera: null,
        ingresosCliente: null, rentabilidadCliente: null, correctivosEquipo: null, toneresCliente: null,
        informeComposicion: null, margenTendencia: null, carteraPorEstado: null,
        preventivosPorEstado: null, equiposConFallas: null, repuestosMasUsados: null, costosTecnicosPorContrato: null,
    },
};
