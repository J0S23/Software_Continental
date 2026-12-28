// Navegación entre vistas y carga de metadata (/api/tipos, /api/configuracion).

async function cargarConfiguracionInicial() {
    if (Object.keys(state.tipos).length) return;

    try {
        const [tipos, configuracion] = await Promise.all([
            apiJson("/api/tipos"),
            apiJson("/api/configuracion"),
        ]);
        state.tipos = tipos;
        state.configuracion = configuracion;
    } catch (error) {
        mostrarToast(`No se pudo cargar la configuración: ${error.message}`, "error");
    }
}

function cambiarVista(view) {
    if (!VIEW_META[view] || !vistaPermitida(view)) return;
    state.currentView = view;

    const grupo = grupoPorVista(view);
    const sectionId = grupo ? "datos" : view;

    document.querySelectorAll(".nav-link").forEach((button) => {
        button.classList.toggle("is-active", button.dataset.view === view);
    });
    document.querySelectorAll(".view").forEach((section) => {
        section.classList.toggle("is-active", section.id === `view-${sectionId}`);
    });

    $("activeViewTitle").textContent = VIEW_META[view].title;
    $("activeViewEyebrow").textContent = VIEW_META[view].eyebrow;

    if (grupo) {
        $("datosEyebrow").textContent = grupo.eyebrow;
        $("datosTitle").textContent = grupo.title;
        renderModuleNav(grupo);
        const disponibles = tiposDelGrupo(grupo);
        if (!disponibles.includes(state.tipoActual)) {
            seleccionarTipo(disponibles[0] || "");
            return;
        }
    }

    refrescarVistaActual();
}

function refrescarVistaActual() {
    if (!state.usuario) return;

    const loaders = {
        dashboard: cargarDashboard,
        base_comercial: obtenerDatos,
        operacion_mensual: obtenerDatos,
        servicio_tecnico: obtenerDatos,
        inventario: obtenerDatos,
        informes: cargarInformes,
        alertas: cargarAlertas,
        usuarios: cargarUsuarios,
    };
    loaders[state.currentView]?.();
}

function renderModuleNav(grupo) {
    const selector = $("tipoSelector");
    const nav = $("tipoGroups");
    selector.replaceChildren(new Option("Selecciona módulo", ""));
    nav.replaceChildren();

    const keys = tiposDelGrupo(grupo);
    keys.forEach((key) => {
        selector.appendChild(new Option(state.tipos[key], key));
        nav.appendChild(crearModuloButton(key));
    });
}

function crearModuloButton(key) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "module-btn";
    button.dataset.tipo = key;
    const label = document.createElement("span");
    label.textContent = state.tipos[key];
    const code = document.createElement("small");
    code.textContent = key;
    button.append(label, code);
    button.addEventListener("click", () => seleccionarTipo(key));
    return button;
}

function initSidebarToggle() {
    const shell = $("appShell");
    const btn = $("sidebarCollapseBtn");
    if (!btn || !shell) return;

    btn.addEventListener("click", () => {
        const collapsed = shell.classList.toggle("is-sidebar-collapsed");
        btn.setAttribute("aria-expanded", String(!collapsed));
    });
}

// Menú del celular (en escritorio el botón no se ve; ver style.css).
function initMenuMovil() {
    const shell = $("appShell");
    const btn = $("menuBtn");
    const abrir = (abierto) => {
        shell.classList.toggle("is-menu-open", abierto);
        btn.setAttribute("aria-expanded", String(abierto));
    };

    btn.addEventListener("click", () => abrir(!shell.classList.contains("is-menu-open")));
    document.addEventListener("keydown", (event) => {
        if (event.key !== "Escape" || !shell.classList.contains("is-menu-open")) return;
        abrir(false);
        btn.focus();
    });
    // Al elegir una pantalla o una opción de la cuenta, el menú estorba.
    document.querySelectorAll(".nav-link, .sidebar__footer .btn").forEach((opcion) => {
        opcion.addEventListener("click", () => {
            if (!shell.classList.contains("is-menu-open")) return;
            abrir(false);
            window.scrollTo(0, 0);
        });
    });
}

function initNavGroups() {
    document.querySelectorAll(".nav-group__toggle").forEach((toggle) => {
        toggle.addEventListener("click", () => {
            const group = toggle.closest(".nav-group");
            const collapsed = group.classList.toggle("is-collapsed");
            toggle.setAttribute("aria-expanded", String(!collapsed));
        });
    });
}
