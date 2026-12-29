"""Álbum: varias canciones enlazadas, elegidas para que cada una siga bien a la anterior."""

import random
from dataclasses import dataclass

import numpy as np

from .estilos import ESCALAS
from .mezcla import SAMPLERATE, mezclar_estereo
from .orquesta import Orquesta
from .pieza import componer_pieza
from .plan import Plan, planificar

CANDIDATAS = 30  # canciones que se comparan para cada puesto
NIVEL = 0.1  # volumen medio común a todas las canciones
PICO = 0.8
SILENCIO = 10 ** (-30 / 20)  # por debajo de esto, respecto a la media, la canción ha acabado


@dataclass(frozen=True)
class Cancion:
    semilla: int
    nombre_estilo: str
    orquesta: Orquesta
    plan: Plan

    def componer(self, voces):
        # El plan se vuelve a sortear para dejar el azar como en la canción suelta.
        rng = random.Random(self.semilla)
        planificar(rng, self.plan.estilo, self.plan.modo)
        return componer_pieza(rng, self.plan, self.orquesta, voces)


# --- Selección -------------------------------------------------------------

def notas_de(plan, subida=0):
    return {(plan.tonica + subida + nota) % 12 for nota in ESCALAS[plan.modo]}


def salto(anteriores, siguiente):
    """Lo mal que sigue un plan a los demás: notas ajenas, cambio de tempo y repeticiones."""
    ultimo = anteriores[-1]
    ajenas = len(notas_de(siguiente) - notas_de(ultimo, ultimo.subida))
    tempo = abs(siguiente.tempo / ultimo.tempo - 1) * 10
    repeticiones = sum(2 * ((plan.tonica, plan.modo) == (siguiente.tonica, siguiente.modo))
                       + (plan.acordes_del_tema() == siguiente.acordes_del_tema())
                       + (plan.intro == siguiente.intro) for plan in anteriores)
    return ajenas + tempo + repeticiones


def elegir_canciones(semilla, cuantas, estilos, modo=None, duracion=None):
    """Elige las canciones; estilos son ternas (nombre, estilo, orquesta) que se alternan."""
    rng = random.Random(semilla)
    canciones = []
    for puesto in range(cuantas):
        nombre, estilo, orquesta = estilos[puesto % len(estilos)]
        candidatas = []
        for _ in range(CANDIDATAS if canciones else 1):
            propia = rng.randrange(2**32)
            plan = planificar(random.Random(propia), estilo, modo, True, duracion)
            candidatas.append(Cancion(propia, nombre, orquesta, plan))
        if canciones:
            anteriores = [cancion.plan for cancion in canciones]
            candidatas.sort(key=lambda cancion: salto(anteriores, cancion.plan))
        canciones.append(candidatas[0])
    return canciones


# --- Enlace ----------------------------------------------------------------

def nivelar(pista):
    """Iguala el volumen medio sin pasar del pico."""
    media, pico = np.sqrt(np.mean(pista ** 2)), np.abs(pista).max()
    return pista * min(NIVEL / media, PICO / pico) if pico else pista


def quitar_cola(pista):
    """Recorta el final cuando la reverberación ya casi no se oye."""
    tramo = SAMPLERATE // 10
    enteros = len(pista) // tramo
    niveles = np.sqrt(np.mean(pista[:enteros * tramo].reshape(enteros, -1) ** 2, axis=1))
    audibles = np.flatnonzero(niveles > SILENCIO * np.sqrt(np.mean(pista ** 2)))
    return pista[:(audibles[-1] + 1) * tramo] if len(audibles) else pista


def enlazar(canciones, voces, fundido):
    """Genera cada canción y el audio que añade al álbum, ya unido al final de la anterior.

    Cada una entra mientras la anterior se apaga, los segundos que dure el fundido. No se
    atenúa su entrada, porque las intros ya empiezan suaves.
    """
    solape = int(fundido * SAMPLERATE)
    cola = np.zeros((0, 2))
    for cancion in canciones:
        pista = nivelar(mezclar_estereo(cancion.componer(voces),
                                        cancion.orquesta.instrumentos))
        ultima = cancion is canciones[-1]
        if not ultima:
            pista = quitar_cola(pista)
            apagado = min(len(pista), max(solape, SAMPLERATE // 2))
            pista[len(pista) - apagado:] *= np.cos(np.linspace(0, np.pi / 2, apagado))[:, None]
        if len(pista) < len(cola):
            pista = np.pad(pista, ((0, len(cola) - len(pista)), (0, 0)))
        pista[:len(cola)] += cola
        corte = len(pista) if ultima else max(0, len(pista) - solape)
        cola = pista[corte:].copy()
        yield cancion, np.int16(np.round(np.clip(pista[:corte], -1, 1) * 32767))
