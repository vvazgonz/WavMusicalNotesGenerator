"""El coro a cuatro voces de una canción: qué nota canta cada cuerda.

El bajo lleva la fundamental y la contralto la tercera; la soprano y el tenor se reparten la
fundamental y la quinta. Cada una va a la nota más cercana a la que cantaba. No sortea nada.
"""

import math
from dataclasses import replace
from itertools import product

from .estilos import COMPASES_POR_SECCION, PULSOS_POR_COMPAS
from .voces import CUERDAS, Coro

AMPLITUD = 2.3  # hasta dónde sube cada cuerda, en veces su nota más grave
RESPIRACION = 0.6  # pulsos que callan al acabar cada frase de cuatro compases
FUERZA = 0.8
# De la más aguda a la más grave, con los grados del acorde que puede cantar.
GRADOS = {"soprano": (0, 4), "mujer": (2,), "hombre": (0, 4), "bajo": (0,)}


def es_a_cuatro(orquesta):
    """Si el coro de la orquesta canta a cuatro voces, y no acordes tenidos."""
    nombres = orquesta.voces.get("coro", ())
    return bool(nombres) and isinstance(orquesta.instrumentos[nombres[0]].onda, Coro)


def canta_en(plan, seccion):
    """Solo en la B, el clímax y el final, con su compás de cierre."""
    nombre = plan.nombre_seccion(seccion)
    if nombre in ("B", "final", ""):
        return True
    return plan.papel_de(seccion) == "intensa" if plan.papeles else seccion == plan.ultima_a()


def alturas(plan, compas, cuerda, grados):
    """Las notas de esos grados del acorde que caben en la cuerda: grado y tono en semitonos."""
    grave = CUERDAS[cuerda][0]
    acorde, caben = plan.acordes[compas], []
    for grado in grados:
        for octava in range(-4, 5):
            frecuencia = plan.frecuencia(acorde + grado + 7 * octava, compas)
            if 0.999 * grave <= frecuencia <= AMPLITUD * grave:
                caben.append((grado, 12 * math.log2(frecuencia / grave), frecuencia))
    return caben


def armonizar(plan, compases):
    """Lo que canta cada cuerda en cada compás, moviéndose lo menos posible."""
    previas = {cuerda: 12 * math.log2(1.45) for cuerda in GRADOS}  # el centro de su registro
    armonia = {}
    for compas in compases:
        posibles = [reparto for reparto in product(
            *(alturas(plan, compas, cuerda, grados) for cuerda, grados in GRADOS.items()))
            if reparto[0][0] != reparto[2][0]]  # soprano y tenor no cantan el mismo grado
        # Si se puede, sin cruzarse: cada cuerda por encima de la siguiente.
        ordenados = [r for r in posibles if all(a[2] > 1.01 * b[2] for a, b in zip(r, r[1:]))]
        elegido = min(ordenados or posibles, key=lambda reparto: sum(
            abs(nota[1] - previa) for nota, previa in zip(reparto, previas.values())))
        previas = {cuerda: nota[1] for cuerda, nota in zip(GRADOS, elegido)}
        armonia[compas] = {cuerda: nota[2] for cuerda, nota in zip(GRADOS, elegido)}
    return armonia


def componer_a_cuatro(plan, orquesta):
    """Las notas del coro, una por compás. Una pieza corta no lo lleva."""
    if not plan.numero_forma:
        return []
    compases = [compas for compas in range(len(plan.acordes))
                if canta_en(plan, compas // COMPASES_POR_SECCION)]
    razon, notas = 2 ** (plan.subida / 12), []
    for compas, acorde in armonizar(plan, compases).items():
        seccion, en_frase = divmod(compas, COMPASES_POR_SECCION)
        duracion = PULSOS_POR_COMPAS - RESPIRACION * (en_frase == COMPASES_POR_SECCION - 1)
        sube = razon if seccion >= plan.ultima_a() else 1
        for cuerda, frecuencia in acorde.items():
            nota = plan.evento(compas * PULSOS_POR_COMPAS, duracion, frecuencia * sube, FUERZA,
                               cuerda)
            notas += [replace(nota, instrumento=nombre, intensidad=FUERZA * plan.fuerza(nota))
                      for nombre in orquesta.voces["coro"]]
    return notas
