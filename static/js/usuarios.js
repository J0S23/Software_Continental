// Vista "Usuarios": aprobar o rechazar solicitudes y administrar las cuentas
// (rol, activar/desactivar, contraseña temporal). Solo Administrador general
// llega aquí; ver vistaPermitida() en state.js. El servidor lo vuelve a exigir.

async function cargarUsuarios() {
    try {
        const data = await apiJson("/auth/usuarios");
        const usuarios = data.usuarios || [];
        const pendientes = usuarios.filter((u) => u.estado_aprobacion === "pendiente");
        const resto = usuarios.filter((u) => u.estado_aprobacion !== "pendiente");
        renderUsuarios("pendingUsersList", pendientes, "Sin usuarios pendientes.", tarjetaPendiente);
        renderUsuarios("accountsList", resto, "Sin cuentas.", tarjetaCuenta);
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

function renderUsuarios(id, usuarios, vacio, tarjeta) {
    const container = $(id);
    container.replaceChildren(...usuarios.map(tarjeta));
    if (!usuarios.length) empty(container, vacio);
}

function selectorRol(usuario) {
    const select = document.createElement("select");
    select.className = "select";
    select.setAttribute("aria-label", `Rol de ${usuario.email}`);
    ROLE_OPTIONS.forEach((role) => select.appendChild(new Option(role, role)));
    select.value = usuario.rol || "Consulta limitada";
    return select;
}

function tarjetaUsuario(usuario, detalle, botones) {
    const card = document.createElement("article");
    card.className = "user-card";
    const info = document.createElement("div");
    info.append(textStrong(usuario.email), textSpan(detalle));
    const actions = document.createElement("div");
    actions.className = "section-actions";
    actions.append(...botones);
    card.append(info, actions);
    return card;
}

function tarjetaPendiente(usuario) {
    const rol = selectorRol(usuario);
    return tarjetaUsuario(usuario, `Pide el rol ${usuario.rol || "no indicado"}`, [
        rol,
        actionButton("Aprobar", () => accionUsuario(usuario.id, "aprobar", { rol: rol.value }), "primary"),
        actionButton("Rechazar", () => accionUsuario(usuario.id, "rechazar"), "danger"),
    ]);
}

function tarjetaCuenta(usuario) {
    if (usuario.estado_aprobacion === "rechazado") {
        const rol = selectorRol(usuario);
        return tarjetaUsuario(usuario, "Rechazada", [
            rol, actionButton("Aprobar", () => accionUsuario(usuario.id, "aprobar", { rol: rol.value })),
        ]);
    }

    const propia = usuario.email === state.usuario?.email;
    const detalle = [
        usuario.activo ? "Activa" : "Desactivada",
        usuario.debe_cambiar_contrasena ? "debe cambiar su contraseña temporal" : "",
        propia ? "tu cuenta" : "",
    ].filter(Boolean).join(" · ");
    if (propia) return tarjetaUsuario(usuario, `${usuario.rol} · ${detalle}`, []);

    const rol = selectorRol(usuario);
    return tarjetaUsuario(usuario, detalle, [
        rol,
        actionButton("Guardar rol", () => accionUsuario(usuario.id, "aprobar", { rol: rol.value }, "Rol actualizado")),
        actionButton("Restablecer contraseña", () => restablecerClave(usuario)),
        usuario.activo
            ? actionButton("Desactivar", () => {
                if (confirm(`¿Desactivar a ${usuario.email}? Su sesión se cierra de inmediato.`)) {
                    accionUsuario(usuario.id, "estado", { activo: false });
                }
            }, "danger")
            : actionButton("Activar", () => accionUsuario(usuario.id, "estado", { activo: true }), "primary"),
    ]);
}

async function accionUsuario(id, accion, cuerpo = {}, mensaje = "") {
    try {
        const data = await apiJson(`/auth/${id}/${accion}`, { method: "POST", body: JSON.stringify(cuerpo) });
        mostrarToast(mensaje || data.message, "success");
    } catch (error) {
        mostrarToast(error.message, "error");
    }
    await cargarUsuarios();
}

async function restablecerClave(usuario) {
    if (!confirm(`¿Crear una contraseña temporal para ${usuario.email}? La actual deja de servir.`)) return;
    try {
        const data = await apiJson(`/auth/${usuario.id}/restablecer`, { method: "POST" });
        await cargarUsuarios();
        // Se muestra una sola vez: no queda guardada en ningún lado.
        prompt(`Contraseña temporal de ${usuario.email}. Cópiala y entrégasela en privado; tendrá que cambiarla al entrar.`,
            data.contrasena_temporal);
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}
