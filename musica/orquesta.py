"""Instrumentos y su lectura desde los archivos TOML."""

import math
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, fields

import numpy as np

from .ondas import ONDAS, onda_senoidal
from .pieza import VOCES_AFINADAS


@dataclass(frozen=True)
class ADSR:
    ataque: float
    decaimiento: float
    sostenido: float  # nivel de 0 a 1; los demás son segundos
    relajacion: float

    def nivel(self, t):
        """Nivel de la envolvente mientras la nota sigue pulsada."""
        pico = self.ataque
        return np.interp(t, [0, pico, pico + self.decaimiento], [0, 1, self.sostenido])

    def envolvente(self, t, duracion):
        # La relajación parte del nivel alcanzado, así una nota muy corta no salta.
        caida = np.interp(t, [duracion, duracion + self.relajacion], [1, 0])
        return self.nivel(np.minimum(t, duracion)) * caida


@dataclass(frozen=True)
class Instrumento:
    onda: Callable
    adsr: ADSR
    volumen: float
    paneo: float = 0  # de -1 (izquierda) a 1 (derecha)
    reverberacion: float = 0  # proporción que se envía a la sala
    soltura: float = 0  # segundos de imprecisión típica al tocar
    nota_mas_aguda: float = math.inf  # Hz; si la voz la supera, baja de octava
    tremolo: float = 0  # profundidad del vaivén entre los dos canales
    catedral: float = 0  # proporción que se envía a una sala mucho mayor
    bombeo: float = 0  # cuánto se aparta con cada golpe de bombo


# El del programa original, que no depende del archivo.
SENOIDAL = Instrumento(onda_senoidal, ADSR(0.01, 0.08, 0.6, 0.12), 0.6)


@dataclass(frozen=True)
class Orquesta:
    instrumentos: dict  # nombre -> Instrumento
    voces: dict  # voz -> nombre del instrumento que la toca


CAMPOS_ADSR = [campo.name for campo in fields(ADSR)]

CAMPOS_OPCIONALES = ["paneo", "reverberacion", "soltura", "nota_mas_aguda", "tremolo",
                      "catedral", "bombeo"]

LIMITES = {"sostenido": (0, 1), "paneo": (-1, 1), "nota_mas_aguda": (20, math.inf),
           "tremolo": (0, 1), "bombeo": (0, 1)}


def leer_instrumento(nombre, datos):
    if not isinstance(datos, dict):
        raise ValueError(f"'{nombre}' debe ser una tabla [instrumentos.{nombre}]")
    obligatorios = ["onda", *CAMPOS_ADSR, "volumen"]
    if faltan := [campo for campo in obligatorios if campo not in datos]:
        raise ValueError(f"a '{nombre}' le falta: {', '.join(faltan)}")
    if sobran := [campo for campo in datos if campo not in obligatorios + CAMPOS_OPCIONALES]:
        raise ValueError(f"'{nombre}' tiene campos desconocidos: {', '.join(sobran)}")
    if datos["onda"] not in list(ONDAS):
        raise ValueError(f"'{nombre}' usa la onda desconocida {datos['onda']!r}; "
                         f"hay: {', '.join(ONDAS)}")
    numeros = {campo: valor for campo, valor in datos.items() if campo != "onda"}
    for campo, valor in numeros.items():
        minimo, maximo = LIMITES.get(campo, (0, math.inf))
        if type(valor) not in (int, float) or not minimo <= valor <= maximo:
            rango = f"entre {minimo} y {maximo}" if maximo < math.inf else f"desde {minimo}"
            raise ValueError(f"'{campo}' de '{nombre}' debe ser un número {rango}")
    adsr = ADSR(**{campo: numeros.pop(campo) for campo in CAMPOS_ADSR})
    return Instrumento(ONDAS[datos["onda"]], adsr, **numeros)


def cargar_orquesta(ruta, solista=None, coro=None):
    """Lee los instrumentos y qué voz toca cada uno.

    El solista sustituye al de la melodía; coro lo activa o lo quita, o None deja lo del archivo.
    """
    with open(ruta, "rb") as archivo:
        datos = tomllib.load(archivo)
    if sobran := [tabla for tabla in datos if tabla not in ("voces", "instrumentos")]:
        raise ValueError(f"secciones desconocidas: {', '.join(sobran)}")
    for tabla in ("voces", "instrumentos"):
        if not isinstance(datos.get(tabla, {}), dict):
            raise ValueError(f"'{tabla}' debe ser una tabla")
    instrumentos = {nombre: leer_instrumento(nombre, valores)
                    for nombre, valores in datos.get("instrumentos", {}).items()}
    voces = dict(datos.get("voces", {}))
    if solista:
        voces["melodia"] = solista
        voces.pop("contraste", None)
    if coro:
        voces.setdefault("coro", "coro")
    elif coro is False:
        voces.pop("coro", None)
    for voz, nombre in voces.items():
        if voz not in VOCES_AFINADAS:
            raise ValueError(f"voz desconocida '{voz}'; se asignan: {', '.join(VOCES_AFINADAS)}")
        if nombre not in list(instrumentos):
            raise ValueError(f"no existe el instrumento {nombre!r} para la voz '{voz}'; "
                             f"hay: {', '.join(instrumentos)}")
    return Orquesta(instrumentos, voces)
