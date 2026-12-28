// Punto de entrada: fija el periodo por defecto, conecta todos los
// listeners y arranca verificando si ya hay sesión.

document.addEventListener("DOMContentLoaded", () => {
    setDefaultPeriod();
    initAuthTabs();
    bindStaticEvents();
    initSidebarToggle();
    initMenuMovil();
    initNavGroups();
    verificarSesion();
});

function setDefaultPeriod() {
    const today = new Date();
    $("periodInput").value = `${String(today.getMonth() + 1).padStart(2, "0")}-${today.getFullYear()}`;
}

function periodoActual() {
    const value = $("periodInput").value.trim();
    return value || `${String(new Date().getMonth() + 1).padStart(2, "0")}-${new Date().getFullYear()}`;
}

// Filtro por empresa facturadora (paso 11). Devuelve "" o "empresa=..." listo
// para pegar en la URL: con "?" si la URL no tiene query, con "&" si ya tiene.
function filtroEmpresa(separador = "?") {
    const empresa = $("empresaInput")?.value || "";
    return empresa ? `${separador}empresa=${encodeURIComponent(empresa)}` : "";
}

function bindStaticEvents() {
    bind("loginForm", "submit", iniciarSesion);
    bind("registroForm", "submit", registrarUsuario);
    bind("logoutBtn", "click", () => cerrarSesion());
    bind("cambiarClaveBtn", "click", () => abrirCambioClave());
    bind("closeClaveBtn", "click", cerrarCambioClave);
    bind("claveForm", "submit", cambiarClave);
    $("claveDialog").addEventListener("close", () => {
        // Con clave temporal el servidor no deja hacer nada mas: si la cierran con Escape, vuelve a abrirse.
        if (state.usuario?.debe_cambiar_contrasena) mostrarDialog("claveDialog");
    });
    bind("refreshBtn", "click", refrescarVistaActual);
    bind("periodInput", "change", () => {
        syncAutomationPeriod();
        refrescarVistaActual();
    });
    bind("empresaInput", "change", refrescarVistaActual);

    document.querySelectorAll(".nav-link").forEach((button) => {
        button.addEventListener("click", () => cambiarVista(button.dataset.view));
    });

    document.querySelector(".collapse")?.addEventListener("toggle", (event) => {
        if (!event.target.open) return;
        ["costs", "cartera", "ingresosCliente", "rentabilidadCliente", "correctivosEquipo", "toneresCliente"].forEach((key) => {
            state.charts[key]?.resize();
        });
    });

    bind("tipoSelector", "change", (event) => seleccionarTipo(event.target.value));
    bind("formDatos", "submit", guardarRegistro);
    bind("resetFormBtn", "click", limpiarFormulario);
    bind("nuevoRegistroBtn", "click", () => {
        limpiarFormulario();
        irAlFormulario();
    });
    bind("cancelEditBtn", "click", limpiarFormulario);
    bind("recordSearch", "input", renderTabla);
    bind("paginaAnteriorBtn", "click", irPaginaAnterior);
    bind("paginaSiguienteBtn", "click", irPaginaSiguiente);
    bind("exportCurrentBtn", "click", exportarTipoActual);
    bind("downloadTemplateBtn", "click", descargarPlantilla);
    bind("importBtn", "click", importarExcel);
    bind("previewFacturaBtn", "click", previsualizarFacturacion);
    bind("generarFacturaBtn", "click", generarFacturacionAutomatica);
    bind("autoContratoId", "input", resetFacturaPreview);
    bind("autoPeriodo", "input", resetFacturaPreview);
    bind("previewRentabilidadBtn", "click", previsualizarRentabilidadMes);
    bind("calcularRentabilidadBtn", "click", calcularRentabilidadMes);

    bind("loadReportsBtn", "click", cargarInformes);
    bind("rankingAlcance", "change", () => cargarRankings().catch((error) => mostrarToast(error.message, "error")));
    bind("loadClientReportBtn", "click", cargarInformeCliente);
    bind("loadEquipoReportBtn", "click", cargarInformeEquipo);
    bind("loadContratoDetailBtn", "click", cargarFichaContrato);
    bind("loadFichaEquipoBtn", "click", cargarFichaEquipo);
    bind("loadAlertsBtn", "click", cargarAlertas);
    bind("includeDiscardedFilter", "change", cargarAlertas);
    bind("alertLevelFilter", "change", renderAlertasActivas);
    bind("loadUsersBtn", "click", cargarUsuarios);

    bind("closeAdjuntosBtn", "click", cerrarAdjuntos);
    bind("adjuntosForm", "submit", subirAdjunto);
    bind("closeHistoryBtn", "click", cerrarHistorial);
    bind("closeDevolucionBtn", "click", cerrarDevolucion);
    bind("devolucionForm", "submit", devolverRespaldo);
}
