// Vista "Informes": resumen ejecutivo (con variación vs. mes anterior),
// comparativo financiero, tendencia de margen, indicadores operativos,
// recomendaciones (calculadas por el backend), cartera (con gráfica por
// estado), técnico (con gráficas en vez de listas de texto) y las
// consultas puntuales por cliente/equipo.

async function cargarInformes() {
    const periodo = periodoActual();
    actualizarLinksInformes(periodo);
    // Paso 21: aparte y sin esperar, para que un error en las graficas no los deje vacios.
    cargarComparativo(periodo).catch((error) => mostrarToast(error.message, "error"));
    cargarRankings().catch((error) => mostrarToast(error.message, "error"));

    const [generalResult, anteriorResult, financieraResult, carteraResult, tecnicoResult] = await Promise.allSettled([
        apiJson(`/api/informes/${periodo}${filtroEmpresa()}`),
        apiJson(`/api/informes/${periodoAnterior(periodo)}${filtroEmpresa()}`),
        apiJson(`/api/dashboard/${periodo}/serie-financiera?meses=6${filtroEmpresa("&")}`),
        apiJson(`/api/informes/${periodo}/cartera${filtroEmpresa()}`),
        apiJson(`/api/informes/${periodo}/tecnico`),
    ]);

    const general = settledValue(generalResult)?.informe || {};
    const generalAnterior = settledValue(anteriorResult)?.informe || null;
    const financiera = settledValue(financieraResult)?.serie || [];
    const cartera = settledValue(carteraResult)?.informe;
    const tecnico = settledValue(tecnicoResult)?.informe;

    renderResumenEjecutivo(general, generalAnterior);
    renderInformeComposicion(general);
    renderMargenTendencia(financiera);
    renderInformeOperacion(general);
    renderInformeRecomendaciones(general.recomendaciones);
    renderInformeCartera(cartera?.clientes || []);
    renderInformeTecnico(tecnico || {});

    [generalResult, carteraResult, tecnicoResult].forEach((result) => {
        if (result.status === "rejected") mostrarToast(result.reason.message, "error");
    });
}

// ===== Paso 21: comparativo mes a mes y rankings (seccion 17) =====

function valorIndicador(valor, unidad) {
    if (valor === null || valor === undefined) return "N/D";
    if (unidad === "dinero") return moneda(valor);
    if (unidad === "porcentaje") return porcentaje(valor);
    return entero(valor);
}

function celdaVariacion(valor, en, masEsMejor) {
    const td = document.createElement("td");
    td.style.whiteSpace = "nowrap";
    if (valor === null || valor === undefined) {
        td.textContent = "N/D";
        return td;
    }
    const signo = valor > 0 ? "▲" : valor < 0 ? "▼" : "";
    td.textContent = `${signo} ${Math.abs(valor).toFixed(1)}${en === "puntos" ? " pts" : "%"}`.trim();
    if (valor !== 0) td.className = (valor > 0) === masEsMejor ? "delta--good" : "delta--bad";
    return td;
}

async function cargarComparativo(periodo) {
    const data = await apiJson(`/api/informes/${periodo}/comparativo${filtroEmpresa()}`);
    renderComparativo(data.comparativo);
}

function renderComparativo(comp) {
    const head = $("comparativoHead");
    const body = $("comparativoBody");
    if (!head || !body) return;
    head.replaceChildren();
    body.replaceChildren();

    const tr = document.createElement("tr");
    ["Indicador", comp.periodo, comp.periodo_anterior, "Variación", `Acumulado ${comp.anio}`, "Variación acumulada"]
        .forEach((titulo) => {
            const th = document.createElement("th");
            th.textContent = titulo;
            tr.appendChild(th);
        });
    head.appendChild(tr);

    comp.indicadores.forEach((i) => {
        const row = document.createElement("tr");
        [i.etiqueta, valorIndicador(i.actual, i.unidad), valorIndicador(i.mes_anterior, i.unidad)].forEach((texto) => {
            const td = document.createElement("td");
            td.textContent = texto;
            row.appendChild(td);
        });
        row.appendChild(celdaVariacion(i.variacion_mes, i.variacion_en, i.mas_es_mejor));
        const acumulado = document.createElement("td");
        acumulado.textContent = i.acumulado_anio === null ? "—" : valorIndicador(i.acumulado_anio, i.unidad);
        row.appendChild(acumulado);
        row.appendChild(celdaVariacion(i.variacion_acumulada, i.variacion_en, i.mas_es_mejor));
        body.appendChild(row);
    });

    if ($("comparativoNota")) {
        $("comparativoNota").textContent = `La variación acumulada compara enero–${comp.periodo} contra el mismo tramo de ${comp.anio - 1}. `
            + "Cartera, contratos y equipos son saldos al cierre: se comparan contra el cierre del año anterior. El margen varía en puntos.";
    }
}

async function cargarRankings() {
    const periodo = periodoActual();
    const alcance = $("rankingAlcance")?.value || "mes";
    const empresa = filtroEmpresa("&");
    actualizarLinksComparativo(periodo, alcance);
    const data = await apiJson(`/api/informes/${periodo}/rankings?alcance=${alcance}${empresa}`);
    renderRankings(data.rankings);
}

function actualizarLinksComparativo(periodo, alcance) {
    const query = `?alcance=${alcance}${filtroEmpresa("&")}`;
    if ($("comparativoPdfLink")) $("comparativoPdfLink").href = `/api/informes/${periodo}/comparativo/pdf${query}`;
    if ($("comparativoExcelLink")) $("comparativoExcelLink").href = `/api/informes/${periodo}/comparativo/excel${query}`;
    ocultarSinExportar(["comparativoPdfLink", "comparativoExcelLink"]);
}

// Paso 22: sin permiso de exportar no se muestran los enlaces PDF/Excel.
function ocultarSinExportar(ids) {
    const visible = puedeExportar();
    ids.forEach((id) => {
        if ($(id)) $(id).hidden = !visible;
    });
}

function tablaRanking(titulo, filas, columnas) {
    const box = document.createElement("div");
    box.className = "stack";
    const h3 = document.createElement("h3");
    h3.textContent = titulo;
    h3.style.fontSize = "0.98rem";
    box.appendChild(h3);
    if (!filas.length) {
        empty(box, "Sin datos en el periodo.");
        return box;
    }
    const wrap = document.createElement("div");
    wrap.className = "table-wrap is-compact";
    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const trHead = document.createElement("tr");
    columnas.forEach(([etiqueta]) => {
        const th = document.createElement("th");
        th.textContent = etiqueta;
        trHead.appendChild(th);
    });
    thead.appendChild(trHead);
    const tbody = document.createElement("tbody");
    filas.forEach((fila) => {
        const tr = document.createElement("tr");
        columnas.forEach(([, valor]) => {
            const td = document.createElement("td");
            td.textContent = valor(fila);
            tr.appendChild(td);
        });
        tbody.appendChild(tr);
    });
    table.append(thead, tbody);
    wrap.appendChild(table);
    box.appendChild(wrap);
    return box;
}

function renderRankings(r) {
    const grid = $("rankingsGrid");
    if (!grid) return;
    grid.replaceChildren();
    const margen = (f) => (f.margen === null || f.margen === undefined ? "N/D" : porcentaje(f.margen));
    const cliente = [["Cliente", (f) => f.nombre || `#${f.cliente_id}`], ["Utilidad", (f) => moneda(f.utilidad)], ["Margen", margen]];
    const equipo = [["Equipo", (f) => f.serial || `#${f.equipo_id}`], ["Utilidad", (f) => moneda(f.utilidad)], ["Margen", margen]];
    grid.append(
        tablaRanking("Clientes más rentables", r.clientes_mas_rentables, cliente),
        tablaRanking("Clientes menos rentables", r.clientes_menos_rentables, cliente),
        tablaRanking("Equipos más rentables", r.equipos_mas_rentables, equipo),
        tablaRanking("Equipos menos rentables", r.equipos_menos_rentables, equipo),
        tablaRanking("Equipos con más fallas", r.equipos_mas_fallas,
            [["Equipo", (f) => f.serial || `#${f.equipo_id}`], ["Correctivos", (f) => entero(f.correctivos)]]),
    );
}

function periodoAnterior(periodo) {
    const [mesStr, anioStr] = periodo.split("-");
    let mes = parseInt(mesStr, 10) - 1;
    let anio = parseInt(anioStr, 10);
    if (mes < 1) {
        mes = 12;
        anio -= 1;
    }
    return `${String(mes).padStart(2, "0")}-${anio}`;
}

function deltaPorcentual(actual, anterior, invertido = false) {
    if (!anterior) return null;
    const cambio = ((actual - anterior) / Math.abs(anterior)) * 100;
    if (Math.abs(cambio) < 0.05) return null;
    const subiendo = cambio > 0;
    return { subiendo, bueno: invertido ? !subiendo : subiendo, texto: `${Math.abs(cambio).toFixed(1)}% vs. mes anterior` };
}

function deltaPuntos(actual, anterior) {
    if (anterior === null || anterior === undefined) return null;
    const cambio = actual - anterior;
    if (Math.abs(cambio) < 0.05) return null;
    const subiendo = cambio > 0;
    return { subiendo, bueno: subiendo, texto: `${Math.abs(cambio).toFixed(1)} pts vs. mes anterior` };
}

function heroStat(label, valor, formatter, deltaInfo) {
    const card = document.createElement("article");
    card.className = "hero-stat";
    card.append(textSpan(label), textStrong(formatter(valor)));
    if (deltaInfo) {
        const badge = document.createElement("span");
        badge.className = `delta ${deltaInfo.bueno ? "delta--good" : "delta--bad"}`;
        badge.textContent = `${deltaInfo.subiendo ? "▲" : "▼"} ${deltaInfo.texto}`;
        card.appendChild(badge);
    }
    return card;
}

function renderResumenEjecutivo(data, anterior) {
    const grid = $("heroStats");
    if (!grid) return;
    grid.replaceChildren();
    grid.append(
        heroStat("Facturado", data.facturado_mes, moneda, deltaPorcentual(data.facturado_mes, anterior?.facturado_mes)),
        heroStat("Recaudado", data.recaudado_mes, moneda, deltaPorcentual(data.recaudado_mes, anterior?.recaudado_mes)),
        heroStat("Utilidad", data.utilidad_bruta, moneda, deltaPorcentual(data.utilidad_bruta, anterior?.utilidad_bruta)),
        heroStat("Margen", data.margen_promedio, porcentaje, deltaPuntos(data.margen_promedio, anterior?.margen_promedio)),
        heroStat("Cartera pendiente", data.cartera_pendiente, moneda, deltaPorcentual(data.cartera_pendiente, anterior?.cartera_pendiente, true))
    );
}

function renderMargenTendencia(serie) {
    const container = $("margenTendenciaChart");
    if (!container) return;
    container.replaceChildren();
    destruirChart("margenTendencia");

    const conDatos = serie.filter((item) => item.facturado || item.recaudado);
    if (!conDatos.length) {
        empty(container, "Sin datos suficientes para la tendencia.");
        return;
    }

    const canvas = crearCanvas(container, 220);
    state.charts.margenTendencia = new Chart(canvas.getContext("2d"), {
        type: "line",
        data: {
            labels: serie.map((item) => item.periodo),
            datasets: [{
                label: "Margen",
                data: serie.map((item) => item.margen || 0),
                borderColor: chartColor("ok"),
                backgroundColor: chartColor("ok"),
                tension: 0.3,
                pointRadius: 3,
                fill: false,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { label: (ctx) => porcentaje(ctx.raw) } },
            },
            scales: { y: { ticks: { callback: (value) => `${value}%` } } },
        },
    });
}

function renderInformeOperacion(data) {
    renderKpiGroup("informeOperacionGrid", [
        ["Contratos", data.total_contratos, entero, "count"],
        ["Clientes", data.total_clientes, entero, "count"],
        ["Equipos", data.total_equipos, entero, "count"],
        ["Costos", data.costos_mes, moneda, "money"],
        ["Facturado fijo", data.facturado_fijo, moneda, "money"],
        ["Facturado adicionales", data.facturado_adicionales, moneda, "money"],
        ["Preventivos realizados", data.preventivos_realizados, entero, "count"],
        ["Correctivos", data.correctivos_del_mes, entero, "risk"],
        ["Contratos por vencer", data.contratos_por_vencer, entero, "risk"],
        ["Clientes en mora", data.clientes_en_mora, entero, "risk"],
        ["Baja rentabilidad", data.contratos_baja_rentabilidad, entero, "risk"],
        ["Páginas B/N", data.paginas_bn, entero, "count"],
        ["Páginas color", data.paginas_color, entero, "count"],
        ["Páginas adicionales", data.paginas_adicionales, entero, "count"],
        ["Contratos sin lectura", data.contratos_sin_lectura, entero, "risk"],
        ["Tóneres entregados", data.toneres_entregados, entero, "count"],
    ], "is-compact");
}

function renderInformeRecomendaciones(items) {
    const container = $("informeRecomendaciones");
    if (!container) return;
    container.replaceChildren();
    if (!items || !items.length) {
        empty(container, "Sin recomendaciones activas este periodo.");
        return;
    }
    items.forEach((texto) => {
        const div = document.createElement("div");
        div.className = "rec-item";
        div.textContent = texto;
        container.appendChild(div);
    });
}

function actualizarLinksInformes(periodo) {
    const links = {
        generalPdfLink: `/api/informes/${periodo}/pdf${filtroEmpresa()}`,
        generalExcelLink: `/api/informes/${periodo}/excel${filtroEmpresa()}`,
        carteraPdfLink: `/api/informes/${periodo}/cartera/pdf`,
        carteraExcelLink: `/api/informes/${periodo}/cartera/excel`,
        tecnicoPdfLink: `/api/informes/${periodo}/tecnico/pdf`,
        tecnicoExcelLink: `/api/informes/${periodo}/tecnico/excel`,
    };
    Object.entries(links).forEach(([id, href]) => {
        if ($(id)) $(id).href = href;
    });
    ocultarSinExportar(Object.keys(links));
}

function renderInformeComposicion(data) {
    const container = $("informeComposicionChart");
    if (!container) return;
    container.replaceChildren();
    destruirChart("informeComposicion");

    const categorias = ["Facturado", "Recaudado", "Costos", "Utilidad"];
    const valores = [data.facturado_mes || 0, data.recaudado_mes || 0, data.costos_mes || 0, data.utilidad_bruta || 0];
    if (!valores.some(Boolean)) {
        empty(container, "Sin datos financieros para el periodo.");
        return;
    }

    const canvas = crearCanvas(container, 220);
    state.charts.informeComposicion = new Chart(canvas.getContext("2d"), {
        type: "bar",
        data: {
            labels: categorias,
            datasets: [{
                data: valores,
                backgroundColor: [chartColor("accent"), chartColor("brand"), chartColor("danger"), chartColor("ok")],
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { label: (ctx) => moneda(ctx.raw) } },
            },
            scales: { y: { ticks: { callback: (value) => moneda(value) } } },
        },
    });
}

function renderInformeCartera(clientes) {
    const saldoPorEstado = clientes.reduce((acc, cliente) => {
        const estado = cliente.estado || "sin_estado";
        acc[estado] = (acc[estado] || 0) + (cliente.saldo_pendiente || 0);
        return acc;
    }, {});
    renderRankChart("carteraPorEstado", "carteraPorEstadoChart", saldoPorEstado, moneda, "danger");

    const head = $("carteraReportHead");
    const body = $("carteraReportBody");
    head.replaceChildren();
    body.replaceChildren();

    const tr = document.createElement("tr");
    ["Cliente", "Emitidas", "Pagadas", "Vencidas", "Saldo", "Mora", "Estado", "Compromisos", "Responsable", "Recomendación"].forEach((label) => {
        const th = document.createElement("th");
        th.textContent = label;
        tr.appendChild(th);
    });
    head.appendChild(tr);

    if (!clientes.length) {
        const emptyRow = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 10;
        td.className = "empty-state-cell";
        td.textContent = "Sin facturas en el periodo";
        emptyRow.appendChild(td);
        body.appendChild(emptyRow);
        return;
    }

    clientes.forEach((cliente) => {
        const row = document.createElement("tr");
        [
            cliente.cliente_id, cliente.facturas_emitidas, cliente.facturas_pagadas, cliente.facturas_vencidas,
            moneda(cliente.saldo_pendiente), cliente.dias_mora_max, cliente.estado,
            `${cliente.compromisos_pago} vigente(s)${cliente.compromisos_incumplidos ? `, ${cliente.compromisos_incumplidos} incumplido(s)` : ""}`,
            cliente.responsable_seguimiento, cliente.recomendacion,
        ].forEach((value) => appendCell(row, value));
        row.cells[4].style.whiteSpace = "nowrap";
        row.cells[6].style.whiteSpace = "nowrap";
        body.appendChild(row);
    });
}

function renderInformeTecnico(data) {
    const container = $("technicalReport");
    container.replaceChildren();
    container.append(
        keyValue("Correctivos del mes", entero(data.correctivos_del_mes)),
        keyValue("Tiempo promedio de respuesta", dias(data.tiempo_promedio_respuesta)),
        keyValue("Tiempo promedio de solución", dias(data.tiempo_promedio_solucion))
    );
    const t = data.tiempos_servicio;
    if (t) {
        container.append(
            keyValue("Respuesta promedio (horas)", horasTexto(t.tiempo_promedio_respuesta_horas)),
            keyValue("Solución promedio (horas)", horasTexto(t.tiempo_promedio_solucion_horas)),
            keyValue("Cumplimiento de respuesta", cumplimientoTexto(t.cumplimiento_respuesta_porcentaje, t.casos_medidos_respuesta)),
            keyValue("Cumplimiento de solución", cumplimientoTexto(t.cumplimiento_solucion_porcentaje, t.casos_medidos_solucion)),
            keyValue("Correctivos abiertos fuera de tiempo", entero(t.abiertos_vencidos)),
        );
    }
    renderIndicadoresTecnicos(container, data.indicadores);

    const chartsGrid = document.createElement("div");
    chartsGrid.className = "grid grid-2-even";
    container.appendChild(chartsGrid);

    crearBloqueGrafica(chartsGrid, "preventivosPorEstado", "Preventivos por estado");
    crearBloqueGrafica(chartsGrid, "equiposConFallas", "Equipos con más fallas");
    crearBloqueGrafica(chartsGrid, "repuestosMasUsados", "Repuestos más usados");
    crearBloqueGrafica(chartsGrid, "costosTecnicosPorContrato", "Costos técnicos por contrato");

    renderRankChart("preventivosPorEstado", "chart-preventivosPorEstado", data.preventivos_por_estado || {}, entero, "brand");
    renderRankChart("equiposConFallas", "chart-equiposConFallas", objectFromList(data.equipos_con_mas_fallas, "equipo_id", "fallas"), entero, "danger");
    renderRankChart("repuestosMasUsados", "chart-repuestosMasUsados", objectFromList(data.repuestos_mas_usados, "descripcion", "cantidad"), entero, "accent");
    renderRankChart("costosTecnicosPorContrato", "chart-costosTecnicosPorContrato", data.costos_tecnicos_por_contrato || {}, moneda, "ok");
}

// Paso 18: indicadores técnicos de la sección 13.3.
function renderIndicadoresTecnicos(container, ind) {
    if (!ind) return;
    const cp = ind.cumplimiento_preventivos || {};
    container.append(
        keyValue("Preventivos realizados", entero(ind.preventivos_realizados)),
        keyValue("Cumplimiento de preventivos", cp.cumplimiento_porcentaje === null || cp.cumplimiento_porcentaje === undefined
            ? "Sin preventivos programados" : `${porcentaje(cp.cumplimiento_porcentaje)} (${cp.cumplidos} de ${cp.programados})`),
        keyValue("Equipos con fallas recurrentes", (ind.equipos_fallas_recurrentes || [])
            .map((e) => `${e.serial || `#${e.equipo_id}`} (${e.correctivos})`).join(", ") || "Ninguno"),
        keyValue("Clientes con mayor demanda técnica", (ind.clientes_mayor_demanda || [])
            .map((c) => `${c.nombre || `#${c.cliente_id}`} (${c.total})`).join(", ") || "N/D"),
        keyValue("Correctivos por cliente", (ind.correctivos_por_cliente || [])
            .map((c) => `${c.nombre || `#${c.cliente_id}`} (${c.correctivos})`).join(", ") || "N/D"),
    );
    (ind.costo_tecnico_por_contrato || []).forEach((c) => {
        container.appendChild(keyValue(
            `Costo técnico contrato ${c.contrato_id ?? "sin contrato"}`,
            `${moneda(c.total)} (correctivos ${moneda(c.correctivos)} · respaldos ${moneda(c.respaldos)} · otros registrados ${moneda(c.registrados)})`,
        ));
    });
}

function crearBloqueGrafica(container, key, titulo) {
    const block = document.createElement("div");
    block.className = "stack";
    const heading = document.createElement("h3");
    heading.textContent = titulo;
    heading.style.fontSize = "0.98rem";
    const chartHost = document.createElement("div");
    chartHost.className = "rank-box";
    chartHost.id = `chart-${key}`;
    block.append(heading, chartHost);
    container.appendChild(block);
}

async function cargarInformeCliente() {
    const id = $("reportClientId").value;
    if (!id) return;
    try {
        const data = await apiJson(`/api/informes/${periodoActual()}/cliente/${id}`);
        renderDetalleInforme("clientReportDetail", data.informe, {
            pdf: `/api/informes/${periodoActual()}/cliente/${id}/pdf`,
            excel: `/api/informes/${periodoActual()}/cliente/${id}/excel`,
        });
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

async function cargarInformeEquipo() {
    const id = $("reportEquipoId").value;
    if (!id) return;
    try {
        const data = await apiJson(`/api/informes/${periodoActual()}/equipo/${id}`);
        renderDetalleInforme("equipoReportDetail", data.informe, {
            pdf: `/api/informes/${periodoActual()}/equipo/${id}/pdf`,
            excel: `/api/informes/${periodoActual()}/equipo/${id}/excel`,
        });
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

async function cargarFichaContrato() {
    const id = $("reportContratoId").value;
    if (!id) return;
    try {
        const data = await apiJson(`/api/contratos-detalle/${id}`);
        renderFichaContrato(data);
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

// Paso 17: tiempos de servicio comprometidos (seccion 6.4).
function horasTexto(valor) {
    return valor === null || valor === undefined ? "N/D" : `${Number(valor).toLocaleString("es-CO")} h`;
}

function cumplimientoTexto(porcentajeValor, casos) {
    if (porcentajeValor === null || porcentajeValor === undefined) return "Sin casos medidos";
    return `${porcentaje(porcentajeValor)} de ${casos} caso${casos === 1 ? "" : "s"}`;
}

function renderFichaContrato(data) {
    // Seccion 6: resumen, valor mensual (antes de IVA / IVA / total), equipos y
    // todos los campos guardados del contrato.
    const container = $("contratoDetail");
    container.replaceChildren();
    const c = data.contrato || {};
    const v = data.valor_mensual || {};
    const vence = data.dias_para_vencer;
    container.append(
        keyValue("Contrato", `${c.numero_contrato || "N/D"} (${c.estado_contrato || "sin estado"})`),
        keyValue("Cliente", data.cliente ? `${data.cliente.nombre} (#${data.cliente.id})` : "N/D"),
        keyValue("Sede principal", data.sede_principal ? data.sede_principal.nombre_sede : "N/D"),
        keyValue("Duracion", data.duracion_meses ? `${data.duracion_meses} meses` : "N/D"),
        keyValue("Vencimiento", vence === null || vence === undefined ? "Sin fecha de fin"
            : vence < 0 ? `Vencido hace ${-vence} dias` : `Faltan ${vence} dias`),
        keyValue(`Valor mensual antes de IVA (${v.moneda || "COP"})`, moneda(v.valor_antes_iva)),
        keyValue(`IVA (${v.porcentaje_iva ?? 0}%)`, moneda(v.valor_iva)),
        keyValue("Valor mensual total", moneda(v.valor_total)),
        keyValue("Equipos activos", String(data.cantidad_equipos || 0)),
    );
    const s = data.cumplimiento_servicio;
    if (s) {
        container.append(
            keyValue("Respuesta comprometida", horasTexto(s.tiempo_respuesta_comprometido)),
            keyValue("Solución comprometida", horasTexto(s.tiempo_solucion_comprometido)),
            keyValue("Correctivos del contrato", entero(s.casos)),
            keyValue("Cumplimiento de respuesta", cumplimientoTexto(s.cumplimiento_respuesta_porcentaje, s.casos_medidos_respuesta)),
            keyValue("Cumplimiento de solución", cumplimientoTexto(s.cumplimiento_solucion_porcentaje, s.casos_medidos_solucion)),
            keyValue("Respuesta promedio", horasTexto(s.tiempo_promedio_respuesta_horas)),
            keyValue("Solución promedio", horasTexto(s.tiempo_promedio_solucion_horas)),
        );
        if (s.abiertos_vencidos) container.appendChild(keyValue("Abiertos fuera de tiempo", entero(s.abiertos_vencidos)));
        if (s.fuera_de_contrato) container.appendChild(keyValue("Correctivos no incluidos en el contrato", entero(s.fuera_de_contrato)));
    }
    (data.equipos || []).forEach((e) => {
        container.appendChild(keyValue(
            `Equipo #${e.equipo_id}`,
            [e.modelo, e.numero_serie && `serie ${e.numero_serie}`, e.sede, e.area_uso].filter(Boolean).join(" · ") || "N/D",
        ));
    });
    Object.entries(c).forEach(([key, value]) => {
        if (value === null || value === undefined || value === "") return;
        const texto = value === true ? "Si" : value === false ? "No" : formatearValor(value, { nombre: key });
        container.appendChild(keyValue(labelize(key), texto));
    });
}

async function cargarFichaEquipo() {
    const id = $("fichaEquipoId").value;
    if (!id) return;
    try {
        const data = await apiJson(`/api/equipos-detalle/${id}`);
        renderFichaEquipo(data);
    } catch (error) {
        mostrarToast(error.message, "error");
    }
}

function renderFichaEquipo(data) {
    // Seccion 5: lo calculado primero (instalacion, contadores, mantenimientos,
    // fallas, valor) y despues todos los datos guardados del equipo.
    const container = $("fichaEquipoDetail");
    container.replaceChildren();
    const e = data.equipo || {};
    const t = data.tecnico || {};
    const f = data.financiero || {};
    const i = data.instalacion_actual;
    const numero = (v) => (v === null || v === undefined ? "N/D" : Number(v).toLocaleString("es-CO"));
    container.append(
        keyValue("Equipo", [e.codigo_interno, e.marca, e.modelo, e.numero_serie && `serie ${e.numero_serie}`].filter(Boolean).join(" · ") || "N/D"),
        keyValue("Estado", `${e.estado_equipo || "N/D"} / tecnico: ${e.estado_tecnico || "N/D"}`),
        keyValue("Instalado en", i ? `${i.cliente || "Cliente " + i.cliente_id} · contrato ${i.numero_contrato || i.contrato_id}${i.sede ? " · " + i.sede : ""}` : "No esta instalado"),
        keyValue("Contador actual B/N", numero(t.contador_actual_bn)),
        keyValue("Contador actual color", numero(t.contador_actual_color)),
        keyValue("Ultima lectura", t.ultima_lectura_id ? `${t.ultima_lectura_periodo || ""} (${fechaCorta(t.fecha_ultima_lectura)})` : "Sin lecturas"),
        keyValue("Consumo del ultimo mes", t.consumo_ultimo_mes === null ? "N/D"
            : `${numero(t.consumo_ultimo_mes)} pag.${t.uso_capacidad_porcentaje !== null ? ` (${t.uso_capacidad_porcentaje}% de la capacidad)` : ""}`),
        keyValue("Ultimo preventivo", fechaCorta(t.ultimo_preventivo)),
        keyValue("Proximo preventivo", fechaCorta(t.proximo_preventivo)),
        keyValue("Ultimo correctivo", fechaCorta(t.ultimo_correctivo)),
        keyValue("Fallas acumuladas", `${t.numero_fallas || 0}${t.fallas_recurrentes ? " (fallas recurrentes)" : ""}`),
        keyValue("Valor de adquisicion", f.valor_adquisicion === null ? "N/D" : moneda(f.valor_adquisicion)),
        keyValue("Depreciacion mensual", f.depreciacion_mensual === null ? "N/D" : moneda(f.depreciacion_mensual)),
        keyValue(`Valor actual${f.valor_actual_es_calculado ? " (estimado)" : ""}`, f.valor_estimado_actual === null ? "N/D" : moneda(f.valor_estimado_actual)),
        keyValue("Documentos", (data.documentos || []).map((d) => d.tipo_documento || d.nombre).join(", ") || "Ninguno"),
    );
    (data.movimientos || []).forEach((m) => container.appendChild(keyValue(
        `Acta ${m.numero_acta}`,
        `${labelize(m.tipo_acta)} · ${fechaHoraCorta(m.fecha)} · ${m.rol}${m.contrato_id ? ` · contrato ${m.contrato_id}` : ""}`,
    )));
    (t.fallas_reportadas || []).forEach((falla) => container.appendChild(keyValue("Falla reportada", falla)));
    (t.repuestos_cambiados || []).forEach((rep) => container.appendChild(keyValue("Repuestos cambiados", rep)));
    Object.entries(e).forEach(([key, value]) => {
        if (value === null || value === undefined || value === "") return;
        container.appendChild(keyValue(labelize(key), formatearValor(value, { nombre: key })));
    });
}

function renderDetalleInforme(containerId, data, links) {
    const container = $(containerId);
    container.replaceChildren();
    const actions = document.createElement("div");
    actions.className = "section-actions";
    if (puedeExportar()) actions.append(anchor("PDF", links.pdf), anchor("Excel", links.excel));
    container.appendChild(actions);
    Object.entries(data || {}).forEach(([key, value]) => {
        container.appendChild(keyValue(labelize(key), formatearValor(value, { nombre: key })));
    });
}
