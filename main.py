import argparse
import math
import random
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np
from scipy.io.wavfile import write
from scipy.signal import butter, fftconvolve, sosfilt

SAMPLERATE = 44100
CARPETA = Path(__file__).parent


@dataclass(frozen=True)
class Evento:
    """Una nota de la partitura. Los tiempos van en segundos."""
    inicio: float
    duracion: float  # tiempo hasta soltar la nota; la relajación suena después
    frecuencia: float
    intensidad: float = 1.0  # de 0 a 1
    instrumento: str = ""  # se asigna al repartir las voces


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


def onda_fm(frecuencia, t):
    """Piano eléctrico: brillante al atacar, más suave después y con vibrato al sostener."""
    velocidad, profundidad = 5.5, 0.004  # Hz del vibrato y desviación relativa del tono
    vibrato = np.interp(t, [0.25, 0.6], [0, 1]) * onda_senoidal(velocidad, t)
    fase = 2 * np.pi * frecuencia * t + frecuencia * profundidad / velocidad * vibrato
    brillo = 0.4 + 1.2 * np.exp(-t / 0.15)
    return np.sin(fase + brillo * np.sin(fase))


def onda_saxofon(frecuencia, t):
    """Armónicos moldeados por el cuerpo del saxofón, con soplo, vibrato y ataque deslizado."""
    samplerate = 1 / (t[1] - t[0])
    # El tono entra algo bajo y sube hasta la nota; el vibrato llega al sostenerla.
    desvio, subida = 0.025, 0.035
    velocidad, profundidad = 5.2, 0.007
    vibrato = np.interp(t, [0.25, 0.6], [0, 1]) * onda_senoidal(velocidad, t)
    fase = 2 * np.pi * frecuencia * (t - desvio * subida * (1 - np.exp(-t / subida)))
    fase += frecuencia * profundidad / velocidad * vibrato

    # Los agudos tardan más en aparecer y se relajan un poco tras el ataque.
    brillo = (1 - np.exp(-t / 0.02)) * (0.9 + 0.1 * np.exp(-t / 0.2))
    onda = np.zeros(len(t))
    for n in range(1, min(24, int(9000 / frecuencia)) + 1):
        f = n * frecuencia
        # Resonancias fijas en Hz: dan el color nasal sea cual sea la nota.
        cuerpo = (0.35 + np.exp(-((f - 650) / 350) ** 2)
                  + 0.8 * np.exp(-((f - 1500) / 500) ** 2)
                  + 0.35 * np.exp(-((f - 2900) / 700) ** 2))
        onda += cuerpo / n ** 0.7 * brillo ** (0.5 * n) * np.sin(n * fase)
    onda /= np.abs(onda).max()

    filtro = butter(2, [1000, 6000], "bandpass", fs=samplerate, output="sos")
    soplo = sosfilt(filtro, ruido(len(t))) * (0.04 + 0.15 * np.exp(-t / 0.04))
    return onda + soplo


def ruido(cantidad, semilla=0):
    # Semilla fija: el mismo golpe suena siempre igual y la pieza es reproducible.
    return np.random.default_rng(semilla).uniform(-1, 1, cantidad)


def cuerda_pulsada(frecuencia, t):
    """Karplus-Strong: un ciclo de ruido que se repite y se suaviza en cada vuelta."""
    samplerate = 1 / (t[1] - t[0])
    periodo = round(samplerate / frecuencia - 0.5)  # el promedio retrasa media muestra
    # El ciclo tiene un número entero de muestras: se lee algo más rápido o lento para afinar.
    lectura = np.arange(len(t)) * frecuencia * (periodo + 0.5) / samplerate
    ciclo = ruido(periodo)
    ciclo = np.mean([np.roll(ciclo, i) for i in range(12)], axis=0)  # ataque menos áspero
    ciclo -= ciclo.mean()
    ciclo /= np.abs(ciclo).max()

    ciclos = [ciclo]
    borde = 0.0  # última muestra de dos ciclos atrás
    for _ in range(int(lectura[-1]) // periodo + 1):
        previo = ciclos[-1]
        ciclos.append(0.995 * 0.5 * (previo + np.concatenate(([borde], previo[:-1]))))
        borde = previo[-1]
    onda = np.concatenate(ciclos)
    return np.interp(lectura, np.arange(len(onda)), onda)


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


def onda_rhodes(frecuencia, t):
    """Piano eléctrico Rhodes: lámina que se apaga, con un tintineo breve al golpearla."""
    fase = 2 * np.pi * frecuencia * t
    calidez = 0.45 + 0.9 * np.exp(-t / 0.35)
    lamina = np.sin(fase + calidez * np.sin(fase)) * np.exp(-t / 1.8)
    tintineo = np.sin(fase + 0.6 * np.sin(14 * fase)) - np.sin(fase)
    return lamina + 0.5 * tintineo * np.exp(-t / 0.06)


def bajo_electrico(frecuencia, t):
    """Cuerda pulsada con el dedo: los armónicos agudos se apagan antes."""
    pulsacion = 0.22  # punto de la cuerda donde se toca; decide qué armónicos suenan
    onda = sum(np.sin(np.pi * n * pulsacion) / n * np.exp(-t * (0.7 + 0.9 * n))
               * onda_senoidal(n * frecuencia, t) for n in range(1, 13))
    return np.tanh(1.6 * onda)


FORMANTES = {  # Hz, ancho y peso de cada resonancia de la boca
    "u": [(370, 110, 1), (900, 140, 0.35), (2700, 250, 0.05)],
    "a": [(800, 160, 1), (1250, 200, 0.7), (2900, 300, 0.25)],
}


def boca(vocal, f):
    """Cuánto deja pasar la boca a cada frecuencia al cantar una vocal."""
    return 0.04 + sum(peso * np.exp(-0.5 * ((f - centro) / ancho) ** 2)
                      for centro, ancho, peso in FORMANTES[vocal])


def onda_voz(frecuencia, t):
    """Voz sin letra: cada nota se abre de una «u» a una «a», con vibrato y algo de aire."""
    velocidad, profundidad = 5.6, 0.008
    vibrato = np.interp(t, [0.2, 0.55], [0, 1]) * onda_senoidal(velocidad, t)
    fase = 2 * np.pi * frecuencia * t + frecuencia * profundidad / velocidad * vibrato
    apertura = np.interp(t, [0.02, 0.11], [0, 1])

    onda = np.zeros(len(t))
    for n in range(1, int(7000 / frecuencia) + 1):
        f = n * frecuencia
        # La fundamental se refuerza: una voz suave la conserva en todo el registro.
        base = 0.5 if n == 1 else 0
        peso = (1 - apertura) * boca("u", f) + apertura * boca("a", f) + base
        onda += peso / n ** 0.8 * np.sin(n * fase)
    onda /= np.abs(onda).max()

    filtro = butter(2, [1500, 6000], "bandpass", fs=1 / (t[1] - t[0]), output="sos")
    return onda + 0.03 * sosfilt(filtro, ruido(len(t)))


def onda_coro(frecuencia, t):
    """Cuatro cantantes a la vez, cada uno con su desafinación y su vibrato."""
    ciclo = np.arange(2049) / 2048
    voz = np.zeros(len(ciclo))
    for n in range(1, int(6000 / frecuencia) + 1):
        peso = boca("a", n * frecuencia) + (0.6 if n == 1 else 0)
        voz += peso / n * np.sin(2 * np.pi * n * ciclo)
    voz /= np.abs(voz).max()

    coro = np.zeros(len(t))
    cantantes = [(-9, 4.7, 0.0), (-3, 5.2, 0.3), (4, 5.6, 0.55), (9, 6.0, 0.8)]
    for centesimas, velocidad, desfase in cantantes:
        propia = frecuencia * 2 ** (centesimas / 1200)
        vibrato = propia * 0.005 / (2 * np.pi * velocidad) * np.sin(
            2 * np.pi * (velocidad * t + desfase))
        coro += np.interp((propia * t + vibrato + desfase) % 1, ciclo, voz)
    return coro / len(cantantes)


def sintetizador(frecuencia, t):
    """Diente de sierra con un filtro que se cierra tras cada ataque."""
    corte = frecuencia * (3.5 + 12 * np.exp(-t / 0.12))
    onda = np.zeros(len(t))
    for n in range(1, min(24, int(10000 / frecuencia)) + 1):
        onda += onda_senoidal(n * frecuencia, t) / n / (1 + (n * frecuencia / corte) ** 4)
    return onda / 1.6


def golpe_palmada(frecuencia, t):
    """Palmada electrónica: tres chasquidos casi juntos y una cola de ruido."""
    banda = [5 * frecuencia, 15 * frecuencia]  # la frecuencia de la caja es la de su cuerpo grave
    filtro = butter(2, banda, "bandpass", fs=1 / (t[1] - t[0]), output="sos")
    chasquidos = sum(np.where(t >= d, np.exp(-np.maximum(t - d, 0) / 0.004), 0)
                     for d in (0, 0.011, 0.022))
    cola = np.where(t >= 0.03, np.exp(-np.maximum(t - 0.03, 0) / 0.07), 0)
    return 1.6 * sosfilt(filtro, ruido(len(t))) * (chasquidos + cola)


def golpe_caja_seca(frecuencia, t):
    """Caja afinada y apagada: dos modos del parche y bordonera breve."""
    parche = (onda_senoidal(frecuencia, t) + 0.6 * onda_senoidal(1.7 * frecuencia, t))
    filtro = butter(2, [1200, 8000], "bandpass", fs=1 / (t[1] - t[0]), output="sos")
    return 0.45 * parche * np.exp(-t / 0.045) + 0.8 * sosfilt(filtro, ruido(len(t)))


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


# Formas de onda disponibles para los instrumentos del archivo TOML.
ONDAS = {
    "senoidal": onda_senoidal,
    "aditiva": onda_aditiva,
    "fm": onda_fm,
    "saxofon": onda_saxofon,
    "cuerda": cuerda_pulsada,
    "bombo": golpe_bombo,
    "caja": golpe_caja,
    "platillo": golpe_platillo,
    "rhodes": onda_rhodes,
    "bajo_electrico": bajo_electrico,
    "voz": onda_voz,
    "coro": onda_coro,
    "sintetizador": sintetizador,
    "palmada": golpe_palmada,
    "caja_seca": golpe_caja_seca,
}

# El del programa original, que no depende del archivo.
SENOIDAL = Instrumento(onda_senoidal, ADSR(0.01, 0.08, 0.6, 0.12), 0.6)


@dataclass(frozen=True)
class Orquesta:
    instrumentos: dict  # nombre -> Instrumento
    voces: dict  # voz -> nombre del instrumento que la toca


CAMPOS_ADSR = [campo.name for campo in fields(ADSR)]
CAMPOS_OPCIONALES = ["paneo", "reverberacion", "soltura", "nota_mas_aguda", "tremolo",
                      "catedral", "bombeo"]
LIMITES = {"sostenido": (0, 1), "paneo": (-1, 1), "nota_mas_aguda": (20, math.inf),
           "tremolo": (0, 1), "bombeo": (0, 1)}


def leer_instrumento(nombre, datos):
    if not isinstance(datos, dict):
        raise ValueError(f"'{nombre}' debe ser una tabla [instrumentos.{nombre}]")
    obligatorios = ["onda", *CAMPOS_ADSR, "volumen"]
    if faltan := [campo for campo in obligatorios if campo not in datos]:
        raise ValueError(f"a '{nombre}' le falta: {', '.join(faltan)}")
    if sobran := [campo for campo in datos if campo not in obligatorios + CAMPOS_OPCIONALES]:
        raise ValueError(f"'{nombre}' tiene campos desconocidos: {', '.join(sobran)}")
    if datos["onda"] not in list(ONDAS):
        raise ValueError(f"'{nombre}' usa la onda desconocida {datos['onda']!r}; "
                         f"hay: {', '.join(ONDAS)}")
    numeros = {campo: valor for campo, valor in datos.items() if campo != "onda"}
    for campo, valor in numeros.items():
        minimo, maximo = LIMITES.get(campo, (0, math.inf))
        if type(valor) not in (int, float) or not minimo <= valor <= maximo:
            rango = f"entre {minimo} y {maximo}" if maximo < math.inf else f"desde {minimo}"
            raise ValueError(f"'{campo}' de '{nombre}' debe ser un número {rango}")
    adsr = ADSR(**{campo: numeros.pop(campo) for campo in CAMPOS_ADSR})
    return Instrumento(ONDAS[datos["onda"]], adsr, **numeros)


def cargar_orquesta(ruta, solista=None, coro=None):
    """Lee los instrumentos y qué voz toca cada uno.

    El solista sustituye al de la melodía; coro lo activa o lo quita, o None deja lo del archivo.
    """
    with open(ruta, "rb") as archivo:
        datos = tomllib.load(archivo)
    if sobran := [tabla for tabla in datos if tabla not in ("voces", "instrumentos")]:
        raise ValueError(f"secciones desconocidas: {', '.join(sobran)}")
    for tabla in ("voces", "instrumentos"):
        if not isinstance(datos.get(tabla, {}), dict):
            raise ValueError(f"'{tabla}' debe ser una tabla")
    instrumentos = {nombre: leer_instrumento(nombre, valores)
                    for nombre, valores in datos.get("instrumentos", {}).items()}
    voces = dict(datos.get("voces", {}))
    if solista:
        voces["melodia"] = solista
        voces.pop("contraste", None)
    if coro:
        voces.setdefault("coro", "coro")
    elif coro is False:
        voces.pop("coro", None)
    for voz, nombre in voces.items():
        if voz not in VOCES_AFINADAS:
            raise ValueError(f"voz desconocida '{voz}'; se asignan: {', '.join(VOCES_AFINADAS)}")
        if nombre not in list(instrumentos):
            raise ValueError(f"no existe el instrumento {nombre!r} para la voz '{voz}'; "
                             f"hay: {', '.join(instrumentos)}")
    return Orquesta(instrumentos, voces)


# --- Composición -----------------------------------------------------------

NOTAS = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
DO_CENTRAL = 440 * 2 ** (-9 / 12)

# Semitonos de cada grado respecto a la tónica.
ESCALAS = {
    "mayor": [0, 2, 4, 5, 7, 9, 11],
    "menor": [0, 2, 3, 5, 7, 8, 10],
    "dorico": [0, 2, 3, 5, 7, 9, 10],
    "eolico": [0, 2, 3, 5, 7, 8, 10],  # como la menor, pero con acordes de séptima
}

ROMANOS = {
    "mayor": ["I", "ii", "iii", "IV", "V", "vi", "vii°"],
    "menor": ["i", "ii°", "III", "iv", "v", "VI", "VII"],
    "dorico": ["i7", "ii7", "IIImaj7", "IV7", "v7", "viø7", "VIImaj7"],
    "eolico": ["i7", "iiø7", "IIImaj7", "iv7", "v7", "VImaj7", "VII7"],
}

PULSOS_POR_COMPAS = 4
COMPASES_POR_SECCION = 4
FORMA = "AABA"
APROXIMACION = "aproximación"  # en el bajo: nota vecina de la fundamental siguiente


@dataclass(frozen=True)
class Estilo:
    """Vocabulario del que sortea cada pieza. Los tiempos van en pulsos."""
    instrumentos: str  # archivo de instrumentos por defecto
    progresiones: dict  # modo -> progresiones; un grado de la escala por compás (0 es la tónica)
    tempo: tuple
    tonos: tuple  # grados sobre la fundamental que la melodía trata como del acorde
    voces_acorde: tuple  # los que toca el acompañamiento
    # Cada célula dura dos pulsos: empieza en tiempo fuerte y dos llenan un compás.
    celulas: list
    pesos_celulas: list
    prob_silencio: float
    # Cada voz elige un patrón para las secciones A y otro para la B.
    acordes: list  # (pulso, duración)
    bajo: list  # (pulso, duración, grados sobre la fundamental: 4 es la quinta)
    bombo: list
    caja: list
    platillo: list
    arpegio: tuple = ()  # (pulso, nota del acorde contando desde la más grave)
    caja_debil: float = 0.7  # fuerza de los golpes de caja fuera del pulso
    swing: float = 0.5  # punto de la corchea en que cae la segunda semicorchea; 0.5 es recto


CORCHEAS = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]

ESTILOS = {
    "pop": Estilo(
        instrumentos="instrumentos.toml",
        progresiones={
            "mayor": [[0, 4, 5, 3], [0, 5, 3, 4], [0, 3, 1, 4], [5, 3, 0, 4]],
            "menor": [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 4], [0, 5, 3, 4]],
        },
        tempo=(84, 126),
        tonos=(0, 2, 4),
        voces_acorde=(0, 2, 4),
        celulas=[[1, 1], [0.5, 0.5, 1], [1, 0.5, 0.5], [1.5, 0.5], [0.5, 0.5, 0.5, 0.5], [2]],
        pesos_celulas=[4, 3, 3, 2, 2, 1],
        prob_silencio=0.12,
        acordes=[[(0, 4)], [(0, 2), (2, 2)], [(0, 1.5), (1.5, 2.5)], [(1, 1), (3, 1)]],
        bajo=[
            [(0, 2, 0), (2, 2, 4)],
            [(0, 1.5, 0), (1.5, 0.5, 0), (2, 1, 4), (3, 1, 0)],
            [(0, 1, 0), (1, 1, 0), (2, 1, 4), (3, 1, 7)],
        ],
        bombo=[[0, 2], [0, 2, 2.5], [0, 1.5, 2]],
        caja=[[1, 3]],
        platillo=[CORCHEAS, [0, 1, 2, 3]],
    ),
    # Inspirado en el jazz-funk francés de los 70, como el de Cortex.
    "jazz-funk": Estilo(
        instrumentos="jazz_funk.toml",
        progresiones={
            "dorico": [[0, 3, 0, 3], [0, 1, 2, 1], [0, 6, 3, 0], [2, 1, 0, 3]],
            "eolico": [[0, 5, 0, 5], [0, 3, 6, 2], [5, 4, 0, 0], [0, 5, 3, 4]],
        },
        tempo=(86, 104),
        tonos=(0, 2, 4, 6),
        voces_acorde=(2, 4, 6, 8),  # tercera, quinta, séptima y novena; la fundamental va al bajo
        celulas=[[0.75, 0.25, 1], [0.75, 0.75, 0.5], [0.5, 0.5, 1], [0.5, 0.5, 0.5, 0.5],
                 [0.25, 0.25, 0.5, 1], [1.5, 0.5], [2]],
        pesos_celulas=[3, 4, 3, 2, 2, 3, 2],
        prob_silencio=0.18,
        acordes=[
            [(0, 1.5), (1.75, 0.75), (2.75, 1.25)],
            [(0, 0.5), (0.75, 1.75), (2.5, 1.5)],
            [(0, 0.75), (1.5, 0.75), (2.25, 1.75)],
            [(0, 2.5), (2.5, 1.5)],
        ],
        bajo=[
            [(0, 0.75, 0), (0.75, 0.5, 0), (1.5, 0.5, 7), (2.5, 0.5, 4), (3, 0.5, 6),
             (3.5, 0.5, APROXIMACION)],
            [(0, 1, 0), (1.5, 0.25, 0), (1.75, 0.75, 7), (2.5, 0.5, 6), (3, 0.5, 4),
             (3.5, 0.5, APROXIMACION)],
            [(0, 0.5, 0), (0.75, 0.75, 4), (1.75, 0.75, 6), (2.75, 0.75, 0),
             (3.5, 0.5, APROXIMACION)],
        ],
        bombo=[[0, 0.75, 2.5], [0, 1.75, 2.5], [0, 2.25, 2.5]],
        caja=[[1, 1.75, 2.25, 3], [1, 3, 3.75], [1, 2.25, 3, 3.75]],
        platillo=[CORCHEAS, [i / 4 for i in range(16)]],
        caja_debil=0.3,
        swing=0.56,
    ),
    "electro-jazz": Estilo(
        instrumentos="electro_jazz.toml",
        progresiones={
            "dorico": [[0, 3, 0, 3], [0, 1, 2, 1], [0, 0, 3, 3], [0, 6, 3, 0]],
            "eolico": [[0, 5, 0, 5], [0, 0, 5, 6], [0, 3, 6, 2], [5, 6, 0, 0]],
        },
        tempo=(112, 124),
        tonos=(0, 2, 4, 6),
        voces_acorde=(2, 4, 6, 8),
        celulas=[[0.75, 0.75, 0.5], [0.5, 0.5, 1], [0.5, 0.5, 0.5, 0.5], [1.5, 0.5],
                 [0.75, 1.25], [2]],
        pesos_celulas=[4, 3, 2, 3, 3, 2],
        prob_silencio=0.22,
        acordes=[
            [(0, 0.5), (0.75, 0.5), (1.5, 0.75), (3.5, 0.5)],
            [(0.5, 0.5), (1.5, 0.5), (2.5, 0.5), (3.5, 0.5)],
            [(0, 1.5), (1.75, 0.5), (2.5, 1.5)],
        ],
        bajo=[
            [(0, 0.5, 0), (0.75, 0.25, 0), (1.5, 0.5, 7), (2.5, 0.5, 4), (3.25, 0.25, 6),
             (3.5, 0.5, APROXIMACION)],
            [(0.5, 0.5, 0), (1.5, 0.5, 0), (2.5, 0.5, 7), (3.5, 0.5, APROXIMACION)],
            [(0, 0.75, 0), (1.5, 0.25, 6), (1.75, 0.5, 7), (2.75, 0.5, 0),
             (3.5, 0.5, APROXIMACION)],
        ],
        bombo=[[0, 1, 2, 3], [0, 1, 2, 3, 3.75], [0, 0.75, 2, 2.75]],
        caja=[[1, 3]],
        platillo=[[0.5, 1.5, 2.5, 3.5], [i / 4 for i in range(16)]],
        arpegio=(
            [(i / 4, nota) for i, nota in enumerate([0, 2, 1, 3] * 4)],
            [(0, 0), (0.75, 1), (1.5, 2), (2.25, 3), (3, 2), (3.5, 1)],
            [(0.25, 3), (0.5, 2), (1.25, 1), (1.5, 0), (2.25, 3), (2.5, 2), (3.25, 1), (3.5, 0)],
        ),
        swing=0.54,
    ),
}

# Hz de cada golpe: tono final del bombo, cuerpo de la caja, corte del platillo.
BATERIA = {"bombo": 50, "caja": 180, "platillo": 7000}
CORO_POR_SECCION = [0, 0.6, 1, 0.85]  # fuerza: calla al principio y crece hasta la B
ACORDE_MAS_GRAVE = 130  # Hz; la nota inferior queda en la octava que empieza aquí
BAJO_MAS_GRAVE = 55

GRADOS_MELODIA = range(-2, 10)  # desde algo por debajo de la tónica hasta la décima
PESOS_INTERVALO = [1, 6, 3, 1.5, 1]  # según los grados de distancia: 0, 1, 2, 3, 4
SALTO_GRANDE = 3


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


def grados_del_acorde(estilo, acorde):
    return [g for g in GRADOS_MELODIA if (g - acorde) % 7 in estilo.tonos]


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


@dataclass(frozen=True)
class Nota:
    """Nota de la melodía, con el pulso contado desde el inicio de su compás."""
    pulso: float
    duracion: float
    grado: int
    intensidad: float

    @property
    def fuerte(self):
        return self.pulso % 2 == 0


def grados_de(compases):
    return [nota.grado for compas in compases for nota in compas]


def inventar_compas(rng, estilo, acorde, previos):
    """Compás nuevo que continúa los grados previos de la melodía."""
    del_acorde = grados_del_acorde(estilo, acorde)
    anterior = previos[-1]
    salto = anterior - previos[-2] if len(previos) > 1 else 0
    compas = []
    for mitad in range(2):
        pulso = 2 * mitad
        for i, duracion in enumerate(rng.choices(estilo.celulas, estilo.pesos_celulas)[0]):
            fuerte = i == 0
            if fuerte or rng.random() >= estilo.prob_silencio:
                candidatos = del_acorde if fuerte else GRADOS_MELODIA
                grado = elegir_grado(rng, candidatos, anterior, salto)
                intensidad = 0.7 if not fuerte else 0.85 if mitad else 1.0
                compas.append(Nota(pulso, duracion, grado, intensidad))
                anterior, salto = grado, grado - anterior
            pulso += duracion
    return compas


def inventar_motivo(rng, estilo, acorde):
    """Un compás con suficiente contorno para reconocerlo cuando vuelva."""
    while True:
        motivo = inventar_compas(rng, estilo, acorde, [rng.choice([0, 2, 4])])
        if len(motivo) >= 3 and len({nota.grado for nota in motivo}) >= 3:
            return motivo


def invertir(motivo):
    """Refleja el contorno: lo que subía baja, y al revés."""
    eje = motivo[0].grado
    return [replace(nota, grado=2 * eje - nota.grado) for nota in motivo]


def adaptar(estilo, motivo, acorde, anterior):
    """Transpone el motivo al acorde y ajusta sus tiempos fuertes a notas de este."""
    del_acorde = grados_del_acorde(estilo, acorde)

    def ajustar(nota, desplazamiento):
        grado = nota.grado + desplazamiento
        if nota.fuerte:
            grado = min(del_acorde, key=lambda g: abs(g - grado))
        return replace(nota, grado=grado)

    opciones = []
    for desplazamiento in range(-14, 15):
        if all(nota.grado + desplazamiento in GRADOS_MELODIA for nota in motivo):
            compas = [ajustar(nota, desplazamiento) for nota in motivo]
            deformacion = sum(abs(n.grado - m.grado - desplazamiento)
                              for n, m in zip(compas, motivo))
            costo = 3 * deformacion + abs(compas[0].grado - anterior)
            opciones.append((costo, desplazamiento, compas))
    return min(opciones, key=lambda opcion: opcion[:2])[2]


def componer_frase(rng, estilo, motivo, acordes, previos):
    """Motivo, respuesta, motivo transpuesto y final."""
    frase = [adaptar(estilo, motivo, acordes[0], previos[-1])]
    frase.append(inventar_compas(rng, estilo, acordes[1], grados_de(frase)))
    frase.append(adaptar(estilo, motivo, acordes[2], frase[-1][-1].grado))
    frase.append(inventar_compas(rng, estilo, acordes[3], grados_de(frase)))
    return frase


def cambiar_final(rng, estilo, frase, acorde):
    while True:
        final = inventar_compas(rng, estilo, acorde, grados_de(frase[:-1]))
        if final != frase[-1]:
            return frase[:-1] + [final]


def adornar(rng, frase):
    """Añade notas breves tras algunas notas largas; el primer compás queda intacto."""
    notas = [(i, nota) for i, compas in enumerate(frase) for nota in compas]
    largas = [k for k, (i, nota) in enumerate(notas) if i > 0 and nota.duracion >= 1]
    elegidas = rng.sample(largas, (len(largas) + 2) // 3)  # un tercio, hacia arriba
    adornada = [[] for _ in frase]
    for k, (i, nota) in enumerate(notas):
        if k not in elegidas:
            adornada[i].append(nota)
            continue
        distancia = notas[k + 1][1].grado - nota.grado if k + 1 < len(notas) else 0
        # Nota de paso si hay hueco hasta la siguiente; si no, bordadura opuesta.
        paso = 1 if distancia >= 2 or distancia in (-1, 0) else -1
        if nota.grado + paso not in GRADOS_MELODIA:
            paso = -paso
        larga = replace(nota, duracion=nota.duracion - 0.5)
        breve = Nota(nota.pulso + larga.duracion, 0.5, nota.grado + paso, 0.6)
        adornada[i] += [larga, breve]
    return adornada


def componer_melodia(rng, plan):
    motivo = inventar_motivo(rng, plan.estilo, plan.acordes[0])
    motivos = {"A": motivo, "B": invertir(motivo)}
    frases = {}
    compases = []
    for seccion, letra in enumerate(FORMA):
        acordes = plan.acordes_de(seccion)
        if letra not in frases:
            previos = grados_de(compases) or [motivo[0].grado]
            frase = componer_frase(rng, plan.estilo, motivos[letra], acordes, previos)
            frases[letra] = frase
        elif seccion == len(FORMA) - 1:
            frase = adornar(rng, frases[letra])
        else:
            frase = cambiar_final(rng, plan.estilo, frases[letra], acordes[-1])
        compases += frase

    ultimo = compases[-1][-1].grado
    tonica = min((0, 7), key=lambda g: abs(g - ultimo))
    compases.append([Nota(0, PULSOS_POR_COMPAS, tonica, 1.0)])
    # Cada nota se suelta un poco antes para separarla de la siguiente.
    return [plan.evento(i * PULSOS_POR_COMPAS + nota.pulso, 0.9 * nota.duracion,
                        plan.frecuencia(nota.grado), nota.intensidad)
            for i, compas in enumerate(compases) for nota in compas]


def llevar_a_octava(plan, grado, minimo):
    """Lleva el grado a la octava que empieza en la frecuencia mínima."""
    while plan.frecuencia(grado) >= 2 * minimo:
        grado -= 7
    while plan.frecuencia(grado) < minimo:
        grado += 7
    return grado


def voces_del_acorde(plan, acorde):
    """Grados que suenan sobre la fundamental, sin la novena si está a un semitono de ella."""
    def semitono(grado):
        return plan.frecuencia(acorde + grado) / plan.frecuencia(acorde + grado - 1) < 1.08

    return [7 if g == 8 and semitono(8) else g for g in plan.estilo.voces_acorde]


def enlazar_acordes(plan):
    """Elige para cada acorde la inversión que menos mueve las voces."""
    enlazados = []
    for acorde in plan.acordes:
        inversiones = []
        voces = voces_del_acorde(plan, acorde)
        for i in range(len(voces)):
            intervalos = voces[i:] + [g + 7 for g in voces[:i]]
            grave = llevar_a_octava(plan, acorde + intervalos[0], ACORDE_MAS_GRAVE)
            inversiones.append([grave + i - intervalos[0] for i in intervalos])
        if enlazados:
            previo = enlazados[-1]
            elegida = min(inversiones, key=lambda v: sum(abs(a - b) for a, b in zip(v, previo)))
        else:
            elegida = inversiones[0]
        enlazados.append(elegida)
    return enlazados


def patrones_por_compas(rng, patrones):
    """Un patrón distinto para cada letra de la forma, repetido compás a compás."""
    if len(patrones) == 1:
        return patrones * (len(FORMA) * COMPASES_POR_SECCION)
    letras = sorted(set(FORMA))
    elegidos = dict(zip(letras, rng.sample(patrones, len(letras))))
    return [elegidos[letra] for letra in FORMA for _ in range(COMPASES_POR_SECCION)]


def componer_acordes(rng, plan):
    patrones = patrones_por_compas(rng, plan.estilo.acordes) + [[(0, PULSOS_POR_COMPAS)]]
    partitura = []
    for compas, grados in enumerate(enlazar_acordes(plan)):
        for pulso, duracion in patrones[compas]:
            for grado in grados:
                partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                             plan.frecuencia(grado), 0.9))
    return partitura


def componer_bajo(rng, plan):
    patrones = patrones_por_compas(rng, plan.estilo.bajo) + [[(0, PULSOS_POR_COMPAS, 0)]]
    partitura = []
    for compas, acorde in enumerate(plan.acordes):
        fundamental = llevar_a_octava(plan, acorde, BAJO_MAS_GRAVE)
        for pulso, duracion, intervalo in patrones[compas]:
            if intervalo == APROXIMACION:
                siguiente = llevar_a_octava(plan, plan.acordes[compas + 1], BAJO_MAS_GRAVE)
                grado = siguiente + (1 if anterior > siguiente else -1)
            else:
                grado = fundamental + intervalo
            anterior = grado
            partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                         plan.frecuencia(grado),
                                         0.85 if pulso else 1.0))
    return partitura


def componer_bateria(rng, plan):
    bombos = patrones_por_compas(rng, plan.estilo.bombo)
    platillos = patrones_por_compas(rng, plan.estilo.platillo)
    cajas = patrones_por_compas(rng, plan.estilo.caja)
    partitura = []

    def golpear(pieza, pulso, intensidad):
        partitura.append(plan.evento(pulso, 0.5, BATERIA[pieza], intensidad, pieza))

    compases = len(plan.acordes) - 1
    for compas in range(compases):
        inicio = compas * PULSOS_POR_COMPAS
        # Un redoble anuncia cada cambio de sección y el final.
        seccion, resto = divmod(compas + 1, COMPASES_POR_SECCION)
        hay_cambio = resto == 0 and FORMA[seccion:seccion + 1] != FORMA[seccion - 1]
        redoble = [3.25, 3.5, 3.75] if hay_cambio else []
        for pulso in bombos[compas]:
            golpear("bombo", inicio + pulso, 0.8 if pulso % 1 else 1.0)
        for pulso in cajas[compas]:
            if pulso not in redoble:
                golpear("caja", inicio + pulso, plan.estilo.caja_debil if pulso % 1 else 1.0)
        for pulso in redoble:
            golpear("caja", inicio + pulso, 0.7)
        for pulso in platillos[compas]:
            golpear("platillo", inicio + pulso,
                    0.4 if pulso % 0.5 else 0.6 if pulso % 1 else 1.0)
    golpear("bombo", compases * PULSOS_POR_COMPAS, 1.0)
    return partitura


def componer_coro(rng, plan):
    """Acordes tenidos una octava por encima; no sortea nada, así activarlo no cambia el resto."""
    fuerzas = [f for f in CORO_POR_SECCION for _ in range(COMPASES_POR_SECCION)] + [1]
    return [plan.evento(compas * PULSOS_POR_COMPAS, PULSOS_POR_COMPAS,
                        plan.frecuencia(grado + 7), fuerza)
            for compas, (grados, fuerza) in enumerate(zip(enlazar_acordes(plan), fuerzas))
            for grado in grados if fuerza]


def componer_arpegio(rng, plan):
    """Secuencia de sintetizador que entra en la segunda sección."""
    if not plan.estilo.arpegio:
        return []
    patrones = patrones_por_compas(rng, plan.estilo.arpegio)
    acordes = enlazar_acordes(plan)
    return [plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.2,
                        plan.frecuencia(acordes[compas][nota] + 7), 0.75 if pulso % 1 else 1.0)
            for compas in range(COMPASES_POR_SECCION, len(patrones))
            for pulso, nota in patrones[compas]]


# El orden importa: cambiarlo altera la pieza que da cada semilla.
VOCES = {
    "melodia": componer_melodia,
    "acordes": componer_acordes,
    "bajo": componer_bajo,
    "bateria": componer_bateria,
    "coro": componer_coro,
    "arpegio": componer_arpegio,
}
# La batería no se asigna: usa los instrumentos bombo, caja y platillo.
# "contraste" es opcional: otro instrumento para la melodía de las secciones B.
VOCES_AFINADAS = [voz for voz in VOCES if voz != "bateria"] + ["contraste"]


def asignar_instrumento(partitura, nombre, instrumento):
    """Da la voz a un instrumento, bajándola entera de octava si queda muy aguda."""
    octavas = 0
    mas_aguda = max((evento.frecuencia for evento in partitura), default=0)
    while mas_aguda / 2 ** octavas > instrumento.nota_mas_aguda:
        octavas += 1
    return [replace(evento, instrumento=nombre, frecuencia=evento.frecuencia / 2 ** octavas)
            for evento in partitura]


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


def componer_pieza(rng, plan, orquesta, voces=tuple(VOCES)):
    # Se componen todas aunque se pidan algunas, para que aisladas suenen igual.
    partes = {voz: componer(rng, plan) for voz, componer in VOCES.items()}
    if "contraste" in orquesta.voces:
        en_b = [plan.seccion_de(evento) == "B" for evento in partes["melodia"]]
        partes["contraste"] = [e for e, es_b in zip(partes["melodia"], en_b) if es_b]
        partes["melodia"] = [e for e, es_b in zip(partes["melodia"], en_b) if not es_b]
    for voz, nombre in orquesta.voces.items():
        partes[voz] = asignar_instrumento(partes[voz], nombre, orquesta.instrumentos[nombre])
    if "contraste" in partes:
        partes["melodia"] = sorted(partes["melodia"] + partes.pop("contraste"),
                                   key=lambda evento: evento.inicio)
    partes = {voz: humanizar(rng, parte, orquesta.instrumentos) for voz, parte in partes.items()}
    # Lo que no tiene instrumento en el archivo se queda en silencio.
    return [evento for voz in VOCES if voz in voces for evento in partes[voz]
            if evento.instrumento in orquesta.instrumentos]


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
        partitura.append(Evento(i * duracion, duracion, ultima, instrumento="senoidal"))
    return partitura


# --- Sonido ----------------------------------------------------------------

def sintetizar(evento, instrumento, samplerate=SAMPLERATE):
    adsr = instrumento.adsr
    total = evento.duracion + adsr.relajacion
    t = np.arange(int(np.ceil(total * samplerate)) + 1) / samplerate
    onda = instrumento.onda(evento.frecuencia, t)
    return evento.intensidad * instrumento.volumen * onda * adsr.envolvente(t, evento.duracion)


def mezclar(partitura, instrumentos, samplerate=SAMPLERATE):
    """Suma todos los eventos en una pista float; pueden solaparse."""
    ondas = [(round(e.inicio * samplerate), sintetizar(e, instrumentos[e.instrumento], samplerate))
             for e in partitura]
    pista = np.zeros(max((inicio + len(onda) for inicio, onda in ondas), default=0))
    for inicio, onda in ondas:
        pista[inicio:inicio + len(onda)] += onda
    return pista


def respuesta_de_sala(samplerate=SAMPLERATE, duracion=1.4, retardo=0.02):
    """Eco de una sala imaginaria: ruido que se apaga, distinto en cada oído."""
    t = np.arange(int(duracion * samplerate)) / samplerate
    apagado = 10 ** (-3 * t / duracion)  # cae 60 dB en la duración dada
    filtro = butter(1, [250, 5000], "bandpass", fs=samplerate, output="sos")
    canales = []
    for semilla in (1, 2):
        canal = sosfilt(filtro, ruido(len(t), semilla)) * apagado
        canales.append(canal / np.sqrt(np.sum(canal ** 2)))
    return np.pad(np.column_stack(canales), ((int(retardo * samplerate), 0), (0, 0)))


def aplicar_tremolo(estereo, profundidad, samplerate, velocidad=3.2):
    """Vaivén de volumen opuesto en cada canal, como el de un piano eléctrico."""
    onda = onda_senoidal(velocidad, np.arange(len(estereo)) / samplerate)
    return estereo * (1 - profundidad * (0.5 + 0.5 * np.column_stack([onda, -onda])))


def aplicar_bombeo(estereo, profundidad, golpes, samplerate):
    """Baja el volumen en cada golpe de bombo y lo deja volver enseguida."""
    ganancia = np.ones(len(estereo))
    t = np.arange(int(0.6 * samplerate)) / samplerate
    hueco = 1 - profundidad * np.interp(t, [0, 0.01], [0, 1]) * np.exp(-t / 0.1)
    for golpe in golpes:
        inicio = round(golpe * samplerate)
        tramo = ganancia[inicio:inicio + len(hueco)]
        np.minimum(tramo, hueco[:len(tramo)], out=tramo)
    return estereo * ganancia[:, None]


def mezclar_estereo(partitura, instrumentos, samplerate=SAMPLERATE):
    """Sitúa cada instrumento entre los dos canales y añade la reverberación."""
    pistas = {nombre: mezclar([e for e in partitura if e.instrumento == nombre],
                              instrumentos, samplerate)
              for nombre in instrumentos}
    largo = max((len(pista) for pista in pistas.values()), default=0)
    if largo == 0:
        return np.zeros((0, 2))

    directo = np.zeros((largo, 2))
    envio = np.zeros((largo, 2))
    envio_catedral = np.zeros((largo, 2))
    golpes = [evento.inicio for evento in partitura if evento.instrumento == "bombo"]
    for nombre, pista in pistas.items():
        instrumento = instrumentos[nombre]
        angulo = (instrumento.paneo + 1) * np.pi / 4  # conserva la potencia al panear
        estereo = np.outer(pista, [np.cos(angulo), np.sin(angulo)])
        if instrumento.tremolo:
            estereo = aplicar_tremolo(estereo, instrumento.tremolo, samplerate)
        if instrumento.bombeo:
            estereo = aplicar_bombeo(estereo, instrumento.bombeo, golpes, samplerate)
        directo[:len(pista)] += estereo
        envio_catedral[:len(pista)] += instrumento.catedral * estereo
        envio[:len(pista)] += instrumento.reverberacion * estereo
    mezcla = fftconvolve(envio, respuesta_de_sala(samplerate), axes=0)
    mezcla[:largo] += directo
    if envio_catedral.any():
        sala = respuesta_de_sala(samplerate, duracion=4, retardo=0.04)
        catedral = fftconvolve(envio_catedral, sala, axes=0)
        catedral[:len(mezcla)] += mezcla
        mezcla = catedral
    return mezcla


def a_int16(pista, pico=0.8):
    """Normaliza la mezcla completa y la convierte una sola vez."""
    maximo = np.max(np.abs(pista), initial=0)
    if maximo > 0:
        pista = pista * (pico / maximo)
    return np.int16(np.round(pista * 32767))


def main():
    parser = argparse.ArgumentParser(description="Genera música al azar en WAV.")
    parser.add_argument("--semilla", type=int, help="repite una pieza anterior")
    parser.add_argument("--estilo", choices=ESTILOS, help="por defecto, pop")
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala, entre las del estilo, o la serie armónica del programa "
                             "original; por defecto, al azar")
    parser.add_argument("--voces", nargs="+", choices=VOCES,
                        help="voces que suenan; por defecto, todas")
    parser.add_argument("--solista", help="instrumento de la melodía, de los que hay en el archivo")
    parser.add_argument("--coro", action=argparse.BooleanOptionalAction,
                        help="añade o quita el coro celestial; por defecto, según el estilo")
    parser.add_argument("--instrumentos", metavar="ARCHIVO",
                        help="archivo de instrumentos; por defecto, el del estilo")
    parser.add_argument("--salida", default="melodia_generada.wav", help="archivo WAV de salida")
    args = parser.parse_args()
    if args.modo == "armonicos" and (args.estilo or args.voces or args.solista
                                     or args.coro or args.instrumentos):
        parser.error("--modo armonicos no admite --estilo, --voces, --solista, --coro "
                     "ni --instrumentos")
    estilo = ESTILOS[args.estilo or "pop"]
    if args.modo not in (None, "armonicos", *estilo.progresiones):
        parser.error(f"ese estilo solo admite los modos: {', '.join(estilo.progresiones)}")

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        pista = mezclar(componer_armonicos(rng), {"senoidal": SENOIDAL})
    else:
        ruta = args.instrumentos or CARPETA / estilo.instrumentos
        try:
            orquesta = cargar_orquesta(ruta, args.solista, args.coro)
        except (OSError, ValueError) as error:  # incluye los errores de sintaxis TOML
            parser.error(f"no se pudo usar {ruta}: {error}")
        plan = planificar(rng, args.modo, estilo)
        voces = args.voces or list(VOCES)
        if args.coro:
            voces = voces + ["coro"]
        partitura = componer_pieza(rng, plan, orquesta, voces)
        if not partitura:
            parser.error(f"ninguna de las voces pedidas tiene instrumento en {ruta}")
        print(plan)
        pista = mezclar_estereo(partitura, orquesta.instrumentos)
    write(args.salida, SAMPLERATE, a_int16(pista))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
