"""Notas estiradas de una guitarra: la cuerda se empuja y la nota sube hasta su sitio.

Se decide al sintetizar, con el azar de las propias notas, así que la partitura no cambia.
"""

import random
from dataclasses import dataclass, replace

import numpy as np

DE_BLUES = 0.06  # segundos que pueden separar una nota de blues de la que la resuelve
LARGA = 0.7  # segundos
FINAL = 0.7  # segundos de silencio tras una nota que cierra una frase
MINIMA = 0.3  # segundos; en una más corta no se oye el gesto
SEPARACION = 3  # notas que hay, al menos, de una estirada a la siguiente
RAPIDA, LENTA = (0.08, 0.12), (0.15, 0.2)  # segundos que tarda en subir
PROB_CORTA = 0.4  # de que una nota de blues no llegue del todo


@dataclass(frozen=True)
class Gesto:
    """Cómo se estira una nota."""
    semitonos: float  # desde cuánto más abajo empieza
    espera: float  # segundos antes de empezar a subir
    subida: float  # segundos que tarda
    falta: float = 0  # semitonos que le quedan para llegar

    @property
    def fin(self):
        return self.espera + self.subida

    def curva(self, t):
        """Semitonos respecto a la nota: sale y llega despacio, sin esquinas."""
        avance = np.clip((t - self.espera) / self.subida, 0, 1)
        return (self.falta - self.semitonos) * (0.5 + 0.5 * np.cos(np.pi * avance)) - self.falta


def estirar(partitura, cada):
    """Estira, como mucho, una de cada tantas notas: las largas, las finales y las de blues."""
    notas = sorted(partitura, key=lambda evento: evento.inicio)
    elegidas = {}
    ultima = -SEPARACION
    for desde in range(0, len(notas), cada):
        azar = random.Random(f"{notas[desde].inicio:.6f} {notas[desde].frecuencia:.4f} estirar")
        opciones = [(i, peso) for i in range(max(desde, ultima + SEPARACION),
                                             min(desde + cada, len(notas)))
                    if (peso := interes(notas, i))]
        if opciones:
            ultima = azar.choices(*zip(*opciones))[0]
            elegidas[ultima] = elegir_gesto(azar, notas, ultima)
    unidas = {i - 1 for i in elegidas if resuelve(notas, i)}
    return [estirada(notas, i, elegidas[i]) if i in elegidas else nota
            for i, nota in enumerate(notas) if i not in unidas]


def resuelve(notas, i):
    """Si llega desde una nota de blues un semitono más grave: las dos son un solo gesto."""
    if not i or not notas[i - 1].blue:
        return False
    previa, nota = notas[i - 1], notas[i]
    return (abs(nota.inicio - previa.inicio - previa.duracion) < DE_BLUES
            and abs(12 * np.log2(nota.frecuencia / previa.frecuencia) - 1) < 0.1)


def interes(notas, i):
    """Cuánto pide esa nota que la estiren; 0 si no debe."""
    nota = notas[i]
    if nota.duracion < MINIMA:
        return 0
    es_final = (i + 1 == len(notas)
                or notas[i + 1].inicio - nota.inicio - nota.duracion >= FINAL)
    return 4 * resuelve(notas, i) + 2 * es_final + (nota.duracion >= LARGA) + nota.blue


def elegir_gesto(azar, notas, i):
    subida = azar.uniform(*azar.choice([RAPIDA, LENTA]))
    if resuelve(notas, i):  # aguanta la nota de blues y sube a tiempo a la buena
        espera = notas[i].inicio - notas[i - 1].inicio - subida / 2
        return Gesto(1, max(0.02, espera), subida)
    falta = azar.uniform(0.25, 0.4) if notas[i].blue and azar.random() < PROB_CORTA else 0
    return Gesto(azar.choice([1, 2]), azar.uniform(0.01, 0.04), subida, falta)


def estirada(notas, i, gesto):
    nota = notas[i]
    if not resuelve(notas, i):
        return replace(nota, gesto=gesto)
    inicio = notas[i - 1].inicio
    return replace(nota, inicio=inicio, duracion=nota.inicio + nota.duracion - inicio,
                   gesto=gesto)
