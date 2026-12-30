"use strict";

// Rejilla de ritmos del editor: cada casilla es una semicorchea. Usa editor.js y pagina.js.

const PASOS = 16; // casillas de un compás
const PASOS_POR_PULSO = 4;
const PULSOS = PASOS / PASOS_POR_PULSO;
const SUAVE = 0.5;
const RITMOS_MAXIMOS = 8;
const FRACCIONES = ["", " y cuarto", " y medio", " y tres cuartos"];

const elegidos = {}; // ritmo a la vista de cada pieza
// Los que usa la pieza del reproductor: [en la A, en la B o en los solos del blues].
let sonados = {};
const dobles = new Set(); // piezas con el segundo compás a la vista, aunque esté vacío

const pulsoDe = (golpe) => (Array.isArray(golpe) ? golpe[0] : golpe);
const esBateria = (pieza) => ["bombo", "caja", "platillo"].includes(pieza);
const rotuloDe = (pieza) => VOCES[pieza]
  || pieza[0].toUpperCase() + pieza.slice(1).replaceAll("_", " ");

function olvidarRitmos() {
  for (const pieza of Object.keys(elegidos)) delete elegidos[pieza];
  dobles.clear();
  soltarNotas();
}

/** Anota qué ritmos suenan en la pieza del reproductor, si es del estilo que se modifica. */
function marcarRitmos() {
  if (!original) return;
  sonados = pieza?.eleccion.estilo === original.nombre ? { ...pieza.ritmos } : {};
  for (const [cual, [principal]] of Object.entries(sonados)) {
    // Si se está cambiando otro, sigue a la vista.
    if (iguales(actual.ritmos[cual], original.ritmos[cual])) elegidos[cual] = principal;
  }
  dibujarRitmos();
}

// --- Cambios ---

function cambiarRitmo(cual, patrones, foco) {
  actual.ritmos[cual] = patrones;
  const fila = dibujarRitmo(cual);
  document.querySelector(`[data-ritmo="${cual}"]`).replaceWith(fila);
  fila.querySelector(foco)?.focus();
  avisarCambios();
}

function ponerPatron(cual, patron, foco) {
  const ordenado = [...patron].sort((a, b) => pulsoDe(a) - pulsoDe(b));
  cambiarRitmo(cual, actual.ritmos[cual].with(elegidos[cual], ordenado), foco);
}

/** Cuántos ritmos hay influye en el sorteo, así que ya no se sabe cuáles sonarán. */
function cambiarCuantos(cual, patrones, elegido) {
  elegidos[cual] = elegido;
  dobles.delete(cual);
  soltarNotas();
  sonados = cual in actual.voces ? {} : { ...sonados, [cual]: undefined };
  actual.ritmos[cual] = patrones;
  dibujarRitmos();
  avisarCambios();
  document.querySelector(`[data-ritmo="${cual}"] .cual [aria-pressed="true"]`)?.focus();
}

/** Nada, fuerte y, en la percusión, también suave. */
function fuerzaDe(golpe, pulso) {
  if (golpe === undefined) return 0;
  if (Array.isArray(golpe)) return golpe[1];
  return pulso % 1 ? 0.7 : 1;
}

function pulsar(cual, patron, pulso) {
  const golpe = patron.find((g) => pulsoDe(g) === pulso);
  const resto = patron.filter((g) => g !== golpe);
  const foco = `[data-pulso="${pulso}"]`;
  if (esBateria(cual)) {
    ponerPatron(cual, golpe === undefined ? [...resto, pulso] : resto, foco);
    return;
  }
  const fuerza = fuerzaDe(golpe, pulso);
  const siguiente = fuerza === 0 ? 1 : fuerza > SUAVE ? SUAVE : 0;
  ponerPatron(cual, siguiente ? [...resto, [pulso, siguiente]] : resto, foco);
}

function cambiarCompases(cual, patron, dos) {
  const primero = patron.filter((g) => pulsoDe(g) < PULSOS);
  const segundo = primero.map((g) => (
    Array.isArray(g) ? [g[0] + PULSOS, ...g.slice(1)] : g + PULSOS));
  if (dos) dobles.add(cual);
  else dobles.delete(cual);
  ponerPatron(cual, dos ? [...primero, ...segundo] : primero, "input");
}

// --- Dibujo ---

function boton(texto, rotulo, accion) {
  const nuevo = elemento("button", { type: "button", textContent: texto, ariaLabel: rotulo });
  nuevo.addEventListener("click", accion);
  return nuevo;
}

function dibujarCompas(cual, patron, compas) {
  const casillas = Array.from({ length: PASOS }, (_, paso) => {
    const pulso = compas * PULSOS + paso / PASOS_POR_PULSO;
    const fuerza = fuerzaDe(patron.find((g) => pulsoDe(g) === pulso), pulso);
    const estado = !fuerza ? "" : fuerza > SUAVE ? "fuerte" : "suave";
    const numero = Math.floor(paso / PASOS_POR_PULSO) + 1;
    const fraccion = paso % PASOS_POR_PULSO;
    const casilla = elemento("button", {
      type: "button", className: `golpe ${estado}`, textContent: fraccion ? "" : numero,
      ariaPressed: String(fuerza > 0),
      ariaLabel: `${rotuloDe(cual)}, compás ${compas + 1}, pulso ${numero}${FRACCIONES[fraccion]}${
        estado && !esBateria(cual) ? `, ${estado}` : ""}`,
      // Con el tabulador se llega a la primera; dentro se va con las flechas.
      tabIndex: pulso === 0 ? 0 : -1,
    });
    casilla.classList.toggle("a-tiempo", !fraccion);
    casilla.dataset.pulso = pulso;
    casilla.addEventListener("click", () => pulsar(cual, patron, pulso));
    return casilla;
  });
  return elemento("div", { className: "compas" }, ...casillas);
}

function moverFoco(evento) {
  const { ArrowUp, ArrowDown, ...lados } = {
    ArrowLeft: -1, ArrowRight: 1, ArrowUp: -PASOS, ArrowDown: PASOS };
  const varias = evento.target.matches(".nota-musical"); // con una fila por nota
  const paso = { ...lados, ...(varias && { ArrowUp, ArrowDown }) }[evento.key];
  if (!paso || !evento.target.matches(".golpe")) return;
  const casillas = [...evento.currentTarget.querySelectorAll(".golpe")];
  casillas[casillas.indexOf(evento.target) + paso]?.focus();
  evento.preventDefault();
}

function dondeSuena(cual, indice) {
  const [principal, contraste] = sonados[cual] || [];
  const partes = [principal === indice && "A", contraste === indice && pieza.contraste]
    .filter(Boolean);
  return partes.length ? ` (${partes.join(" y ")})` : "";
}

function dibujarCuales(cual, patrones, elegido) {
  const botones = patrones.map((_, i) => {
    const uno = boton(`Ritmo ${i + 1}${dondeSuena(cual, i)}`, null, () => {
      elegidos[cual] = i;
      dobles.delete(cual);
      soltarNotas();
      dibujarRitmos();
      document.querySelector(`[data-ritmo="${cual}"] .cual [aria-pressed="true"]`).focus();
    });
    uno.ariaPressed = String(i === elegido);
    return uno;
  });
  return elemento("div", { className: "cual" }, ...botones);
}

function dibujarBotones(cual, patrones, elegido, dos) {
  const patron = patrones[elegido];
  const rotulo = rotuloDe(cual);
  const doble = elemento("input", { type: "checkbox", checked: dos });
  doble.addEventListener("change", () => cambiarCompases(cual, patron, doble.checked));
  const botones = [boton("Vaciar", `Vaciar el ritmo de ${rotulo}`,
                         () => ponerPatron(cual, [], ".golpe"))];
  if (patrones.length > 1) {
    botones.push(
      // Se copia en todos, en vez de quitarlos, para no alterar el sorteo de los demás.
      boton("Usar siempre este", `Usar siempre este ritmo de ${rotulo}`,
            () => cambiarRitmo(cual, patrones.map(() => patron), ".cual button")),
      boton("Quitar ritmo", `Quitar este ritmo de ${rotulo}`, () => cambiarCuantos(
        cual, patrones.filter((_, i) => i !== elegido), Math.max(0, elegido - 1))));
  }
  if (patrones.length < RITMOS_MAXIMOS) {
    botones.push(boton("Añadir ritmo", `Añadir otro ritmo de ${rotulo}`,
                       () => cambiarCuantos(cual, [...patrones, patron], patrones.length)));
  }
  if (!original.ritmos[cual]) {
    botones.push(boton("Quitar percusión", `Quitar ${rotulo}`, () => quitarPercusion(cual)));
  }
  return elemento("div", { className: "botones" },
                  elemento("label", {}, doble, "Dos compases"), ...botones);
}

function avisosDe(cual, patrones, elegido, dos) {
  const patron = patrones[elegido];
  const quienes = (cual in actual.voces ? actual.voces : actual.percusion)[cual];
  const sueltos = patron.filter((g) => pulsoDe(g) * PASOS_POR_PULSO % 1).length;
  return [
    !quienes.length && "Calla, porque ningún instrumento toca esta voz.",
    sonados[cual] && !sonados[cual].includes(elegido) && "Este ritmo no suena con esta semilla.",
    dos && !patron.some((g) => pulsoDe(g) >= PULSOS)
      && "Con el segundo compás vacío, se repite el primero.",
    sueltos && `Tiene ${sueltos} golpes entre casillas, que se conservan.`,
  ].filter(Boolean).join(" ");
}

function dibujarSinRitmo(cual) {
  const fila = elemento("div", { className: "ritmo" }, elemento("div", { className: "cabeza" },
    elemento("b", { textContent: rotuloDe(cual) }),
    boton("Añadir ritmo", `Añadir un ritmo de ${rotuloDe(cual)}`, () => {
      cambiarCuantos(cual, [[]], 0);
      dibujarVoces();
      dibujarInstrumentos();
    })));
  fila.dataset.ritmo = cual;
  return fila;
}

function dibujarRitmo(cual) {
  const patrones = actual.ritmos[cual];
  if (!patrones.length) return dibujarSinRitmo(cual);
  const elegido = Math.min(elegidos[cual] ?? 0, patrones.length - 1);
  elegidos[cual] = elegido;
  const patron = patrones[elegido];
  const dos = dobles.has(cual) || patron.some((g) => pulsoDe(g) >= PULSOS);
  const avisos = avisosDe(cual, patrones, elegido, dos);
  const dibujar = esMelodico(cual) ? dibujarNotas : dibujarCompas;
  const rejilla = elemento("div", { className: "rejilla" }, dibujar(cual, patron, 0));
  if (dos) rejilla.append(dibujar(cual, patron, 1));
  rejilla.addEventListener("keydown", moverFoco);
  const fila = elemento("div", { className: "ritmo" },
    elemento("div", { className: "cabeza" }, elemento("b", { textContent: rotuloDe(cual) }),
             dibujarCuales(cual, patrones, elegido)),
    rejilla, ...dibujarDuracion(cual, patron, dos), dibujarBotones(cual, patrones, elegido, dos));
  if (avisos) fila.append(elemento("p", { className: "nota", textContent: avisos }));
  fila.dataset.ritmo = cual;
  return fila;
}

function dibujarRitmos() {
  const cuales = Object.keys(actual.ritmos);
  $("notas").replaceChildren(...cuales.filter(esMelodico).map(dibujarRitmo));
  $("ritmos").replaceChildren(...cuales.filter((c) => !esMelodico(c)).map(dibujarRitmo));
  const libres = Object.keys(actual.percusiones).filter((p) => !actual.ritmos[p]).sort();
  $("nueva-percusion").replaceChildren(new Option("Elegir…", ""),
                                       ...libres.map((p) => new Option(rotuloDe(p), p)));
}

// --- Percusión nueva ---

function redibujarPercusion() {
  dibujarVoces();
  dibujarRitmos();
  dibujarInstrumentos();
  avisarCambios();
}

function anadirPercusion(cual) {
  const { instrumento, frecuencia } = actual.percusiones[cual];
  actual.instrumentos[instrumento] ||= { ...actual.prestados[instrumento] };
  actual.percusion[cual] = [instrumento];
  actual.frecuencias[cual] = frecuencia;
  actual.ritmos[cual] = [[]];
  redibujarPercusion();
  document.querySelector(`[data-ritmo="${cual}"] .golpe`).focus();
}

function quitarPercusion(cual) {
  const { instrumento } = actual.percusiones[cual];
  for (const tabla of ["percusion", "frecuencias", "ritmos"]) delete actual[tabla][cual];
  delete elegidos[cual];
  dobles.delete(cual);
  // El que vino con la pieza se va con ella, si nadie más lo usa.
  if (!original.instrumentos[instrumento] && !quienesUsan().has(instrumento)) {
    delete actual.instrumentos[instrumento];
  }
  redibujarPercusion();
  $("nueva-percusion").focus();
}

$("nueva-percusion").addEventListener("change", (evento) => {
  if (evento.target.value) anadirPercusion(evento.target.value);
});
