// ---------------------------------------------------------------------
// Rentabilidad del mes (paso 10): calcula todos los contratos del periodo
// con /api/rentabilidad-calculada/{periodo}. GET = previsualizar,
// POST = guardar en la tabla rentabilidad.
// ---------------------------------------------------------------------

const ETIQUETAS_CLASIFICACION = {
    alta: "Alta",
    media: "Media",
    baja: "Baja",
    perdida: "Pérdida",
    sin_datos: "Sin datos",
};

const ETIQUETAS_ACCION = {
    en_observacion: "En observación",
    para_renegociar: "Para renegociar",
    para_finalizar: "Para finalizar",
};

function syncRentabilidadPanel() {
    const panel = $("rentabilidadAutomationPanel");
    if (!panel) return;
    panel.hidden = state.tipoActual !== "rentabilidad";
    const input = $("rentaPeriodo");
    if (input && !input.value) input.value = periodoActual();
    // Previsualizar lo puede cualquiera; guardar solo quien escribe rentabilidad.
    $("calcularRentabilidadBtn").hidden = !puedeEscribir("rentabilidad", state.usuario?.rol);
}

function parametrosMargen() {
    const minimo = $("rentaMargenMinimo").value;
    const alto = $("rentaMargenAlto").value;
    const params = {};
    if (minimo !== "") params.margen_minimo = Number(minimo);
    if (alto !== "") params.margen_alto = Number(alto);
    return params;
}

async function previsualizarRentabilidadMes() {
    const periodo = $("rentaPeriodo").value || periodoActual();
    const query = new URLSearchParams(parametrosMargen()).toString();
    try {
        const data = await apiJson(`/api/rentabilidad-calculada/${periodo}${query ? `?${query}` : ""}`);
        renderRentabilidadMes(data);
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

async function calcularRentabilidadMes() {
    const periodo = $("rentaPeriodo").value || periodoActual();
    const payload = { recalcular: $("rentaRecalcular").checked, ...parametrosMargen() };
    try {
        const data = await apiJson(`/api/rentabilidad-calculada/${periodo}`, {
            method: "POST",
            body: JSON.stringify(payload),
        });
        mostrarToast(data.message, "success");
        renderRentabilidadMes(data);
        await seleccionarTipo("rentabilidad");
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

function textoDesglose(costosPorTipo) {
    const partes = Object.entries(costosPorTipo || {}).map(([tipo, valor]) => `${labelize(tipo)}: ${moneda(valor)}`);
    return partes.length ? partes.join(" · ") : "Sin costos";
}

function renderRentabilidadMes(data) {
    const container = $("rentabilidadPreview");
    if (!container) return;
    container.replaceChildren();
    const resumen = data.resumen || {};
    const conteo = resumen.por_clasificacion || {};

    const summary = document.createElement("div");
    summary.className = "preview-grid";
    [
        ["Contratos", resumen.total_contratos],
        ["Ingreso sin IVA", moneda(resumen.ingreso_total)],
        ["Costos", moneda(resumen.costo_total)],
        ["Utilidad", moneda(resumen.utilidad_bruta)],
        ["Margen", porcentaje(resumen.margen)],
        ["Alta / Media", `${conteo.alta || 0} / ${conteo.media || 0}`],
        ["Baja / Pérdida", `${conteo.baja || 0} / ${conteo.perdida || 0}`],
        ["Sin datos", conteo.sin_datos || 0],
        ["Observar / Renegociar / Finalizar", ["en_observacion", "para_renegociar", "para_finalizar"]
            .map((accion) => resumen.por_accion?.[accion] || 0).join(" / ")],
    ].forEach(([label, value]) => summary.appendChild(keyValue(label, value)));
    container.appendChild(summary);

    const nota = document.createElement("div");
    nota.className = "inline-note";
    nota.textContent = `Umbrales: baja < ${resumen.margen_minimo}% · media < ${resumen.margen_alto}% · alta ≥ ${resumen.margen_alto}%. `
        + `Costos por tipo: ${textoDesglose(resumen.costos_por_tipo)}`;
    container.appendChild(nota);

    const contratos = data.contratos || [];
    if (!contratos.length) {
        empty(container, "No hay contratos vigentes ni movimientos en este periodo.");
        return;
    }

    const wrap = document.createElement("div");
    wrap.className = "table-wrap is-compact";
    const table = document.createElement("table");
    const head = document.createElement("thead");
    const headRow = document.createElement("tr");
    ["Contrato", "Cliente", "Ingreso sin IVA", "Costos", "Utilidad", "Margen", "Páginas", "Ingreso/pág.", "Costo/pág.", "Clasificación", "Acción sugerida", "Costos por tipo"]
        .forEach((titulo) => {
            const th = document.createElement("th");
            th.textContent = titulo;
            headRow.appendChild(th);
        });
    head.appendChild(headRow);
    table.appendChild(head);

    const body = document.createElement("tbody");
    contratos.forEach((c) => {
        const row = document.createElement("tr");
        [
            c.contrato_id,
            c.cliente_id ?? "N/D",
            moneda(c.ingreso_total),
            moneda(c.costo_total),
            moneda(c.utilidad_bruta),
            porcentaje(c.margen),
            c.paginas_producidas ?? "Sin lectura",
            c.ingreso_por_pagina == null ? "N/D" : moneda(c.ingreso_por_pagina),
            (c.costo_por_pagina == null ? "N/D" : moneda(c.costo_por_pagina))
                + (c.costo_por_pagina_estandar ? ` (estándar ${moneda(c.costo_por_pagina_estandar)})` : ""),
            ETIQUETAS_CLASIFICACION[c.clasificacion] || c.clasificacion,
            ETIQUETAS_ACCION[c.accion_sugerida] || "Ninguna",
            textoDesglose(c.costos_por_tipo),
        ].forEach((valor, indice) => {
            const td = document.createElement("td");
            td.textContent = valor;
            // Columnas de dinero, margen y paginas en una sola linea.
            if (indice >= 2 && indice <= 8) td.style.whiteSpace = "nowrap";
            row.appendChild(td);
        });
        body.appendChild(row);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    container.appendChild(wrap);
}
