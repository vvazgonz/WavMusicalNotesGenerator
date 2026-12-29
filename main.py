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
ARCHIVO_INSTRUMENTOS = Path(__file__).with_name("instrumentos.toml")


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


@dataclass(frozen=True)
class Instrumento:
    onda: Callable
    adsr: ADSR
    volumen: float
    paneo: float = 0  # de -1 (izquierda) a 1 (derecha)
    reverberacion: float = 0  # proporción que se envía a la sala
    soltura: float = 0  # segundos de imprecisión típica al tocar
    nota_mas_aguda: float = math.inf  # Hz; si la voz la supera, baja de octava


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
}

# El del programa original, que no depende del archivo.
SENOIDAL = Instrumento(onda_senoidal, ADSR(0.01, 0.08, 0.6, 0.12), 0.6)


@dataclass(frozen=True)
class Orquesta:
    instrumentos: dict  # nombre -> Instrumento
    voces: dict  # voz -> nombre del instrumento que la toca


CAMPOS_ADSR = [campo.name for campo in fields(ADSR)]
CAMPOS_OPCIONALES = ["paneo", "reverberacion", "soltura", "nota_mas_aguda"]
LIMITES = {"sostenido": (0, 1), "paneo": (-1, 1), "nota_mas_aguda": (20, math.inf)}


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


def cargar_orquesta(ruta, solista=None):
    """Lee los instrumentos y qué voz toca cada uno; el solista sustituye al de la melodía."""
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
COMPASES_POR_SECCION = 4
FORMA = "AABA"
# Cada célula dura dos pulsos: empieza en tiempo fuerte y dos llenan un compás.
CELULAS = [[1, 1], [0.5, 0.5, 1], [1, 0.5, 0.5], [1.5, 0.5], [0.5, 0.5, 0.5, 0.5], [2]]
PESOS_CELULAS = [4, 3, 3, 2, 2, 1]
PROB_SILENCIO = 0.12

# Acompañamiento: cada voz elige un patrón para las secciones A y otro para la B.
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
    acordes: list  # grado del acorde de cada compás; el último es el cierre

    def frecuencia(self, grado):
        octava, posicion = divmod(grado, 7)
        semitonos = self.tonica + 12 * octava + ESCALAS[self.modo][posicion]
        return DO_CENTRAL * 2 ** (semitonos / 12)

    def evento(self, pulso, duracion, frecuencia, intensidad, instrumento=""):
        """Crea un evento a partir de tiempos en pulsos."""
        segundos = 60 / self.tempo
        return Evento(pulso * segundos, duracion * segundos, frecuencia, intensidad, instrumento)

    def acordes_de(self, seccion):
        inicio = seccion * COMPASES_POR_SECCION
        return self.acordes[inicio:inicio + COMPASES_POR_SECCION]

    def __str__(self):
        partes = [f"{NOTAS[self.tonica]} {self.modo}, {self.tempo} ppm, forma {'-'.join(FORMA)}"]
        for letra in sorted(set(FORMA)):
            acordes = self.acordes_de(FORMA.index(letra))
            partes.append(f"{letra}: " + " ".join(ROMANOS[self.modo][a] for a in acordes))
        return " | ".join(partes)


def planificar(rng, modo=None):
    # El modo se sortea siempre, para que fijarlo no altere el resto del azar.
    sorteado = rng.choice(list(ESCALAS))
    modo = modo or sorteado
    progresion_a = rng.choice(PROGRESIONES[modo])
    tonica, tempo = rng.randrange(12), rng.randint(84, 126)
    progresion_b = rng.choice([p for p in PROGRESIONES[modo] if p != progresion_a])
    progresiones = {"A": progresion_a, "B": progresion_b}
    acordes = [acorde for letra in FORMA for acorde in progresiones[letra]]
    # Un compás extra de tónica para que la pieza termine resuelta.
    return Plan(tonica, modo, tempo, acordes + [0])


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


def inventar_compas(rng, acorde, previos):
    """Compás nuevo que continúa los grados previos de la melodía."""
    del_acorde = [g for g in GRADOS_MELODIA if es_del_acorde(g, acorde)]
    anterior = previos[-1]
    salto = anterior - previos[-2] if len(previos) > 1 else 0
    compas = []
    for mitad in range(2):
        pulso = 2 * mitad
        for i, duracion in enumerate(rng.choices(CELULAS, PESOS_CELULAS)[0]):
            fuerte = i == 0
            if fuerte or rng.random() >= PROB_SILENCIO:
                candidatos = del_acorde if fuerte else GRADOS_MELODIA
                grado = elegir_grado(rng, candidatos, anterior, salto)
                intensidad = 0.7 if not fuerte else 0.85 if mitad else 1.0
                compas.append(Nota(pulso, duracion, grado, intensidad))
                anterior, salto = grado, grado - anterior
            pulso += duracion
    return compas


def inventar_motivo(rng, acorde):
    """Un compás con suficiente contorno para reconocerlo cuando vuelva."""
    while True:
        motivo = inventar_compas(rng, acorde, [rng.choice([0, 2, 4])])
        if len(motivo) >= 3 and len({nota.grado for nota in motivo}) >= 3:
            return motivo


def invertir(motivo):
    """Refleja el contorno: lo que subía baja, y al revés."""
    eje = motivo[0].grado
    return [replace(nota, grado=2 * eje - nota.grado) for nota in motivo]


def adaptar(motivo, acorde, anterior):
    """Transpone el motivo al acorde y ajusta sus tiempos fuertes a notas de este."""
    del_acorde = [g for g in GRADOS_MELODIA if es_del_acorde(g, acorde)]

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


def componer_frase(rng, motivo, acordes, previos):
    """Motivo, respuesta, motivo transpuesto y final."""
    frase = [adaptar(motivo, acordes[0], previos[-1])]
    frase.append(inventar_compas(rng, acordes[1], grados_de(frase)))
    frase.append(adaptar(motivo, acordes[2], frase[-1][-1].grado))
    frase.append(inventar_compas(rng, acordes[3], grados_de(frase)))
    return frase


def cambiar_final(rng, frase, acorde):
    while True:
        final = inventar_compas(rng, acorde, grados_de(frase[:-1]))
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
    motivo = inventar_motivo(rng, plan.acordes[0])
    motivos = {"A": motivo, "B": invertir(motivo)}
    frases = {}
    compases = []
    for seccion, letra in enumerate(FORMA):
        acordes = plan.acordes_de(seccion)
        if letra not in frases:
            previos = grados_de(compases) or [motivo[0].grado]
            frase = frases[letra] = componer_frase(rng, motivos[letra], acordes, previos)
        elif seccion == len(FORMA) - 1:
            frase = adornar(rng, frases[letra])
        else:
            frase = cambiar_final(rng, frases[letra], acordes[-1])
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


def patrones_por_compas(rng, patrones):
    """Un patrón distinto para cada letra de la forma, repetido compás a compás."""
    letras = sorted(set(FORMA))
    elegidos = dict(zip(letras, rng.sample(patrones, len(letras))))
    return [elegidos[letra] for letra in FORMA for _ in range(COMPASES_POR_SECCION)]


def componer_acordes(rng, plan):
    patrones = patrones_por_compas(rng, PATRONES_ACORDES) + [[(0, PULSOS_POR_COMPAS)]]
    partitura = []
    for compas, grados in enumerate(enlazar_acordes(plan)):
        for pulso, duracion in patrones[compas]:
            for grado in grados:
                partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                             plan.frecuencia(grado), 0.9))
    return partitura


def componer_bajo(rng, plan):
    patrones = patrones_por_compas(rng, PATRONES_BAJO) + [[(0, PULSOS_POR_COMPAS, 0)]]
    partitura = []
    for compas, acorde in enumerate(plan.acordes):
        fundamental = llevar_a_octava(plan, acorde, BAJO_MAS_GRAVE)
        for pulso, duracion, intervalo in patrones[compas]:
            partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                         plan.frecuencia(fundamental + intervalo),
                                         0.85 if pulso else 1.0))
    return partitura


def componer_bateria(rng, plan):
    bombos = patrones_por_compas(rng, PATRONES_BOMBO)
    pasos = patrones_por_compas(rng, PASOS_PLATILLO)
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
        for pulso in [1, 3] + redoble:
            golpear("caja", inicio + pulso, 0.7 if pulso % 1 else 1.0)
        for pulso in np.arange(0, PULSOS_POR_COMPAS, pasos[compas]).tolist():
            golpear("platillo", inicio + pulso, 0.6 if pulso % 1 else 1.0)
    golpear("bombo", compases * PULSOS_POR_COMPAS, 1.0)
    return partitura


# El orden importa: cambiarlo altera la pieza que da cada semilla.
VOCES = {
    "melodia": componer_melodia,
    "acordes": componer_acordes,
    "bajo": componer_bajo,
    "bateria": componer_bateria,
}
# La batería no se asigna: usa los instrumentos bombo, caja y platillo.
VOCES_AFINADAS = [voz for voz in VOCES if voz != "bateria"]


def asignar_instrumento(partitura, nombre, instrumento):
    """Da la voz a un instrumento, bajándola entera de octava si queda muy aguda."""
    octavas = 0
    mas_aguda = max(evento.frecuencia for evento in partitura)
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
    for voz, nombre in orquesta.voces.items():
        partes[voz] = asignar_instrumento(partes[voz], nombre, orquesta.instrumentos[nombre])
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


def mezclar_estereo(partitura, instrumentos, samplerate=SAMPLERATE):
    """Sitúa cada instrumento entre los dos canales y añade la reverberación."""
    pistas = {nombre: mezclar([e for e in partitura if e.instrumento == nombre],
                              instrumentos, samplerate)
              for nombre in instrumentos}
    largo = max((len(pista) for pista in pistas.values()), default=0)
    directo = np.zeros((largo, 2))
    envio = np.zeros((largo, 2))
    for nombre, pista in pistas.items():
        instrumento = instrumentos[nombre]
        angulo = (instrumento.paneo + 1) * np.pi / 4  # conserva la potencia al panear
        estereo = np.outer(pista, [np.cos(angulo), np.sin(angulo)])
        directo[:len(pista)] += estereo
        envio[:len(pista)] += instrumento.reverberacion * estereo
    if largo == 0:
        return directo
    mezcla = fftconvolve(envio, respuesta_de_sala(samplerate), axes=0)
    mezcla[:largo] += directo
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
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala de la melodía, o la serie armónica del programa original; "
                             "por defecto, mayor o menor al azar")
    parser.add_argument("--voces", nargs="+", choices=VOCES,
                        help="voces que suenan; por defecto, todas")
    parser.add_argument("--solista", help="instrumento de la melodía, de los que hay en el archivo")
    parser.add_argument("--instrumentos", metavar="ARCHIVO",
                        help=f"archivo de instrumentos; por defecto, {ARCHIVO_INSTRUMENTOS.name}")
    parser.add_argument("--salida", default="melodia_generada.wav", help="archivo WAV de salida")
    args = parser.parse_args()
    if args.modo == "armonicos" and (args.voces or args.solista or args.instrumentos):
        parser.error("--modo armonicos no admite --voces, --solista ni --instrumentos")

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        pista = mezclar(componer_armonicos(rng), {"senoidal": SENOIDAL})
    else:
        ruta = args.instrumentos or ARCHIVO_INSTRUMENTOS
        try:
            orquesta = cargar_orquesta(ruta, args.solista)
        except (OSError, ValueError) as error:  # incluye los errores de sintaxis TOML
            parser.error(f"no se pudo usar {ruta}: {error}")
        plan = planificar(rng, args.modo)
        partitura = componer_pieza(rng, plan, orquesta, args.voces or VOCES)
        if not partitura:
            parser.error(f"ninguna de las voces pedidas tiene instrumento en {ruta}")
        print(plan)
        pista = mezclar_estereo(partitura, orquesta.instrumentos)
    write(args.salida, SAMPLERATE, a_int16(pista))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
