"""Las notas de una pieza, sin nada de sonido."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Evento:
    """Una nota de la partitura. Los tiempos van en segundos."""
    inicio: float
    duracion: float  # tiempo hasta soltar la nota; la relajación suena después
    frecuencia: float
    intensidad: float = 1.0  # de 0 a 1
    instrumento: str = ""  # se asigna al repartir las voces
    voz: str = ""
