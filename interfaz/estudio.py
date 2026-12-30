"""Crea piezas a partir de lo que se elige en la página, igual que main.py."""

import importlib.util
import random
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np

from musica.archivos import cargar_estilo, estilos_disponibles, estilos_propios, ruta_de
from musica.estilos import COMPASES_POR_SECCION, PULSOS_POR_COMPAS
from musica.mezcla import SAMPLERATE, a_int16, mezclar_estereo
from musica.pieza import componer_pieza
from musica.plan import planificar
from musica.salida import guardar
from musica.vueltas import avisar_duracion

from .editor import cargar_modificado

FORMATOS = ["wav", "mp3", "ogg", "flac"]
RECORDADAS = 3  # piezas que siguen en memoria para escucharlas y guardarlas
SEMILLA_MAXIMA = 2 ** 53 - 1  # mayor entero que JavaScript guarda sin redondear
PICOS = 480  # columnas del dibujo de la onda


def describir(nombre):
    """El comentario con que empieza el archivo del estilo."""
    lineas = []
    for linea in ruta_de(nombre).read_text(encoding="utf-8").splitlines():
        if not linea.startswith("#"):
            break
        lineas.append(linea.lstrip("# "))
    return " ".join(lineas)


def listar_estilos():
    estilos = []
    propios = estilos_propios()
    for nombre in estilos_disponibles():
        try:
            estilo, _ = cargar_estilo(nombre)
        except (OSError, ValueError) as error:  # uno mal escrito no impide usar los demás
            estilos.append({"nombre": nombre, "propio": nombre in propios, "error": str(error)})
            continue
        estilos.append({"nombre": nombre, "propio": nombre in propios,
                        "descripcion": describir(nombre),
                        "modos": list(estilo.progresiones), "tempo": list(estilo.tempo),
                        "intros": list(estilo.intros) if "intro" in estilo.formas[0] else []})
    return estilos


def formatos_disponibles():
    return FORMATOS if importlib.util.find_spec("soundfile") else FORMATOS[:1]


def leer_eleccion(datos):
    """Comprueba lo que llega de la página: estilo, modo, intro, duración, semilla y forma.

    La duración es "corta", "cancion" o los segundos. Lo que se deja al azar es None.
    """
    if not isinstance(datos, dict):
        raise ValueError("faltan los datos de la pieza")
    eleccion = {campo: datos.get(campo) or None for campo in ("estilo", "modo", "intro")}
    if eleccion["estilo"] not in estilos_disponibles():
        raise ValueError(f"no existe el estilo {eleccion['estilo']!r}")
    estilo, _ = cargar_estilo(eleccion["estilo"])
    if eleccion["modo"] not in (None, *estilo.progresiones):
        raise ValueError(f"ese estilo solo admite los modos: {', '.join(estilo.progresiones)}")
    duracion = datos.get("duracion", "corta")
    if duracion not in ("corta", "cancion") and not (type(duracion) is int
                                                     and 30 <= duracion <= 600):
        raise ValueError("la duración debe estar entre 0:30 y 10:00")
    if duracion == "corta":
        eleccion["intro"] = None  # las piezas cortas no tienen
    if eleccion["intro"] not in (None, *estilo.intros):
        raise ValueError(f"ese estilo tiene las intros: {', '.join(estilo.intros)}")
    forma = None if duracion == "corta" else datos.get("forma")
    if forma is not None and not (type(forma) is int and 1 <= forma <= len(estilo.formas)):
        raise ValueError(f"no existe la forma {forma}: ese estilo tiene {len(estilo.formas)}")
    semilla = datos.get("semilla")
    if semilla is not None and not (type(semilla) is int and 0 <= semilla <= SEMILLA_MAXIMA):
        raise ValueError(f"la semilla debe ser un número entero de 0 a {SEMILLA_MAXIMA}")
    return eleccion | {"duracion": duracion, "semilla": semilla, "forma": forma}


@dataclass(frozen=True)
class Pieza:
    eleccion: dict
    pista: np.ndarray
    datos: dict  # lo que muestra la página


def secciones_de(plan):
    largo = COMPASES_POR_SECCION * PULSOS_POR_COMPAS * 60 / plan.tempo
    return [{"nombre": nombre, "inicio": inicio * largo, "fin": fin * largo}
            for nombre, inicio, fin in plan.partes()]


def acordes_de(plan):
    """Los grados de cada parte que tiene su progresión, contados desde 0."""
    if plan.estilo.doce:
        return {nombre: plan.progresion for nombre in ("A", "solo") if nombre in plan.forma}
    return {nombre: plan.acordes_de(plan.forma.index(nombre))
            for nombre in ("A", "B", "puente") if nombre in plan.forma}


def picos_de(pista):
    tramos = np.array_split(np.abs(pista.astype(np.int32)).max(axis=1), PICOS)
    return [round(int(tramo.max(initial=0)) / 32768, 3) for tramo in tramos]


def crear_pieza(eleccion, cambios=None):
    """Con cambios, la pieza suena como quedaría el estilo si se guardaran."""
    semilla = eleccion["semilla"]
    if semilla is None:
        semilla = random.randrange(2 ** 32)
    eleccion = eleccion | {"semilla": semilla}
    if cambios:
        estilo, orquesta = cargar_modificado(eleccion["estilo"], cambios)
    else:
        estilo, orquesta = cargar_estilo(eleccion["estilo"])
    rng = random.Random(semilla)
    duracion = eleccion["duracion"]
    plan = planificar(rng, estilo, eleccion["modo"], duracion == "cancion",
                      duracion if type(duracion) is int else None, eleccion["intro"],
                      eleccion.get("forma"))
    # Se apunta la que ha tocado, como la semilla, para poder repetirla.
    eleccion["forma"] = plan.numero_forma or None
    partitura = componer_pieza(rng, plan, orquesta)
    if not partitura:
        raise ValueError("ninguna voz de ese estilo tiene instrumento")
    pista = a_int16(mezclar_estereo(partitura, orquesta.instrumentos))
    pedida = duracion if type(duracion) is int else None
    datos = {"eleccion": eleccion, "tonalidad": plan.tonalidad(), "intro": plan.intro,
             "arreglo": plan.arreglo.nombre if plan.arreglo else "",
             "segundos": len(pista) / SAMPLERATE, "secciones": secciones_de(plan),
             "picos": picos_de(pista), "modificada": bool(cambios), "ritmos": plan.ritmos,
             "modo": plan.modo, "acordes": acordes_de(plan),
             # Dónde suena el segundo de los ritmos que elige cada pieza.
             "contraste": "" if plan.estilo.doce and "solo" not in plan.forma
             else "solo" if plan.estilo.doce else "B",
             "aviso": avisar_duracion(plan, pedida, len(pista) / SAMPLERATE)}
    return Pieza(eleccion, pista, datos)


class Estudio:
    """Recuerda las últimas piezas, y las crea de una en una porque ocupan mucha memoria."""

    def __init__(self):
        self.piezas = OrderedDict()
        self.siguiente = 1
        self.creando = Lock()
        self.cambiando = Lock()

    def crear(self, datos):
        eleccion = leer_eleccion(datos)
        with self.creando:
            pieza = crear_pieza(eleccion, datos.get("cambios"))
        with self.cambiando:
            numero = self.siguiente
            self.siguiente += 1
            self.piezas[numero] = pieza
            while len(self.piezas) > RECORDADAS:
                self.piezas.popitem(last=False)
        return {"id": numero} | pieza.datos

    def exportar(self, numero, formato):
        """Nombre de archivo y contenido de una pieza, o None si ya no está en memoria."""
        with self.cambiando:
            pieza = self.piezas.get(numero)
        if pieza is None:
            return None
        prueba = "-prueba" if pieza.datos["modificada"] else ""
        nombre = f"{pieza.eleccion['estilo']}{prueba}-{pieza.eleccion['semilla']}.{formato}"
        with TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / nombre
            guardar(str(ruta), SAMPLERATE, pieza.pista)
            return nombre, ruta.read_bytes()
