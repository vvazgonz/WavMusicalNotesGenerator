import argparse
import random
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.io.wavfile import write
from scipy.signal import butter, sosfilt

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


# --- Instrumentos ----------------------------------------------------------
# Cada forma de onda recibe la frecuencia y los instantes de muestreo.

def onda_senoidal(frecuencia, t):
    return np.sin(2 * np.pi * frecuencia * t)


def onda_aditiva(frecuencia, t):
    pesos = [1, 0.5, 0.25, 0.12]
    onda = sum(p * onda_senoidal(n * frecuencia, t) for n, p in enumerate(pesos, 1))
    return onda / sum(pesos)


def ruido(cantidad):
    # Semilla fija: el mismo golpe suena siempre igual y la pieza es reproducible.
    return np.random.default_rng(0).uniform(-1, 1, cantidad)


def cuerda_pulsada(frecuencia, t):
    """Karplus-Strong: un ciclo de ruido que se repite y se suaviza en cada vuelta."""
    samplerate = 1 / (t[1] - t[0])
    periodo = round(samplerate / frecuencia - 0.5)  # el promedio retrasa media muestra
    ciclo = ruido(periodo)
    ciclo = np.mean([np.roll(ciclo, i) for i in range(12)], axis=0)  # ataque menos áspero
    ciclo -= ciclo.mean()
    ciclo /= np.abs(ciclo).max()

    ciclos = [ciclo]
    borde = 0.0  # última muestra de dos ciclos atrás
    for _ in range(len(t) // periodo):
        previo = ciclos[-1]
        ciclos.append(0.995 * 0.5 * (previo + np.concatenate(([borde], previo[:-1]))))
        borde = previo[-1]
    return np.concatenate(ciclos)[:len(t)]


def golpe_bombo(frecuencia, t):
    """Tono que cae rápidamente hasta la frecuencia dada."""
    barrido, caida = 120, 0.03  # Hz extra al inicio y segundos que tarda en caer
    vueltas = frecuencia * t + barrido * caida * (1 - np.exp(-t / caida))
    return np.sin(2 * np.pi * vueltas)


def golpe_caja(frecuencia, t):
    return 0.6 * ruido(len(t)) + 0.4 * onda_senoidal(frecuencia, t) * np.exp(-t / 0.05)


def golpe_platillo(frecuencia, t):
    """Ruido por encima de la frecuencia dada."""
    samplerate = 1 / (t[1] - t[0])
    return sosfilt(butter(4, frecuencia, "highpass", fs=samplerate, output="sos"), ruido(len(t)))


@dataclass(frozen=True)
class Instrumento:
    onda: Callable
    adsr: ADSR
    volumen: float


INSTRUMENTOS = {
    "senoidal": Instrumento(onda_senoidal, ADSR(0.01, 0.08, 0.6, 0.12), 0.6),
    "teclado": Instrumento(onda_aditiva, ADSR(0.03, 0.3, 0.6, 0.25), 0.3),
    "bajo": Instrumento(cuerda_pulsada, ADSR(0.003, 0.1, 0.9, 0.08), 0.8),
    "bombo": Instrumento(golpe_bombo, ADSR(0.002, 0.22, 0, 0.02), 0.9),
    "caja": Instrumento(golpe_caja, ADSR(0.001, 0.15, 0, 0.02), 0.5),
    "platillo": Instrumento(golpe_platillo, ADSR(0.001, 0.05, 0, 0.02), 0.2),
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

# Acompañamiento: cada pieza elige un patrón por voz y lo repite en cada compás.
PATRONES_ACORDES = [  # (pulso, duración)
    [(0, 4)],
    [(0, 2), (2, 2)],
    [(0, 1.5), (1.5, 2.5)],
    [(1, 1), (3, 1)],
]
PATRONES_BAJO = [  # (pulso, duración, grados sobre la fundamental: 4 es la quinta)
    [(0, 2, 0), (2, 2, 4)],
    [(0, 1.5, 0), (1.5, 0.5, 0), (2, 1, 4), (3, 1, 0)],
    [(0, 1, 0), (1, 1, 0), (2, 1, 4), (3, 1, 7)],
]
PATRONES_BOMBO = [[0, 2], [0, 2, 2.5], [0, 1.5, 2]]
PASOS_PLATILLO = [0.5, 1]
# Hz de cada golpe: tono final del bombo, cuerpo de la caja, corte del platillo.
BATERIA = {"bombo": 50, "caja": 180, "platillo": 7000}
ACORDE_MAS_GRAVE = 130  # Hz; la nota inferior queda en la octava que empieza aquí
BAJO_MAS_GRAVE = 55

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

    def evento(self, pulso, duracion, frecuencia, intensidad, instrumento):
        """Crea un evento a partir de tiempos en pulsos."""
        segundos = 60 / self.tempo
        return Evento(pulso * segundos, duracion * segundos, frecuencia, intensidad, instrumento)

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
    partitura = []

    def tocar(pulso, duracion, grado, intensidad):
        # Se suelta un poco antes para separar las notas.
        partitura.append(plan.evento(pulso, 0.9 * duracion, plan.frecuencia(grado),
                                     intensidad, "senoidal"))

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


def llevar_a_octava(plan, grado, minimo):
    """Lleva el grado a la octava que empieza en la frecuencia mínima."""
    while plan.frecuencia(grado) >= 2 * minimo:
        grado -= 7
    while plan.frecuencia(grado) < minimo:
        grado += 7
    return grado


def enlazar_acordes(plan):
    """Elige para cada acorde la inversión que menos mueve las voces."""
    enlazados = []
    for acorde in plan.acordes:
        inversiones = []
        for intervalos in ([0, 2, 4], [2, 4, 7], [4, 7, 9]):
            grave = llevar_a_octava(plan, acorde + intervalos[0], ACORDE_MAS_GRAVE)
            inversiones.append([grave + i - intervalos[0] for i in intervalos])
        if enlazados:
            previo = enlazados[-1]
            elegida = min(inversiones, key=lambda v: sum(abs(a - b) for a, b in zip(v, previo)))
        else:
            elegida = inversiones[0]
        enlazados.append(elegida)
    return enlazados


def componer_acordes(rng, plan):
    patron = rng.choice(PATRONES_ACORDES)
    partitura = []
    for compas, grados in enumerate(enlazar_acordes(plan)):
        es_final = compas == len(plan.acordes) - 1
        for pulso, duracion in [(0, PULSOS_POR_COMPAS)] if es_final else patron:
            for grado in grados:
                partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                             plan.frecuencia(grado), 0.9, "teclado"))
    return partitura


def componer_bajo(rng, plan):
    patron = rng.choice(PATRONES_BAJO)
    partitura = []
    for compas, acorde in enumerate(plan.acordes):
        es_final = compas == len(plan.acordes) - 1
        fundamental = llevar_a_octava(plan, acorde, BAJO_MAS_GRAVE)
        for pulso, duracion, intervalo in [(0, PULSOS_POR_COMPAS, 0)] if es_final else patron:
            partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                         plan.frecuencia(fundamental + intervalo),
                                         0.85 if pulso else 1.0, "bajo"))
    return partitura


def componer_bateria(rng, plan):
    bombo = rng.choice(PATRONES_BOMBO)
    paso = rng.choice(PASOS_PLATILLO)
    platillo = [i * paso for i in range(round(PULSOS_POR_COMPAS / paso))]
    partitura = []

    def golpear(pieza, pulso, intensidad):
        partitura.append(plan.evento(pulso, 0.5, BATERIA[pieza], intensidad, pieza))

    compases = len(plan.acordes) - 1
    for compas in range(compases):
        inicio = compas * PULSOS_POR_COMPAS
        # Un redoble en el último pulso anuncia el final.
        redoble = [3.25, 3.5, 3.75] if compas == compases - 1 else []
        for pulso in bombo:
            golpear("bombo", inicio + pulso, 0.8 if pulso % 1 else 1.0)
        for pulso in [1, 3] + redoble:
            golpear("caja", inicio + pulso, 0.7 if pulso % 1 else 1.0)
        for pulso in platillo:
            golpear("platillo", inicio + pulso, 0.6 if pulso % 1 else 1.0)
    golpear("bombo", compases * PULSOS_POR_COMPAS, 1.0)
    return partitura


# La melodía va primero para que cada semilla conserve la suya al añadir voces.
VOCES = {
    "melodia": componer_melodia,
    "acordes": componer_acordes,
    "bajo": componer_bajo,
    "bateria": componer_bateria,
}


def componer_pieza(rng, plan, voces=tuple(VOCES)):
    # Se componen todas aunque se pidan algunas, para que aisladas suenen igual.
    partes = {nombre: componer(rng, plan) for nombre, componer in VOCES.items()}
    return [evento for nombre in VOCES if nombre in voces for evento in partes[nombre]]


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
    instrumento = INSTRUMENTOS[evento.instrumento]
    adsr = instrumento.adsr
    total = evento.duracion + adsr.relajacion
    t = np.arange(int(np.ceil(total * samplerate)) + 1) / samplerate
    onda = instrumento.onda(evento.frecuencia, t)
    return evento.intensidad * instrumento.volumen * onda * adsr.envolvente(t, evento.duracion)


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
    parser = argparse.ArgumentParser(description="Genera música al azar en WAV.")
    parser.add_argument("--semilla", type=int, help="repite una pieza anterior")
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala de la melodía, o la serie armónica del programa original; "
                             "por defecto, mayor o menor al azar")
    parser.add_argument("--voces", nargs="+", choices=VOCES,
                        help="voces que suenan; por defecto, todas")
    parser.add_argument("--salida", default="melodia_generada.wav", help="archivo WAV de salida")
    args = parser.parse_args()
    if args.modo == "armonicos" and args.voces:
        parser.error("--voces no se puede usar con --modo armonicos, que solo tiene melodía")

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        partitura = componer_armonicos(rng)
    else:
        plan = planificar(rng, args.modo)
        print(plan)
        partitura = componer_pieza(rng, plan, args.voces or VOCES)
    write(args.salida, SAMPLERATE, a_int16(mezclar(partitura)))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
