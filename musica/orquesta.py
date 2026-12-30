"""Instrumentos y la comprobación de sus datos."""

import math
from collections.abc import Callable
from dataclasses import dataclass, fields

import numpy as np

from .caracter import CARACTERES
from .comprobar import es_lista, exigir
from .ondas import onda_senoidal, onda_voz
from .timbres import Cuerda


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
    distorsion: float = 0  # la de un amplificador de guitarra por el que pasa todo lo que toca
    altavoz: float = 0  # Hz a los que corta los agudos; cambia el amplificador por uno más oscuro
    ligada: bool = False  # si une las notas sueltas casi seguidas
    octavas: int = 0  # las que se muda al tocar, sin cambiar la partitura
    estira_cada: int = 0  # estira una de cada tantas notas, si es de cuerda; 0 es ninguna
    caracter: list = None  # los que puede tomar según la semilla; sin indicarlo, los suyos

    @property
    def de_cuerda(self):
        return isinstance(self.onda, Cuerda)

    @property
    def es_voz(self):
        """Si es la voz sin letra, que un estilo puede dar a sus cantantes."""
        return self.onda is onda_voz


# El del programa original, que no depende del archivo.
SENOIDAL = Instrumento(onda_senoidal, ADSR(0.01, 0.08, 0.6, 0.12), 0.6)


@dataclass(frozen=True)
class Orquesta:
    instrumentos: dict  # nombre -> Instrumento
    voces: dict  # voz -> nombres de los instrumentos que la tocan; el primero es el principal


CAMPOS_ADSR = [campo.name for campo in fields(ADSR)]

CAMPOS_OPCIONALES = ["paneo", "reverberacion", "soltura", "nota_mas_aguda", "tremolo",
                      "catedral", "bombeo", "distorsion", "altavoz", "ligada", "octavas",
                      "estira_cada", "caracter"]

LIMITES = {"sostenido": (0, 1), "paneo": (-1, 1), "nota_mas_aguda": (20, math.inf),
           "tremolo": (0, 1), "bombeo": (0, 1), "distorsion": (0, 1),
           "altavoz": (500, 15000), "octavas": (-3, 3), "estira_cada": (0, 50)}


def leer_instrumento(nombre, datos, ondas):
    obligatorios = ["onda", *CAMPOS_ADSR, "volumen"]
    if faltan := [campo for campo in obligatorios if campo not in datos]:
        raise ValueError(f"a '{nombre}' le falta: {', '.join(faltan)}")
    if sobran := [campo for campo in datos if campo not in obligatorios + CAMPOS_OPCIONALES]:
        raise ValueError(f"'{nombre}' tiene campos desconocidos: {', '.join(sobran)}")
    if datos["onda"] not in list(ondas):
        raise ValueError(f"'{nombre}' usa la onda desconocida {datos['onda']!r}; "
                         f"hay: {', '.join(ondas)}")
    ligada = datos.get("ligada", False)
    exigir(type(ligada) is bool, f"ligada de {nombre}", "true o false")
    for campo in ("octavas", "estira_cada"):
        exigir(type(datos.get(campo, 0)) is int, f"{campo} de {nombre}", "un número entero")
    caracter = datos.get("caracter")
    exigir(caracter is None or es_lista(caracter, lambda c: c in CARACTERES, 0),
           f"caracter de {nombre}", f"una lista; hay: {', '.join(CARACTERES)}")
    numeros = {campo: valor for campo, valor in datos.items()
               if campo not in ("onda", "ligada", "caracter")}
    for campo, valor in numeros.items():
        minimo, maximo = LIMITES.get(campo, (0, math.inf))
        if type(valor) not in (int, float) or not minimo <= valor <= maximo:
            rango = f"entre {minimo} y {maximo}" if maximo < math.inf else f"desde {minimo}"
            raise ValueError(f"'{campo}' de '{nombre}' debe ser un número {rango}")
    adsr = ADSR(**{campo: numeros.pop(campo) for campo in CAMPOS_ADSR})
    return Instrumento(ondas[datos["onda"]], adsr, ligada=ligada, caracter=caracter, **numeros)
