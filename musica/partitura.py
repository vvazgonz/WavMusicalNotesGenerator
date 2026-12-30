"""Las notas de una pieza, sin nada de sonido."""

import math
from dataclasses import dataclass, field, replace

from .gestos import estirar

HUECO_LIGADO = 0.15  # segundos entre dos notas que se pueden unir
ACORDE = 0.03  # segundos; por debajo, dos notas van a la vez


@dataclass(frozen=True)
class Evento:
    """Una nota de la partitura. Los tiempos van en segundos."""
    inicio: float
    duracion: float  # tiempo hasta soltar la nota; la relajación suena después
    frecuencia: float
    intensidad: float = 1.0  # de 0 a 1
    instrumento: str = ""  # se asigna al repartir las voces
    voz: str = ""
    blue: bool = field(default=False, compare=False, repr=False)  # tercera o quinta rebajada
    gesto: object = field(default=None, compare=False, repr=False)  # se decide al sintetizar
    letra: object = field(default=None, compare=False, repr=False)  # quién la canta y con qué
    caracter: str = field(default="", compare=False, repr=False)  # más suave, brillante o roto


def humanizar(rng, partitura, instrumentos):
    """Desvía un poco el momento y la fuerza de cada nota, como haría un intérprete."""
    humanizada = []
    for evento in partitura:
        # También se sortea para lo que no suena, así quitarlo no altera al resto.
        instrumento = instrumentos.get(evento.instrumento)
        soltura = instrumento.soltura if instrumento else 0
        desfase = max(-2 * soltura, min(2 * soltura, rng.gauss(0, soltura)))
        humanizada.append(replace(evento, inicio=max(0, evento.inicio + desfase),
                                  intensidad=evento.intensidad * rng.uniform(0.88, 1)))
    return humanizada


def asignar_instrumento(partitura, nombre, orquesta, completa=()):
    """Da la voz a un instrumento, bajándola entera de octava si queda muy aguda.

    Si solo se asigna una parte, la octava la decide la voz completa.
    """
    instrumento = orquesta.instrumentos[nombre]
    octavas = 0
    mas_aguda = max((evento.frecuencia for evento in completa or partitura), default=0)
    while mas_aguda / 2 ** octavas > instrumento.nota_mas_aguda:
        octavas += 1
    return [replace(evento, instrumento=nombre, frecuencia=evento.frecuencia / 2 ** octavas)
            for evento in partitura]


def interpretar(partitura, instrumentos):
    """Lo que un instrumento hace sin cambiar lo escrito: ligar, estirar o mudarse de octava."""
    porciones = {}
    for evento in partitura:
        porciones.setdefault(evento.instrumento, []).append(evento)
    if not any(instrumentos[nombre].ligada or instrumentos[nombre].octavas
               or instrumentos[nombre].estira_cada for nombre in porciones):
        return partitura
    interpretada = []
    for nombre, parte in porciones.items():
        instrumento = instrumentos[nombre]
        parte = ligar(parte) if instrumento.ligada else parte
        if instrumento.estira_cada and instrumento.de_cuerda:
            parte = estirar(parte, instrumento.estira_cada)
        interpretada += [replace(e, frecuencia=e.frecuencia * 2 ** instrumento.octavas)
                         for e in parte] if instrumento.octavas else parte
    return interpretada


def ligar(partitura):
    """Alarga cada nota suelta hasta la siguiente si casi la toca; los acordes quedan igual."""
    notas = sorted(partitura, key=lambda evento: evento.inicio)
    ligadas = []
    for i, nota in enumerate(notas):
        antes = nota.inicio - notas[i - 1].inicio if i else math.inf
        despues = notas[i + 1].inicio - nota.inicio if i + 1 < len(notas) else math.inf
        if min(antes, despues) > ACORDE and despues - nota.duracion < HUECO_LIGADO:
            nota = replace(nota, duracion=despues)
        ligadas.append(nota)
    return ligadas
