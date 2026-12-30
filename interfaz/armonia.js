"use strict";

// Progresiones, y notas de los acordes, el bajo y el arpegio. Usa ritmos.js y editor.js.

const PASO = "aproximacion"; // en el bajo, la nota que lleva al acorde siguiente
const DURACION_MAXIMA = PULSOS;
const DURACION_NUEVA = 0.5;
const PROGRESIONES_MAXIMAS = 12;
const DE_MUESTRA = { // para los modos que se añadan
  mayor: ["I V vi IV", "I IV V IV"],
  menor: ["i VI III VII", "i iv VI v"],
  dorico: ["i7 IV7 i7 IV7", "i7 VIImaj7 IV7 i7"],
  eolico: ["i7 VImaj7 i7 VImaj7", "i7 iv7 VII7 IIImaj7"],
};

const DE_DOCE = [[0, 0, 0, 0, 3, 3, 0, 0, 4, 3, 0, 4], [0, 3, 0, 0, 3, 3, 0, 0, 4, 3, 0, 4]];
const COMPASES_POR_FRASE = 4;

const esMelodico = (cual) => ["acordes", "bajo", "arpegio"].includes(cual);
const elegidas = {}; // pulso de la nota elegida de cada voz, para cambiar su duración

function soltarNotas() {
  for (const cual of Object.keys(elegidas)) delete elegidas[cual];
}

// --- Notas ---

// Los acordes son [pulso, duración]; el bajo, [pulso, duración, nota]; el arpegio, [pulso, nota].
const notaDe = (cual, golpe) => ({ acordes: 1, bajo: golpe[2], arpegio: golpe[1] })[cual];
const duracionDe = (cual, golpe) => (cual === "arpegio" ? 1 / PASOS_POR_PULSO : golpe[1]);

/** Las notas de la rejilla, de aguda a grave, con su rótulo. */
function filasDe(cual, patron) {
  if (cual === "acordes") return [[1, "Acorde"]];
  if (cual === "arpegio") {
    return Array.from({ length: original.notas_acorde }, (_, i) => original.notas_acorde - i)
      .map((nota) => [nota, `Nota ${nota}`]);
  }
  const usadas = patron.map((g) => g[2]).filter((nota) => nota !== PASO);
  const notas = [...new Set([1, 2, 3, 4, 5, 6, 7, 8, ...usadas])].sort((a, b) => b - a);
  return [...notas.map((nota) => [nota, nota === 1 ? "Raíz" : `${nota}.ª`]), [PASO, "Paso"]];
}

/** Lo que puede durar una nota sin pisar la siguiente. */
function hueco(patron, pulso) {
  const siguiente = patron.map(pulsoDe).find((otro) => otro > pulso);
  return Math.min(DURACION_MAXIMA, (siguiente ?? pulso + DURACION_MAXIMA) - pulso);
}

function ponerNota(cual, patron, pulso, nota) {
  const anterior = patron.find((g) => pulsoDe(g) === pulso);
  const duracion = Math.min(anterior ? anterior[1] : DURACION_NUEVA, hueco(patron, pulso));
  const resto = patron.filter((g) => g !== anterior).map(([inicio, dura, ...demas]) => (
    // La que sonaba en ese momento se corta.
    [inicio, inicio < pulso && inicio + dura > pulso ? pulso - inicio : dura, ...demas]));
  elegidas[cual] = pulso;
  return [...resto, cual === "bajo" ? [pulso, duracion, nota] : [pulso, duracion]];
}

function pulsarNota(cual, patron, pulso, nota) {
  const golpe = patron.find((g) => pulsoDe(g) === pulso && notaDe(cual, g) === nota);
  let nuevo = patron;
  if (golpe && (cual === "arpegio" || elegidas[cual] === pulso)) {
    nuevo = patron.filter((g) => g !== golpe);
    delete elegidas[cual];
  } else if (golpe) {
    elegidas[cual] = pulso;
  } else {
    nuevo = cual === "arpegio" ? [...patron, [pulso, nota]] : ponerNota(cual, patron, pulso, nota);
  }
  ponerPatron(cual, nuevo, `[data-pulso="${pulso}"][data-nota="${nota}"]`);
}

function dibujarCasilla(cual, patron, compas, paso, [nota, rotulo], primera) {
  const pulso = compas * PULSOS + paso / PASOS_POR_PULSO;
  const golpe = patron.find((g) => notaDe(cual, g) === nota
    && pulsoDe(g) <= pulso && pulsoDe(g) + duracionDe(cual, g) > pulso + 0.01);
  const empieza = golpe && pulsoDe(golpe) === pulso;
  const numero = Math.floor(paso / PASOS_POR_PULSO) + 1;
  const fraccion = paso % PASOS_POR_PULSO;
  const casilla = elemento("button", {
    type: "button", className: "golpe nota-musical", textContent: fraccion ? "" : numero,
    ariaPressed: String(Boolean(empieza)), tabIndex: primera ? 0 : -1,
    ariaLabel: `${rotuloDe(cual)}, ${rotulo}, compás ${compas + 1}, pulso ${numero}${
      FRACCIONES[fraccion]}${golpe && !empieza ? ", sigue sonando" : ""}`,
  });
  casilla.classList.toggle("a-tiempo", !fraccion);
  casilla.classList.toggle("fuerte", Boolean(empieza));
  casilla.classList.toggle("sigue", Boolean(golpe && !empieza));
  casilla.classList.toggle("elegida", Boolean(empieza) && elegidas[cual] === pulso);
  casilla.dataset.pulso = pulso;
  casilla.dataset.nota = nota;
  casilla.addEventListener("click", () => pulsarNota(cual, patron, pulso, nota));
  return casilla;
}

function dibujarNotas(cual, patron, compas) {
  const filas = filasDe(cual, patron);
  return elemento("div", { className: "pentagrama" }, ...filas.flatMap((fila, i) => [
    elemento("span", { textContent: fila[1] }),
    ...Array.from({ length: PASOS }, (_, paso) => dibujarCasilla(
      cual, patron, compas, paso, fila, !compas && !i && !paso)),
  ]));
}

/** El control de la nota elegida, en una lista vacía si no hay. */
function dibujarDuracion(cual, patron, dos) {
  const golpe = patron.find((g) => pulsoDe(g) === elegidas[cual]);
  if (!esMelodico(cual) || !golpe) return [];
  const maxima = Math.max(golpe[1], hueco(patron, golpe[0]));
  const control = deslizador(["duracion", "Duración de la nota (pulsos)", 0.05, maxima, 0.05],
    golpe[1], golpe[1], (_, duracion) => {
      const ahora = patron.map((g) => (g === golpe ? [g[0], duracion, ...g.slice(2)] : g));
      actual.ritmos[cual] = actual.ritmos[cual].with(elegidos[cual], ahora);
      // Mientras se arrastra solo se redibujan las notas; el control debe seguir ahí.
      const rejilla = document.querySelector(`[data-ritmo="${cual}"] .rejilla`);
      rejilla.replaceChildren(dibujarNotas(cual, ahora, 0),
                              ...(dos ? [dibujarNotas(cual, ahora, 1)] : []));
    });
  const entrada = control.querySelector("input");
  entrada.max = maxima; // no la del deslizador, que la redondea al valor
  entrada.addEventListener("change", () => (
    cambiarRitmo(cual, actual.ritmos[cual], ".ajuste input")));
  return [control];
}

// --- Progresiones ---

const NUMERALES = ["i", "ii", "iii", "iv", "v", "vi", "vii"];
const gradoDe = (acorde) => NUMERALES.indexOf(acorde.match(/^[iv]*/i)[0].toLowerCase());

function cambiarProgresiones(modo, progresiones, foco) {
  actual.progresiones[modo] = progresiones;
  dibujarProgresiones();
  avisarCambios();
  document.querySelector(`[data-modo="${modo}"] ${foco}`)?.focus();
}

/** En qué partes de la pieza del reproductor suena. */
function partesCon(modo, acordes) {
  if (pieza?.eleccion.estilo !== original.nombre || pieza.modo !== modo) return "";
  const grados = acordes.map(gradoDe);
  const partes = Object.keys(pieza.acordes).filter((p) => iguales(pieza.acordes[p], grados));
  return partes.length ? `Suena en ${partes.join(" y ")}` : "";
}

function dibujarProgresion(modo, texto, indice) {
  const progresiones = actual.progresiones[modo];
  const acordes = texto.split(/\s+/).filter(Boolean);
  const listas = acordes.map((acorde, compas) => {
    const lista = elemento("select", {
      ariaLabel: `Modo ${modo}, progresión ${indice + 1}, compás ${compas + 1}`,
    // El acorde puesto se muestra como está escrito en el estilo.
    }, ...original.romanos[modo].map((r, i) => new Option(i === gradoDe(acorde) ? acorde : r, i)));
    lista.value = gradoDe(acorde);
    lista.dataset.acorde = `${indice}.${compas}`;
    lista.addEventListener("change", () => cambiarProgresiones(
      modo, progresiones.with(
        indice, acordes.with(compas, original.romanos[modo][lista.value]).join(" ")),
      `[data-acorde="${indice}.${compas}"]`));
    return lista;
  });
  // Una vuelta de blues se escribe en tres líneas de cuatro compases.
  const frases = listas.flatMap((lista, i) => (
    i && i % COMPASES_POR_FRASE === 0 ? [elemento("i", { ariaHidden: "true" }), lista] : [lista]));
  const fila = elemento("div", { className: "progresion" }, ...frases);
  if (progresiones.length > 2) {
    fila.append(boton("Quitar", `Quitar la progresión ${indice + 1} del modo ${modo}`,
      () => cambiarProgresiones(modo, progresiones.filter((_, i) => i !== indice), "select")));
  }
  fila.append(elemento("span", { textContent: partesCon(modo, acordes) }));
  return fila;
}

function dibujarModo(modo) {
  const progresiones = actual.progresiones[modo];
  const caja = elemento("div", { className: "modo" },
    elemento("b", { textContent: `Modo ${modo}` }),
    ...progresiones.map((texto, i) => dibujarProgresion(modo, texto, i)));
  if (progresiones.length < PROGRESIONES_MAXIMAS) {
    caja.append(boton("Añadir progresión", `Añadir progresión al modo ${modo}`,
      () => cambiarProgresiones(modo, [...progresiones, progresiones.at(-1)],
                                `[data-acorde="${progresiones.length}.0"]`)));
  }
  if (!original.progresiones[modo]) {
    caja.append(boton("Quitar modo", `Quitar el modo ${modo}`, () => {
      delete actual.progresiones[modo];
      dibujarProgresiones();
      avisarCambios();
      $("nuevo-modo").focus();
    }));
  }
  caja.dataset.modo = modo;
  return caja;
}

function dibujarProgresiones() {
  if (!original) return;
  $("progresiones").replaceChildren(...Object.keys(actual.progresiones).map(dibujarModo));
  const libres = Object.keys(original.romanos).filter((modo) => !actual.progresiones[modo]);
  $("nuevo-modo").replaceChildren(new Option("Elegir…", ""),
                                  ...libres.map((modo) => new Option(modo, modo)));
  $("caja-modo").hidden = !libres.length;
}

$("nuevo-modo").addEventListener("change", (evento) => {
  const modo = evento.target.value;
  if (!modo) return;
  const doce = Object.values(original.progresiones)[0][0].split(/\s+/).length > COMPASES_POR_FRASE;
  const muestra = doce ? DE_DOCE.map((p) => p.map((g) => original.romanos[modo][g]).join(" "))
    : DE_MUESTRA[modo];
  cambiarProgresiones(modo, muestra, "select");
});
