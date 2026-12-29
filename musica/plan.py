"""Plan de la pieza: tonalidad, tempo y acordes que comparten todas las voces."""

from dataclasses import dataclass

from .estilos import (
    COMPASES_POR_SECCION, ESCALAS, ESTILOS, Estilo, FORMA, PULSOS_POR_COMPAS, ROMANOS,
)
from .partitura import Evento

NOTAS = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
DO_CENTRAL = 440 * 2 ** (-9 / 12)


@dataclass(frozen=True)
class Plan:
    """Lo que comparten todas las voces de una pieza."""
    tonica: int  # semitonos sobre Do
    estilo: Estilo
    modo: str
    tempo: int  # pulsos por minuto
    acordes: list  # grado del acorde de cada compás; el último es el cierre

    def frecuencia(self, grado):
        octava, posicion = divmod(grado, 7)
        semitonos = self.tonica + 12 * octava + ESCALAS[self.modo][posicion]
        return DO_CENTRAL * 2 ** (semitonos / 12)

    def con_swing(self, pulso):
        """Retrasa un poco la segunda semicorchea de cada corchea."""
        swing = self.estilo.swing
        corchea, resto = divmod(2 * pulso, 1)
        if resto < 0.5:
            return (corchea + 2 * resto * swing) / 2
        return (corchea + swing + (2 * resto - 1) * (1 - swing)) / 2

    def evento(self, pulso, duracion, frecuencia, intensidad, instrumento=""):
        """Crea un evento a partir de tiempos en pulsos."""
        segundos = 60 / self.tempo
        if self.estilo.swing != 0.5:
            inicio = self.con_swing(pulso)
            pulso, duracion = inicio, self.con_swing(pulso + duracion) - inicio
        return Evento(pulso * segundos, duracion * segundos, frecuencia, intensidad, instrumento)

    def seccion_de(self, evento):
        """Letra de la sección en que empieza el evento; vacía en el compás de cierre."""
        compas = int(evento.inicio * self.tempo / 60 / PULSOS_POR_COMPAS + 1e-6)
        return FORMA[compas // COMPASES_POR_SECCION:][:1]

    def acordes_de(self, seccion):
        inicio = seccion * COMPASES_POR_SECCION
        return self.acordes[inicio:inicio + COMPASES_POR_SECCION]

    def __str__(self):
        partes = [f"{NOTAS[self.tonica]} {self.modo}, {self.tempo} ppm, forma {'-'.join(FORMA)}"]
        for letra in sorted(set(FORMA)):
            acordes = self.acordes_de(FORMA.index(letra))
            partes.append(f"{letra}: " + " ".join(ROMANOS[self.modo][a] for a in acordes))
        return " | ".join(partes)


def planificar(rng, modo=None, estilo=ESTILOS["pop"]):
    # El modo se sortea siempre, para que fijarlo no altere el resto del azar.
    sorteado = rng.choice(list(estilo.progresiones))
    modo = modo or sorteado
    progresion_a = rng.choice(estilo.progresiones[modo])
    tonica, tempo = rng.randrange(12), rng.randint(*estilo.tempo)
    progresion_b = rng.choice([p for p in estilo.progresiones[modo] if p != progresion_a])
    progresiones = {"A": progresion_a, "B": progresion_b}
    acordes = [acorde for letra in FORMA for acorde in progresiones[letra]]
    # Un compás extra de tónica para que la pieza termine resuelta.
    return Plan(tonica, estilo, modo, tempo, acordes + [0])
