"use strict";

// Editor de estilos. Usa las utilidades de pagina.js, que se carga antes.

const VOCES = {
  melodia: "Melodía", contraste: "Melodía en la B", solo: "Solos", respuesta: "Respuesta",
  acordes: "Acordes", arpegio: "Arpegio", coro: "Coro", bajo: "Bajo", bombo: "Bombo",
  caja: "Caja", platillo: "Platillo", remate: "Plato de remate",
};
const MUSICA = [
  ["tempo_minimo", "Tempo mínimo", 40, 220, 1],
  ["tempo_maximo", "Tempo máximo", 40, 220, 1],
  ["swing", "Swing (0,5 es recto)", 0.5, 0.75, 0.01],
  ["prob_silencio", "Silencios en la melodía", 0, 0.8, 0.01],
  ["subida", "Semitonos que sube al final", 0, 6, 1],
];
const VOLUMEN = ["volumen", "Volumen", 0, 1.5, 0.01];
const AJUSTES = [
  ["paneo", "Izquierda o derecha", -1, 1, 0.05],
  ["distorsion", "Distorsión", 0, 1, 0.01],
  ["reverberacion", "Reverberación", 0, 1, 0.01],
  ["catedral", "Eco de catedral", 0, 1, 0.01],
  ["tremolo", "Trémolo", 0, 1, 0.01],
  ["bombeo", "Se aparta con el bombo", 0, 1, 0.01],
  ["ataque", "Ataque (s)", 0, 2, 0.001],
  ["decaimiento", "Decaimiento (s)", 0, 2, 0.01],
  ["sostenido", "Sostenido", 0, 1, 0.01],
  ["relajacion", "Relajación (s)", 0, 3, 0.01],
];

let original = null; // el estilo abierto, como está guardado
let actual = null; // el mismo, con los cambios
const desplegados = new Set(); // instrumentos con los ajustes a la vista

// --- Cambios ---

const iguales = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function distintos(antes, ahora) {
  return Object.fromEntries(Object.entries(ahora).filter(([c, v]) => !iguales(v, antes[c])));
}

function calcularCambios() {
  const cambios = {};
  for (const tabla of ["musica", "voces", "percusion", "ritmos", "progresiones",
    "frecuencias"]) {
    const nuevos = distintos(original[tabla], actual[tabla]);
    if (Object.keys(nuevos).length) cambios[tabla] = nuevos;
  }
  const instrumentos = {};
  for (const [nombre, ajustes] of Object.entries(actual.instrumentos)) {
    const nuevos = distintos(original.instrumentos[nombre] || {}, ajustes);
    if (Object.keys(nuevos).length) instrumentos[nombre] = nuevos;
  }
  if (Object.keys(instrumentos).length) cambios.instrumentos = instrumentos;
  return cambios;
}

const hayCambios = () => Boolean(original) && Object.keys(calcularCambios()).length > 0;
const cambiosPendientes = () => (hayCambios() ? { cambios: calcularCambios() } : {});

/** Cierra el editor; si hay cambios, pregunta antes. Devuelve si se ha cerrado. */
function soltarCambios() {
  if (hayCambios() && !confirm(`¿Perder los cambios sin guardar de ${original.nombre}?`)) {
    return false;
  }
  original = actual = null;
  $("editor").hidden = true;
  $("modificar").hidden = false;
  return true;
}

// --- Dibujo ---

const sinRitmo = (voz) => voz === "arpegio" && !actual.ritmos.arpegio.length;

const conComa = (numero) => numero.toLocaleString("es", { maximumFractionDigits: 3 });

function deslizador([campo, rotulo, minimo, maximo, paso], valor, inicial, cambiar) {
  const salida = elemento("output", { textContent: conComa(valor) });
  const control = elemento("input", {
    type: "range", min: minimo, max: Math.max(maximo, valor), step: paso,
  });
  control.value = valor;
  const caja = elemento("label", { className: "ajuste" }, elemento("span", { textContent: rotulo }),
                        salida, control);
  const marcar = (numero) => caja.classList.toggle("cambiado", numero !== inicial);
  marcar(valor);
  control.addEventListener("input", () => {
    const numero = Number(control.value);
    salida.textContent = conComa(numero);
    marcar(numero);
    cambiar(campo, numero);
    avisarCambios();
  });
  return caja;
}

function dibujarMusica() {
  const plana = ({ tempo, ...resto }) => (
    { ...resto, tempo_minimo: tempo[0], tempo_maximo: tempo[1] });
  const antes = plana(original.musica);
  const ahora = plana(actual.musica);
  $("musica").replaceChildren(...MUSICA.map((ajuste) => deslizador(
    ajuste, ahora[ajuste[0]], antes[ajuste[0]], (campo, valor) => {
      const { tempo } = actual.musica;
      if (campo === "tempo_minimo") actual.musica.tempo = [valor, tempo[1]];
      else if (campo === "tempo_maximo") actual.musica.tempo = [tempo[0], valor];
      else actual.musica[campo] = valor;
    })));
}

function dibujarVoz(tabla, voz) {
  const rotulo = tabla === "voces" ? VOCES[voz] || voz : voz.replaceAll("_", " ");
  const quienes = elemento("div", { className: "quienes" });
  const nombres = actual[tabla][voz];
  const cambiar = (nuevos) => {
    actual[tabla][voz] = nuevos;
    dibujarVoces();
    dibujarRitmos();
    dibujarInstrumentos();
    avisarCambios();
    // Al redibujar se pierde el foco: se devuelve a la misma voz.
    document.querySelector(`[data-voz="${tabla}.${voz}"] select`)?.focus();
  };
  for (const nombre of nombres) {
    const quitar = elemento("button", {
      type: "button", textContent: nombre, ariaLabel: `Quitar ${nombre} de ${rotulo}`,
    });
    quitar.addEventListener("click", () => cambiar(nombres.filter((n) => n !== nombre)));
    quienes.append(quitar);
  }
  const libres = Object.keys(actual.instrumentos).filter((n) => !nombres.includes(n)).sort();
  const anadir = elemento("select", { ariaLabel: `Añadir instrumento a ${rotulo}` },
                          new Option(nombres.length ? "Añadir otro…" : "Elegir…", ""),
                          ...libres.map((n) => new Option(n, n)));
  anadir.addEventListener("change", () => cambiar([...nombres, anadir.value]));
  quienes.append(anadir);
  if (tabla === "voces" && sinRitmo(voz)) {
    quienes.replaceChildren(elemento("p", {
      className: "nota", textContent: "Sin ritmos de arpegio; puedes añadirlos más abajo.",
    }));
  } else if (!nombres.length) {
    const nota = ["contraste", "solo"].includes(voz) ? "La toca otra voz de la melodía" : "Calla";
    quienes.append(elemento("p", { className: "nota", textContent: nota }));
  }
  const fila = elemento("div", { className: "voz" }, elemento("b", { textContent: rotulo }),
                        quienes);
  fila.dataset.voz = `${tabla}.${voz}`;
  return fila;
}

function dibujarVoces() {
  $("voces").replaceChildren(
    ...Object.keys(VOCES).map((voz) => dibujarVoz("voces", voz)),
    ...Object.keys(actual.percusion).map((pieza) => dibujarVoz("percusion", pieza)));
}

function quienesUsan() {
  const usos = new Map();
  for (const tabla of ["voces", "percusion"]) {
    for (const [voz, nombres] of Object.entries(actual[tabla])) {
      if (tabla === "voces" && sinRitmo(voz)) continue;
      for (const nombre of nombres) {
        const entero = VOCES[voz] || voz.replaceAll("_", " ");
        const rotulo = entero[0].toLowerCase() + entero.slice(1);
        usos.set(nombre, [...(usos.get(nombre) || []), rotulo]);
      }
    }
  }
  return usos;
}

function duplicar(nombre) {
  const raiz = nombre.replace(/_\d+$/, "").slice(0, 36);
  let numero = 2;
  while (`${raiz}_${numero}` in actual.instrumentos) numero += 1;
  const copia = `${raiz}_${numero}`;
  // La base completa lo que el editor no muestra; si es otra copia, se usa la suya.
  const base = original.instrumentos[nombre] ? nombre : actual.instrumentos[nombre].base;
  actual.instrumentos[copia] = { ...actual.instrumentos[nombre], base };
  desplegados.add(copia);
  dibujarVoces();
  dibujarInstrumentos();
  avisarCambios();
  $("aviso-editor").textContent = `Creado ${copia}. Añádelo a la voz que quieras.`;
}

function dibujarInstrumento(nombre, usos) {
  const ahora = actual.instrumentos[nombre];
  const antes = original.instrumentos[nombre] || original.instrumentos[ahora.base]
    || original.prestados[nombre] || { ...ahora };
  const control = (ajuste) => deslizador(
    ajuste, ahora[ajuste[0]] ?? 0, antes[ajuste[0]] ?? 0, (campo, valor) => {
      if (valor === 0 && antes[campo] === undefined && !ahora.base) delete ahora[campo];
      else ahora[campo] = valor;
    });
  const sonido = elemento("select", {}, ...[...new Set([...original.ondas, ahora.onda])]
    .map((o) => new Option(o, o)));
  sonido.value = ahora.onda;
  sonido.addEventListener("change", () => { ahora.onda = sonido.value; avisarCambios(); });
  const copiar = elemento("button", {
    type: "button", textContent: "Duplicar", ariaLabel: `Duplicar ${nombre}`,
  });
  copiar.addEventListener("click", () => duplicar(nombre));
  const mas = elemento("details", { open: desplegados.has(nombre) },
    elemento("summary", { textContent: "Más ajustes" }),
    elemento("div", { className: "ajustes" },
      elemento("label", { className: "ajuste" }, elemento("span", { textContent: "Sonido" }),
               sonido),
      ...AJUSTES.map(control)),
    copiar);
  mas.addEventListener("toggle", () => {
    if (mas.open) desplegados.add(nombre);
    else desplegados.delete(nombre);
  });
  const toca = usos.length ? `Toca: ${usos.join(", ")}` : "No lo usa ninguna voz";
  return elemento("div", { className: "instrumento" },
    elemento("div", { className: "cabeza" },
      elemento("div", {}, elemento("b", { textContent: nombre }),
               elemento("p", { className: "nota", textContent: toca })),
      control(VOLUMEN)),
    mas);
}

function dibujarInstrumentos() {
  const usos = quienesUsan();
  const copias = Object.keys(actual.instrumentos).filter((n) => !original.instrumentos[n]);
  const nombres = [...new Set([...usos.keys(), ...copias])];
  $("instrumentos").replaceChildren(
    ...nombres.map((nombre) => dibujarInstrumento(nombre, usos.get(nombre) || [])));
}

function avisarError(error) {
  $("aviso-editor").classList.toggle("fallo", Boolean(error));
  if (error) $("aviso-editor").textContent = error.message;
}

function avisarCambios() {
  const si = hayCambios();
  avisarError(null);
  $("deshacer").disabled = !si;
  $("aviso-editor").textContent = si ? "Hay cambios sin guardar." : "";
}

function dibujarEditor() {
  dibujarMusica();
  dibujarVoces();
  dibujarProgresiones();
  dibujarRitmos();
  dibujarInstrumentos();
  avisarCambios();
}

// --- Abrir y guardar ---

function proponerNombre({ nombre, propio }) {
  if (propio) return nombre;
  const usados = estilos.map((e) => e.nombre);
  const raiz = `${nombre.slice(0, 32)}-mod`;
  let propuesto = raiz;
  for (let n = 2; usados.includes(propuesto); n += 1) propuesto = `${raiz}-${n}`;
  return propuesto;
}

function limpiarNombre(texto) {
  return texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

async function abrirEditor(nombre) {
  original = await (await pedir(`/estilos/${encodeURIComponent(nombre)}`)).json();
  actual = structuredClone(original);
  desplegados.clear();
  olvidarRitmos();
  marcarRitmos();
  $("titulo-editor").textContent = `Modificar ${nombre}`;
  $("nombre-estilo").value = proponerNombre(original);
  dibujarEditor();
  $("editor").hidden = false;
  $("modificar").hidden = true;
}

async function guardarEstilo() {
  const nombre = limpiarNombre($("nombre-estilo").value);
  $("nombre-estilo").value = nombre;
  if (!nombre) {
    $("nombre-estilo").focus();
    throw new Error("Escribe un nombre para el estilo.");
  }
  const existe = estilos.find((e) => e.nombre === nombre);
  const reemplazar = Boolean(existe?.propio);
  if (reemplazar && !confirm(`¿Reemplazar ${nombre}? Sus piezas favoritas sonarán distinto.`)) {
    return;
  }
  const datos = { estilo: original.nombre, cambios: calcularCambios(), nombre, reemplazar };
  const guardado = await (await pedir("/estilos", datos)).json();
  original = null; // ya no hay nada sin guardar
  prepararEstilos(guardado.estilos, guardado.nombre);
  ajustarFormulario();
  await abrirEditor(guardado.nombre);
  $("aviso-editor").textContent =
    `Guardado en estilos/propios/${guardado.nombre}.toml. Pulsa «Probar» para oírlo.`;
}

$("modificar").addEventListener("click", () => intentar(async () => {
  await abrirEditor(elegido("estilo"));
  $("editor").scrollIntoView({ block: "start" });
  $("titulo-editor").focus({ preventScroll: true });
}));
$("cerrar-editor").addEventListener("click", () => {
  if (soltarCambios()) $("modificar").focus();
});
$("deshacer").addEventListener("click", () => {
  actual = structuredClone(original);
  olvidarRitmos();
  marcarRitmos();
  dibujarEditor();
});
$("probar").addEventListener("click", () => intentar(async () => {
  await crear(leerFormulario(), $("aviso-editor"));
  avisarCambios();
}, avisarError));
$("guardar-estilo").addEventListener("submit", (evento) => {
  evento.preventDefault();
  intentar(guardarEstilo, avisarError);
});
// Al elegir otro estilo se cierra el editor, o se vuelve al que se estaba modificando.
$("formulario").addEventListener("change", (evento) => {
  if (evento.target.name !== "estilo" || !original || soltarCambios()) return;
  document.querySelector(`input[name="estilo"][value="${CSS.escape(original.nombre)}"]`)
    .checked = true;
  ajustarFormulario();
});
addEventListener("beforeunload", (evento) => { if (hayCambios()) evento.preventDefault(); });
