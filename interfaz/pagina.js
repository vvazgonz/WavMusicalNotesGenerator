"use strict";

const $ = (id) => document.getElementById(id);
const audio = $("audio");
let estilos = [];
let favoritas = [];
let semillaMaxima = 0;
let pieza = null; // la que está en el reproductor
let ocupada = false;

// --- Utilidades ---

function minutos(segundos) {
  const total = Math.floor(segundos);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function elemento(etiqueta, propiedades = {}, ...hijos) {
  const nuevo = Object.assign(document.createElement(etiqueta), propiedades);
  nuevo.append(...hijos);
  return nuevo;
}

async function pedir(ruta, datos) {
  const opciones = datos && {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos),
  };
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new Error("No hay conexión con el programa. ¿Sigue abierto en la terminal?");
  }
  if (!respuesta.ok) {
    const { error } = await respuesta.json().catch(() => ({}));
    throw new Error(error || "El programa no ha podido responder.");
  }
  return respuesta;
}

function mostrarError(error) {
  $("error").textContent = error ? error.message : "";
  $("error").hidden = !error;
  if (error) $("error").scrollIntoView({ block: "nearest" });
}

async function intentar(accion, mostrar = mostrarError) {
  mostrar(null);
  try {
    await accion();
  } catch (error) {
    mostrar(error);
  }
}

// --- Formulario ---

const elegido = (nombre) => document.querySelector(`input[name="${nombre}"]:checked`)?.value;

function rellenar(lista, valores, elegida) {
  lista.replaceChildren(new Option("Al azar", ""), ...valores.map((v) => new Option(v, v)));
  lista.value = valores.includes(elegida) ? elegida : "";
}

function ajustarFormulario() {
  const estilo = estilos.find((e) => e.nombre === elegido("estilo"));
  const duracion = elegido("duracion");
  $("descripcion").textContent = estilo.descripcion;
  rellenar($("modo"), estilo.modos, $("modo").value);
  rellenar($("intro"), estilo.intros, $("intro").value);
  $("a-medida").hidden = duracion !== "tiempo";
  $("intro").disabled = duracion === "corta" || !estilo.intros.length;
  $("intro").options[0].text = $("intro").disabled ? "Sin intro" : "Al azar";
  $("tiempo-elegido").textContent = minutos($("segundos").value);
}

function leerFormulario() {
  const duracion = elegido("duracion");
  const texto = $("semilla").value.trim();
  if (texto && (!/^\d+$/.test(texto) || Number(texto) > semillaMaxima)) {
    $("semilla").focus();
    throw new Error("La semilla debe ser un número entero, sin signos ni letras.");
  }
  const eleccion = {
    estilo: elegido("estilo"),
    modo: $("modo").value || null,
    intro: $("intro").disabled ? null : $("intro").value || null,
    duracion: duracion === "tiempo" ? Number($("segundos").value) : duracion,
    semilla: texto ? Number(texto) : null,
  };
  return { ...eleccion, forma: formaQueSuena(eleccion), ...cambiosPendientes() };
}

// Mientras no cambien el estilo, el modo ni la semilla, se conserva la forma de la pieza: así
// una favorita antigua, o un estilo que se está editando, no pasa a tener otra.
function formaQueSuena(eleccion) {
  const misma = pieza && eleccion.duracion !== "corta"
    && ["estilo", "modo", "semilla"].every((c) => eleccion[c] === pieza.eleccion[c]);
  return misma ? pieza.eleccion.forma : null;
}

function ponerFormulario(eleccion) {
  document.querySelector(`input[name="estilo"][value="${CSS.escape(eleccion.estilo)}"]`)
    .checked = true;
  const aMedida = typeof eleccion.duracion === "number";
  document.querySelector(
    `input[name="duracion"][value="${aMedida ? "tiempo" : eleccion.duracion}"]`).checked = true;
  if (aMedida) $("segundos").value = eleccion.duracion;
  ajustarFormulario();
  $("modo").value = eleccion.modo || "";
  $("intro").value = eleccion.intro || "";
  $("semilla").value = eleccion.semilla;
}

// --- Crear ---

function ocupar(si) {
  ocupada = si;
  for (const boton of document.querySelectorAll("#azar, #crear, .volver")) boton.disabled = si;
}

async function crear(eleccion, aviso = $("estado")) {
  if (ocupada) return;
  ocupar(true);
  if (aviso === $("estado")) $("pieza").scrollIntoView({ block: "nearest" });
  audio.pause();
  const inicio = Date.now();
  const avisar = () => {
    const segundos = Math.floor((Date.now() - inicio) / 1000);
    aviso.textContent = `Creando ${eleccion.estilo}… ${segundos ? `${segundos} s` : ""}`;
  };
  avisar();
  const reloj = setInterval(avisar, 1000);
  let final = "";
  try {
    const nueva = await (await pedir("/piezas", eleccion)).json();
    const sonido = await (await pedir(`/piezas/${nueva.id}.wav`)).blob();
    if (audio.src) URL.revokeObjectURL(audio.src);
    audio.src = URL.createObjectURL(sonido);
    pieza = nueva;
    $("semilla").value = nueva.eleccion.semilla;
    final = nueva.aviso;
    mostrarPieza();
    marcarRitmos();
    dibujarProgresiones();
    // El navegador puede no dejar que suene sola; queda el botón.
    await audio.play().catch(() => {});
  } finally {
    clearInterval(reloj);
    aviso.textContent = final;
    ocupar(false);
  }
}

// --- Reproductor ---

let tintas = []; // color de cada sección y, al final, el del cierre y el del cursor

// El lienzo no entiende las variables de CSS, así que se leen ya resueltas de los rótulos.
function leerTintas() {
  tintas = [...$("secciones").children].map((r) => getComputedStyle(r).borderTopColor);
  tintas.push(getComputedStyle($("secciones")).color, getComputedStyle(document.body).color);
}

function mostrarPieza() {
  const { eleccion, tonalidad, intro, arreglo, segundos, secciones, modificada } = pieza;
  $("vacia").hidden = true;
  $("reproductor").hidden = false;
  $("sonar-editor").hidden = false;
  $("nombre").textContent = `${eleccion.estilo}, semilla ${eleccion.semilla}`;
  $("detalles").textContent = [modificada && "con cambios sin guardar", tonalidad,
    eleccion.forma && `forma ${eleccion.forma}`, intro && `intro ${intro}`,
    arreglo && `arreglo ${arreglo}`].filter(Boolean).join(", ");
  $("onda").setAttribute("aria-valuemax", Math.round(segundos));
  $("secciones").replaceChildren(...secciones.map(({ nombre, inicio, fin }) => {
    const rotulo = elemento("span", { textContent: nombre });
    rotulo.dataset.seccion = nombre;
    rotulo.style.left = `${(100 * inicio) / segundos}%`;
    rotulo.style.width = `${(100 * (fin - inicio)) / segundos}%`;
    return rotulo;
  }));
  marcarFavorita();
  leerTintas();
  dibujar();
}

function dibujar() {
  if (!pieza) return;
  const lienzo = $("onda").querySelector("canvas");
  const { width, height } = lienzo.getBoundingClientRect();
  const escala = devicePixelRatio || 1;
  lienzo.width = width * escala;
  lienzo.height = height * escala;
  const pincel = lienzo.getContext("2d");
  pincel.scale(escala, escala);
  const { picos, secciones, segundos } = pieza;
  const columnas = Math.min(picos.length, Math.floor(width / 3));
  const avance = audio.currentTime / segundos;
  for (let i = 0; i < columnas; i++) {
    const tramo = picos.slice(Math.floor((i * picos.length) / columnas),
                              Math.floor(((i + 1) * picos.length) / columnas));
    const alto = Math.max(2, Math.max(...tramo) * height);
    const momento = ((i + 0.5) / columnas) * segundos;
    const cual = secciones.findIndex((s) => momento >= s.inicio && momento < s.fin);
    pincel.fillStyle = tintas[cual < 0 ? secciones.length : cual];
    pincel.globalAlpha = i / columnas <= avance ? 1 : 0.4;
    pincel.fillRect((i * width) / columnas, (height - alto) / 2, width / columnas - 1, alto);
  }
  pincel.globalAlpha = 1;
  pincel.fillStyle = tintas.at(-1);
  pincel.fillRect(Math.min(width - 2, avance * width), 0, 2, height);

  $("reloj").textContent = `${minutos(audio.currentTime)} / ${minutos(segundos)}`;
  const actual = secciones.findIndex(
    (s) => audio.currentTime >= s.inicio && audio.currentTime < s.fin);
  [...$("secciones").children].forEach((r, i) => r.classList.toggle("actual", i === actual));
  $("onda").setAttribute("aria-valuenow", Math.round(audio.currentTime));
  $("onda").setAttribute("aria-valuetext",
    `${minutos(audio.currentTime)}, ${secciones[actual]?.nombre || "cierre"}`);
}

function animar() {
  dibujar();
  if (!audio.paused) requestAnimationFrame(animar);
}

function irA(segundos) {
  if (!pieza) return;
  audio.currentTime = Math.min(Math.max(0, segundos), pieza.segundos);
  dibujar();
}

function irAlPuntero(evento) {
  const { left, width } = $("onda").getBoundingClientRect();
  irA(((evento.clientX - left) / width) * pieza.segundos);
}

const alternar = () => (audio.paused ? audio.play() : audio.pause());

// --- Favoritas ---

const CAMPOS = ["estilo", "modo", "intro", "duracion", "semilla", "forma"];
const igualQuePieza = (f) => pieza && !pieza.modificada
  && CAMPOS.every((c) => f[c] === pieza.eleccion[c]);

function describirDuracion(duracion) {
  if (duracion === "corta") return "pieza corta";
  return duracion === "cancion" ? "canción" : `unos ${minutos(duracion)}`;
}

function marcarFavorita() {
  const esta = favoritas.some(igualQuePieza);
  $("favorita").setAttribute("aria-pressed", esta);
  $("favorita").textContent = esta ? "En favoritas" : "Añadir a favoritas";
  // Una favorita debe poder repetirse, y los cambios sin guardar se perderían.
  $("favorita").disabled = pieza.modificada;
  $("favorita").title = pieza.modificada ? "Guarda antes el estilo" : "";
}

function mostrarFavoritas(lista) {
  favoritas = lista;
  $("sin-favoritas").hidden = lista.length > 0;
  $("favoritas").replaceChildren(...lista.map((f) => {
    const nombre = elemento("input", {
      type: "text", value: f.nombre || "", placeholder: f.estilo, maxLength: 80,
      ariaLabel: `Nombre de ${f.estilo}, semilla ${f.semilla}`,
    });
    nombre.addEventListener("change", () => intentar(async () => {
      const datos = { id: f.id, nombre: nombre.value };
      favoritas = await (await pedir("/favoritas/nombrar", datos)).json();
    }));
    nombre.addEventListener("keydown", (e) => { if (e.key === "Enter") nombre.blur(); });
    const detalles = [f.estilo, `semilla ${f.semilla}`, describirDuracion(f.duracion), f.tonalidad,
      f.forma && `forma ${f.forma}`, f.intro && `intro ${f.intro}`].filter(Boolean).join(", ");
    const volver = elemento("button", {
      type: "button", className: "volver", textContent: "Escuchar", disabled: ocupada,
      ariaLabel: `Escuchar ${f.nombre || f.estilo}, semilla ${f.semilla}`,
    });
    volver.addEventListener("click", () => intentar(() => {
      if (!estilos.some((e) => e.nombre === f.estilo)) {
        throw new Error(`El estilo ${f.estilo} ya no existe o tiene un error.`);
      }
      if (!soltarCambios()) return undefined;
      ponerFormulario(f);
      return crear(Object.fromEntries(CAMPOS.map((c) => [c, f[c]])));
    }));
    const quitar = elemento("button", {
      type: "button", textContent: "Quitar",
      ariaLabel: `Quitar ${f.nombre || f.estilo}, semilla ${f.semilla}`,
    });
    quitar.addEventListener("click", () => intentar(async () => cambiarFavoritas("quitar", f)));
    return elemento("li", {}, nombre, elemento("p", { className: "nota", textContent: detalles }),
                    elemento("div", { className: "botones" }, volver, quitar));
  }));
  if (pieza) marcarFavorita();
}

async function cambiarFavoritas(accion, datos) {
  const ruta = accion === "quitar" ? "/favoritas/quitar" : "/favoritas";
  const envio = accion === "quitar" ? { id: datos.id } : datos;
  mostrarFavoritas(await (await pedir(ruta, envio)).json());
}

// --- Inicio ---

function prepararFormatos(formatos) {
  $("formatos").replaceChildren(...["wav", "mp3", "ogg", "flac"].map((formato) => {
    const hay = formatos.includes(formato);
    const boton = elemento("button", {
      type: "button", textContent: formato.toUpperCase(), disabled: !hay,
      title: hay ? "" : "Necesita soundfile: pip install soundfile",
    });
    boton.addEventListener("click", () => intentar(async () => {
      boton.disabled = true;
      try {
        const respuesta = await pedir(`/piezas/${pieza.id}.${formato}`);
        const enlace = elemento("a", {
          href: URL.createObjectURL(await respuesta.blob()),
          download: `${pieza.eleccion.estilo}${pieza.modificada ? "-prueba" : ""}-${
            pieza.eleccion.semilla}.${formato}`,
        });
        enlace.click();
        setTimeout(() => URL.revokeObjectURL(enlace.href), 60000);
      } finally {
        boton.disabled = false;
      }
    }));
    return boton;
  }));
}

function prepararEstilos(lista, elegir) {
  const opcion = ({ nombre, error }) => {
    const radio = elemento("input", {
      type: "radio", name: "estilo", value: nombre, disabled: Boolean(error),
    });
    return elemento("label", { title: error || "" }, radio,
                    elemento("span", { textContent: nombre }));
  };
  const propios = lista.filter((e) => e.propio);
  $("estilos").replaceChildren(...lista.filter((e) => !e.propio).map(opcion));
  $("propios").replaceChildren(elemento("b", { textContent: "Tuyos" }), ...propios.map(opcion));
  $("propios").hidden = !propios.length;
  estilos = lista.filter((e) => !e.error);
  if (!estilos.length) throw new Error("No hay ningún estilo que se pueda usar.");
  const inicial = estilos.find((e) => e.nombre === elegir) || estilos[0];
  document.querySelector(`input[name="estilo"][value="${CSS.escape(inicial.nombre)}"]`)
    .checked = true;
}

$("formulario").addEventListener("change", ajustarFormulario);
$("segundos").addEventListener("input", ajustarFormulario);
$("formulario").addEventListener("submit", (evento) => {
  evento.preventDefault();
  intentar(() => crear(leerFormulario()));
});
$("azar").addEventListener("click", () => intentar(() => {
  $("semilla").value = "";
  return crear(leerFormulario());
}));
const rotularSonar = (texto) => {
  $("sonar").textContent = $("sonar-editor").textContent = texto;
};
$("sonar").addEventListener("click", alternar);
$("sonar-editor").addEventListener("click", alternar);
audio.addEventListener("play", () => { rotularSonar("Pausar"); animar(); });
audio.addEventListener("pause", () => { rotularSonar("Escuchar"); dibujar(); });
$("volumen").addEventListener("input", () => { audio.volume = $("volumen").value; });
audio.volume = $("volumen").value;
$("favorita").addEventListener("click", () => intentar(() => {
  const guardada = favoritas.find(igualQuePieza);
  return guardada ? cambiarFavoritas("quitar", guardada)
    : cambiarFavoritas("anadir", { ...pieza.eleccion, tonalidad: pieza.tonalidad });
}));
$("onda").addEventListener("pointerdown", (evento) => {
  $("onda").setPointerCapture(evento.pointerId);
  irAlPuntero(evento);
});
$("onda").addEventListener("pointermove", (evento) => { if (evento.buttons) irAlPuntero(evento); });
$("onda").addEventListener("keydown", (evento) => {
  const pasos = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 };
  if (evento.key in pasos) irA(audio.currentTime + pasos[evento.key]);
  else if (evento.key === "Home") irA(0);
  else if (evento.key === "End") irA(pieza.segundos);
  else if (evento.key === " ") alternar();
  else return;
  evento.preventDefault();
});
addEventListener("resize", dibujar);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  leerTintas();
  dibujar();
});

intentar(async () => {
  const datos = await (await pedir("/estilos")).json();
  semillaMaxima = datos.semilla_maxima;
  prepararFormatos(datos.formatos);
  prepararEstilos(datos.estilos, "pop");
  ajustarFormulario();
  mostrarFavoritas(await (await pedir("/favoritas")).json());
});
