// Paleta de comandos (Ctrl+K): ir a pantallas, tipos de dato y registros.
// Sin animación de apertura: se usa muchas veces al día con el teclado.

const ICONO_VISTA = { dashboard: "i-panel", alertas: "i-bell", base_comercial: "i-briefcase", operacion_mensual: "i-calendar", servicio_tecnico: "i-wrench", inventario: "i-box", informes: "i-file", usuarios: "i-users" };
let paletaItems = [];
let paletaSel = 0;

function entradasPaleta() {
    const items = [];
    Object.entries(VIEW_META).forEach(([view, meta]) => {
        if (vistaPermitida(view)) items.push({ grupo: "Pantallas", texto: meta.title, icono: ICONO_VISTA[view], accion: () => cambiarVista(view) });
    });
    DATA_GROUP_VIEWS.forEach((g) => tiposDelGrupo(g).forEach((tipo) => {
        items.push({ grupo: "Datos", texto: state.tipos[tipo], sub: g.title, icono: ICONO_VISTA[g.view], accion: () => irATipo(g.view, tipo) });
    }));
    [["clientes", "Cliente"], ["contratos", "Contrato"], ["equipos", "Equipo"]].forEach(([tipo, nombre]) => {
        const grupo = DATA_GROUP_VIEWS.find((g) => g.keys.includes(tipo));
        (state.lookups[tipo] ? [...state.lookups[tipo].values()] : []).forEach((r) => {
            const sub = tipo === "contratos" ? state.lookups.clientes?.get(Number(r.raw.cliente_id))?.label : (r.raw.nit || r.raw.numero_serie || "");
            items.push({ grupo: "Registros", texto: r.label, sub: [nombre, sub].filter(Boolean).join(" · "), icono: ICONO_VISTA[grupo.view], accion: () => irATipo(grupo.view, tipo, r.raw) });
        });
    });
    items.push({ grupo: "Acciones", texto: document.body.classList.contains("rail-collapsed") ? "Expandir menú lateral" : "Contraer menú lateral", icono: "i-collapse", accion: alternarRiel });
    items.push({ grupo: "Acciones", texto: "Cerrar sesión", icono: "i-logout", accion: () => cerrarSesion() });
    return items;
}

async function irATipo(view, tipo, registro = null) {
    cambiarVista(view);
    if (state.tipoActual !== tipo) await seleccionarTipo(tipo);
    if (registro) abrirDetalle(registro);
}

function abrirPaleta() {
    if (!state.usuario) return;
    const dialog = $("palette");
    if (dialog.open) return;
    $("paletteInput").value = "";
    dialog.showModal();
    renderPaleta();
    if (!state.lookupsCargados) cargarLookups().then(() => dialog.open && renderPaleta());
}

function renderPaleta() {
    const q = normalizarTexto($("paletteInput").value);
    const todos = entradasPaleta();
    paletaItems = q
        ? todos.filter((i) => normalizarTexto(`${i.texto} ${i.sub || ""}`).includes(q)).slice(0, 40)
        : todos.filter((i) => i.grupo !== "Registros");
    paletaSel = 0;
    const lista = $("paletteList");
    lista.replaceChildren();
    if (!paletaItems.length) {
        lista.appendChild(el("div", "palette__empty", "Sin resultados para esa búsqueda."));
        return;
    }
    let grupoActual = "";
    paletaItems.forEach((item, i) => {
        if (item.grupo !== grupoActual) { grupoActual = item.grupo; lista.appendChild(el("div", "palette__group", grupoActual)); }
        const fila = el("button", "palette__item");
        fila.type = "button";
        fila.setAttribute("role", "option");
        fila.append(icono(item.icono), el("span", "", item.texto));
        if (item.sub) fila.appendChild(el("small", "", item.sub));
        fila.addEventListener("click", () => ejecutarPaleta(i));
        fila.addEventListener("mousemove", () => marcarPaleta(i));
        lista.appendChild(fila);
    });
    marcarPaleta(0);
}

function marcarPaleta(i) {
    paletaSel = i;
    $("paletteList").querySelectorAll(".palette__item").forEach((b, j) => {
        b.classList.toggle("is-sel", j === i);
        b.setAttribute("aria-selected", String(j === i));
        if (j === i) b.scrollIntoView({ block: "nearest" });
    });
}

function ejecutarPaleta(i) {
    const item = paletaItems[i];
    $("palette").close();
    item?.accion();
}

function initPaleta() {
    bind("openPaletteBtn", "click", abrirPaleta);
    bind("paletteInput", "input", renderPaleta);
    $("paletteInput").addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown") { e.preventDefault(); marcarPaleta(Math.min(paletaSel + 1, paletaItems.length - 1)); }
        if (e.key === "ArrowUp") { e.preventDefault(); marcarPaleta(Math.max(paletaSel - 1, 0)); }
        if (e.key === "Enter") { e.preventDefault(); ejecutarPaleta(paletaSel); }
    });
    document.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); abrirPaleta(); return; }
        const escribiendo = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.querySelector("dialog[open]");
        if (e.key === "/" && !escribiendo && grupoPorVista(state.currentView)) { e.preventDefault(); $("recordSearch").focus(); }
    });
}
