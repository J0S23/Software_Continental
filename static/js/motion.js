// Movimiento: solo para cambios de estado. Todo respeta prefers-reduced-motion.
//   contador(el, texto)      cifras que ruedan como el contador de una impresora
//   transicionVista(fn)      fundido corto al cambiar de pantalla (View Transitions)
//   sincronizarIndicadores() mueve el fondo activo del menú, pestañas y selectores

const sinMovimiento = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function contador(nodo, texto) {
    texto = String(texto ?? "");
    if (nodo.dataset.valor === texto) return;
    const previo = nodo.dataset.valor || "";
    nodo.dataset.valor = texto;
    nodo.setAttribute("aria-label", texto);
    if (sinMovimiento()) { nodo.textContent = texto; return; }

    const caja = el("span", "odo");
    caja.setAttribute("aria-hidden", "true");
    const columnas = [];
    [...texto].forEach((c) => {
        if (!/\d/.test(c)) { caja.appendChild(el("span", "", c)); return; }
        const d = el("span", "odo__d");
        const col = el("span", "odo__col");
        for (let i = 0; i <= 9; i++) col.appendChild(el("span", "", String(i)));
        d.appendChild(col);
        caja.appendChild(d);
        columnas.push([col, Number(c)]);
    });
    nodo.replaceChildren(caja);

    // Parte del valor anterior (o de cero) y rueda hasta el nuevo, de derecha a izquierda.
    const digitosPrevios = previo.replace(/\D/g, "").padStart(columnas.length, "0").slice(-columnas.length);
    columnas.forEach(([col], i) => { col.style.transition = "none"; col.style.transform = `translateY(-${Number(digitosPrevios[i] || 0) * 10}%)`; });
    caja.getBoundingClientRect();
    columnas.forEach(([col, n], i) => {
        col.style.transition = "";
        col.style.transitionDelay = `${(columnas.length - 1 - i) * 35}ms`;
        col.style.transform = `translateY(-${n * 10}%)`;
    });
}

function transicionVista(fn) {
    if (!document.startViewTransition || sinMovimiento() || document.hidden) { fn(); return; }
    document.startViewTransition(fn);
}

/* ------------------------------ Indicadores deslizantes ------------------------------ */

function colocar(indicador, activo, eje) {
    if (!activo || !activo.offsetParent) { indicador.style.opacity = "0"; return; }
    const nuevo = !indicador.dataset.listo;
    if (nuevo) indicador.style.transition = "none";
    indicador.style.opacity = "1";
    if (eje === "y") {
        indicador.style.transform = `translateY(${activo.offsetTop}px)`;
        indicador.style.height = `${activo.offsetHeight}px`;
    } else {
        indicador.style.transform = `translateX(${activo.offsetLeft}px)`;
        indicador.style.width = `${activo.offsetWidth}px`;
    }
    if (nuevo) { indicador.getBoundingClientRect(); indicador.style.transition = ""; indicador.dataset.listo = "1"; }
}

function asegurar(contenedor, clase) {
    let ind = contenedor.querySelector(`:scope > .${clase}`);
    if (!ind) { ind = el("span", clase); ind.setAttribute("aria-hidden", "true"); contenedor.prepend(ind); }
    return ind;
}

function sincronizarIndicadores() {
    const rail = $("railInk");
    if (rail) colocar(rail, document.querySelector("#mainNav .nav-link.is-active"), "y");
    document.querySelectorAll(".seg").forEach((seg) => colocar(asegurar(seg, "seg__thumb"), seg.querySelector("button.is-active"), "x"));
    document.querySelectorAll(".tabs").forEach((tabs) => colocar(asegurar(tabs, "tabs__ink"), tabs.querySelector(".tab.is-active"), "x"));
}

let indicadoresPendiente = false;
function programarIndicadores() {
    if (indicadoresPendiente) return;
    indicadoresPendiente = true;
    requestAnimationFrame(() => { indicadoresPendiente = false; sincronizarIndicadores(); });
}

document.addEventListener("DOMContentLoaded", () => {
    // Cualquier cambio de "is-active" o de pestañas vuelve a ubicar los indicadores.
    new MutationObserver(programarIndicadores).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["class", "hidden"] });
    window.addEventListener("resize", programarIndicadores);
    document.fonts?.ready.then(programarIndicadores);
});
