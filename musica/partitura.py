"""Las notas de una pieza, sin nada de sonido."""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Evento:
    """Una nota de la partitura. Los tiempos van en segundos."""
    inicio: float
    duracion: float  # tiempo hasta soltar la nota; la relajación suena después
    frecuencia: float
    intensidad: float = 1.0  # de 0 a 1
    instrumento: str = ""  # se asigna al repartir las voces
    voz: str = ""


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


def asignar_instrumento(partitura, nombre, orquesta):
    """Da la voz a un instrumento, bajándola entera de octava si queda muy aguda."""
    instrumento = orquesta.instrumentos[nombre]
    octavas = 0
    mas_aguda = max((evento.frecuencia for evento in partitura), default=0)
    while mas_aguda / 2 ** octavas > instrumento.nota_mas_aguda:
        octavas += 1
    return [replace(evento, instrumento=nombre, frecuencia=evento.frecuencia / 2 ** octavas)
            for evento in partitura]
