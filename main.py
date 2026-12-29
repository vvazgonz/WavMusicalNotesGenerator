import argparse
import random
from dataclasses import dataclass

import numpy as np
from scipy.io.wavfile import write

SAMPLERATE = 44100


@dataclass(frozen=True)
class Evento:
    """Una nota de la partitura. Los tiempos van en segundos."""
    inicio: float
    duracion: float  # tiempo hasta soltar la nota; la relajación suena después
    frecuencia: float
    intensidad: float = 1.0  # de 0 a 1
    instrumento: str = "senoidal"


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


def onda_senoidal(frecuencia, t):
    return np.sin(2 * np.pi * frecuencia * t)


# Cada instrumento es una forma de onda y su envolvente.
INSTRUMENTOS = {
    "senoidal": (onda_senoidal, ADSR(0.01, 0.08, 0.6, 0.12)),
}


# --- Composición -----------------------------------------------------------

NOTAS = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
DO_CENTRAL = 440 * 2 ** (-9 / 12)

# Semitonos de cada grado respecto a la tónica.
ESCALAS = {
    "mayor": [0, 2, 4, 5, 7, 9, 11],
    "menor": [0, 2, 3, 5, 7, 8, 10],
}

# Un acorde por compás, como grado de la escala (0 es la tónica).
PROGRESIONES = {
    "mayor": [[0, 4, 5, 3], [0, 5, 3, 4], [0, 3, 1, 4], [5, 3, 0, 4]],
    "menor": [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 4], [0, 5, 3, 4]],
}
ROMANOS = {
    "mayor": ["I", "ii", "iii", "IV", "V", "vi", "vii°"],
    "menor": ["i", "ii°", "III", "iv", "v", "VI", "VII"],
}

PULSOS_POR_COMPAS = 4
# Cada célula dura dos pulsos: empieza en tiempo fuerte y dos llenan un compás.
CELULAS = [[1, 1], [0.5, 0.5, 1], [1, 0.5, 0.5], [1.5, 0.5], [0.5, 0.5, 0.5, 0.5], [2]]
PESOS_CELULAS = [4, 3, 3, 2, 2, 1]
PROB_SILENCIO = 0.12

GRADOS_MELODIA = range(-2, 10)  # desde algo por debajo de la tónica hasta la décima
PESOS_INTERVALO = [1, 6, 3, 1.5, 1]  # según los grados de distancia: 0, 1, 2, 3, 4
SALTO_GRANDE = 3


@dataclass(frozen=True)
class Plan:
    """Lo que comparten todas las voces de una pieza."""
    tonica: int  # semitonos sobre Do
    modo: str
    tempo: int  # pulsos por minuto
    acordes: list  # grado del acorde de cada compás

    def frecuencia(self, grado):
        octava, posicion = divmod(grado, 7)
        semitonos = self.tonica + 12 * octava + ESCALAS[self.modo][posicion]
        return DO_CENTRAL * 2 ** (semitonos / 12)

    def __str__(self):
        acordes = " ".join(ROMANOS[self.modo][a] for a in self.acordes)
        return f"{NOTAS[self.tonica]} {self.modo}, {self.tempo} ppm, acordes: {acordes}"


def planificar(rng, modo=None, compases=8):
    # El modo se sortea siempre, para que fijarlo no altere el resto del azar.
    sorteado = rng.choice(list(ESCALAS))
    modo = modo or sorteado
    progresion = rng.choice(PROGRESIONES[modo])
    acordes = [progresion[i % len(progresion)] for i in range(compases)]
    # Un compás extra de tónica para que la pieza termine resuelta.
    return Plan(rng.randrange(12), modo, rng.randint(84, 126), acordes + [0])


def es_del_acorde(grado, acorde):
    return (grado - acorde) % 7 in (0, 2, 4)


def elegir_grado(rng, candidatos, anterior, salto):
    """Favorece los pasos cortos y, tras un salto grande, volver hacia atrás."""
    pesos = []
    for grado in candidatos:
        paso = grado - anterior
        peso = PESOS_INTERVALO[abs(paso)] if abs(paso) < len(PESOS_INTERVALO) else 0.1
        if abs(salto) >= SALTO_GRANDE and paso * salto < 0:
            peso *= 4
        pesos.append(peso)
    return rng.choices(candidatos, pesos)[0]


def componer_melodia(rng, plan):
    segundos = 60 / plan.tempo
    partitura = []

    def tocar(pulso, duracion, grado, intensidad):
        # Se suelta un poco antes para separar las notas.
        partitura.append(Evento(pulso * segundos, 0.9 * duracion * segundos,
                                plan.frecuencia(grado), intensidad))

    anterior, salto = rng.choice([0, 2, 4]), 0
    for compas, acorde in enumerate(plan.acordes[:-1]):
        del_acorde = [g for g in GRADOS_MELODIA if es_del_acorde(g, acorde)]
        for mitad in range(2):
            pulso = compas * PULSOS_POR_COMPAS + 2 * mitad
            for i, duracion in enumerate(rng.choices(CELULAS, PESOS_CELULAS)[0]):
                fuerte = i == 0
                if fuerte or rng.random() >= PROB_SILENCIO:
                    candidatos = del_acorde if fuerte else GRADOS_MELODIA
                    grado = elegir_grado(rng, candidatos, anterior, salto)
                    intensidad = 0.7 if not fuerte else 0.85 if mitad else 1.0
                    tocar(pulso, duracion, grado, intensidad)
                    anterior, salto = grado, grado - anterior
                pulso += duracion

    final = min((0, 7), key=lambda g: abs(g - anterior))
    tocar((len(plan.acordes) - 1) * PULSOS_POR_COMPAS, PULSOS_POR_COMPAS, final, 1.0)
    return partitura


def componer_armonicos(rng, cantidad=50, duracion=0.35):
    """Melodía al azar sobre los armónicos 1 a 9 de una misma fundamental."""
    base = rng.uniform(300, 440)
    frecuencias = []
    for armonico in range(1, 10):
        frecuencia = base * armonico / 2
        if frecuencia > 1000:
            frecuencia /= 2
        frecuencias.append(frecuencia)

    partitura = []
    ultima = None
    for i in range(cantidad):
        # Dos armónicos pueden dar la misma nota al bajarlos de octava.
        opciones = [f for f in frecuencias if ultima is None or not np.isclose(f, ultima)]
        ultima = rng.choice(opciones)
        partitura.append(Evento(i * duracion, duracion, ultima))
    return partitura


# --- Sonido ----------------------------------------------------------------

def sintetizar(evento, samplerate=SAMPLERATE):
    forma_de_onda, adsr = INSTRUMENTOS[evento.instrumento]
    total = evento.duracion + adsr.relajacion
    t = np.arange(int(np.ceil(total * samplerate)) + 1) / samplerate
    onda = forma_de_onda(evento.frecuencia, t)
    return evento.intensidad * onda * adsr.envolvente(t, evento.duracion)


def mezclar(partitura, samplerate=SAMPLERATE):
    """Suma todos los eventos en una pista float; pueden solaparse."""
    ondas = [(round(e.inicio * samplerate), sintetizar(e, samplerate)) for e in partitura]
    pista = np.zeros(max((inicio + len(onda) for inicio, onda in ondas), default=0))
    for inicio, onda in ondas:
        pista[inicio:inicio + len(onda)] += onda
    return pista


def a_int16(pista, pico=0.8):
    """Normaliza la mezcla completa y la convierte una sola vez."""
    maximo = np.max(np.abs(pista), initial=0)
    if maximo > 0:
        pista = pista * (pico / maximo)
    return np.int16(np.round(pista * 32767))


def main():
    parser = argparse.ArgumentParser(description="Genera una melodía al azar en WAV.")
    parser.add_argument("--semilla", type=int, help="repite una melodía anterior")
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala de la melodía, o la serie armónica del programa original; "
                             "por defecto, mayor o menor al azar")
    parser.add_argument("--salida", default="melodia_generada.wav", help="archivo WAV de salida")
    args = parser.parse_args()

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        partitura = componer_armonicos(rng)
    else:
        plan = planificar(rng, args.modo)
        print(plan)
        partitura = componer_melodia(rng, plan)
    write(args.salida, SAMPLERATE, a_int16(mezclar(partitura)))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
