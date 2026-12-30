"""Formas de onda descritas en los archivos TOML: por sus armónicos o con una muestra WAV."""

import re
import warnings
import zlib
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

from .comprobar import es_lista, es_numero, exigir
from .ondas import cuerda_electrica, onda_senoidal, roce_de_pua, ruido
from .voces import leer_canto

FUENTES = ["armonicos", "parciales", "muestra", "cuerda", "canto"]
# Ajustes de una cuerda de guitarra eléctrica -> mínimo, máximo y valor por defecto.
AJUSTES_CUERDA = {
    "pua": (0.05, 0.5, 0.13),  # dónde se pulsa, en fracciones de la cuerda desde el puente
    "pastilla": (0.05, 0.5, 0.17),  # dónde se recoge el sonido
    "vibrato": (0, 0.05, 0),
    "vibrato_hz": (2, 9, 5.2),  # vaivenes por segundo
    "vibrato_tarda": (0, 3, 0.22),  # segundos hasta que empieza a notarse
    "brillo": (0.3, 3, 1),
    "apagado": (0.1, 30, 1),  # cuánto más deprisa se apaga; con la mano apoyada, cerca de 9
}
PUAS = [-0.02, -0.01, 0, 0.01, 0.02]  # la púa no cae siempre en el mismo sitio
# Ajuste -> mínimo, máximo y valor por defecto.
AJUSTES = {
    "apagado": (0, 60, 0),  # segundos en que se extingue el sonido; 0 es que no se apaga
    "apagado_agudos": (0, 10, 0),  # cuánto antes se apagan los parciales agudos
    "vibrato": (0, 0.05, 0),  # desviación relativa del tono
    "desafinacion": (0, 100, 0),  # centésimas de semitono entre tres copias
    "soplo": (0, 1, 0),
    "saturacion": (0, 10, 0),
}
CAMPOS_FM = {"razon": (0.1, 20), "indice": (0, 20), "apagado": (0, 60)}
SEMITONOS = {"Do": -9, "Re": -7, "Mi": -5, "Fa": -4, "Sol": -2, "La": 0, "Si": 2}
MAXIMO_MUESTRA = 60  # segundos


def leer_timbre(nombre, datos):
    """Convierte la tabla [timbres.nombre] en una función de la frecuencia y el tiempo."""
    fuentes = [fuente for fuente in FUENTES if fuente in datos]
    exigir(len(fuentes) == 1, nombre, f"un timbre con uno de estos campos: {', '.join(FUENTES)}")
    fuente = fuentes[0]
    if fuente == "cuerda":
        return leer_cuerda(nombre, datos)
    if fuente == "canto":
        return leer_canto(nombre, datos)
    permitidos = (["nota", "bucle", "carpeta"] if fuente == "muestra"
                  else [*AJUSTES, "resonancias", "fm"])
    if sobran := [campo for campo in datos if campo not in (fuente, *permitidos)]:
        visibles = [campo for campo in permitidos if campo != "carpeta"]
        raise ValueError(f"'{nombre}' no admite: {', '.join(sobran)}; "
                         f"con '{fuente}' hay: {', '.join(visibles)}")
    if fuente == "muestra":
        return leer_muestra(nombre, datos)
    return leer_sintesis(nombre, datos)


# --- Síntesis --------------------------------------------------------------

def leer_sintesis(nombre, datos):
    if "armonicos" in datos:
        exigir(es_lista(datos["armonicos"], lambda peso: es_numero(peso, -1, 1))
               and len(datos["armonicos"]) <= 64, f"armonicos de {nombre}",
               "una lista de hasta 64 pesos de -1 a 1, como [1, 0.5, 0.25]")
        parciales = list(enumerate(datos["armonicos"], 1))
    else:
        parciales = datos["parciales"]
        exigir(es_lista(parciales, lambda p: es_lista(p, lambda _: True) and len(p) == 2
                        and es_numero(p[0], 0.1, 64) and es_numero(p[1], -1, 1))
               and len(parciales) <= 64, f"parciales de {nombre}",
               "una lista de hasta 64 pares [múltiplo de la frecuencia, peso de -1 a 1]")
    exigir(any(peso for _, peso in parciales), nombre, "un timbre con algún peso distinto de 0")

    ajustes = {campo: datos.get(campo, defecto) for campo, (_, _, defecto) in AJUSTES.items()}
    for campo, valor in ajustes.items():
        minimo, maximo, _ = AJUSTES[campo]
        exigir(es_numero(valor, minimo, maximo), f"{campo} de {nombre}",
               f"un número de {minimo} a {maximo}")
    resonancias = datos.get("resonancias", [])
    exigir(es_lista(resonancias, lambda r: es_lista(r, lambda v: es_numero(v, 0, 20000))
                    and len(r) == 3 and r[1] > 0, 0), f"resonancias de {nombre}",
           "una lista de [Hz, ancho en Hz, peso]")
    fm = datos.get("fm")
    exigir(fm is None or isinstance(fm, dict) and set(fm) == set(CAMPOS_FM)
           and all(es_numero(fm[c], *limites) for c, limites in CAMPOS_FM.items()),
           f"fm de {nombre}", "una tabla como { razon = 2, indice = 1.5, apagado = 0.3 }")
    return lambda frecuencia, t: sintetizar_timbre(frecuencia, t, parciales, resonancias, fm,
                                                   **ajustes)


def extincion(t, segundos):
    """Caída exponencial que pierde 60 dB en los segundos dados."""
    return 10 ** (-3 * t / segundos) if segundos else np.ones(len(t))


def sintetizar_timbre(frecuencia, t, parciales, resonancias, fm, apagado, apagado_agudos,
                      vibrato, desafinacion, soplo, saturacion):
    samplerate = 1 / (t[1] - t[0])
    velocidad = 5.5
    oscilacion = np.interp(t, [0.25, 0.6], [0, 1]) * onda_senoidal(velocidad, t)
    base = 2 * np.pi * frecuencia * t + frecuencia * vibrato / velocidad * oscilacion
    onda = np.zeros(len(t))
    for centesimas in (-desafinacion, 0, desafinacion) if desafinacion else (0,):
        fase = base * 2 ** (centesimas / 1200) + centesimas  # sin coincidir en el ataque
        modulacion = 0
        if fm:
            modulacion = fm["indice"] * extincion(t, fm["apagado"]) * np.sin(fm["razon"] * fase)
        for multiplo, peso in parciales:
            f = multiplo * frecuencia
            if f > 0.45 * samplerate:
                continue
            if resonancias:
                peso = peso * (0.05 + sum(fuerza * np.exp(-0.5 * ((f - centro) / ancho) ** 2)
                                          for centro, ancho, fuerza in resonancias))
            segundos = apagado / (1 + apagado_agudos * max(0, multiplo - 1))
            onda += peso * extincion(t, segundos) * np.sin(multiplo * fase + modulacion)
    onda /= np.abs(onda).max() or 1
    if saturacion:
        onda = np.tanh((1 + saturacion) * onda) / np.tanh(1 + saturacion)
    if soplo:
        filtro = butter(2, [1000, 6000], "bandpass", fs=samplerate, output="sos")
        onda += soplo * extincion(t, apagado) * sosfilt(filtro, ruido(len(t)))
    return onda


# --- Cuerda de guitarra eléctrica ------------------------------------------

def leer_cuerda(nombre, datos):
    if sobran := [campo for campo in datos if campo != "cuerda"]:
        raise ValueError(f"'{nombre}' no admite: {', '.join(sobran)}; "
                         "los ajustes de la cuerda van dentro de 'cuerda'")
    ajustes, campos = datos["cuerda"], ", ".join(AJUSTES_CUERDA)
    exigir(isinstance(ajustes, dict) and set(ajustes) <= set(AJUSTES_CUERDA),
           f"cuerda de {nombre}", f"una tabla como {{ pastilla = 0.17 }}; hay: {campos}")
    for campo, valor in ajustes.items():
        minimo, maximo, _ = AJUSTES_CUERDA[campo]
        exigir(es_numero(valor, minimo, maximo), f"{campo} de {nombre}",
               f"un número de {minimo} a {maximo}")
    defecto = {campo: valor for campo, (_, _, valor) in AJUSTES_CUERDA.items()}
    return Cuerda(**defecto | ajustes)


class Cuerda:
    """Una onda con su propio ataque y su propia caída, y con cada nota algo distinta."""

    def __init__(self, pua, **ajustes):
        self.pua, self.ajustes = pua, ajustes

    def __call__(self, frecuencia, t):
        return self.pulsar(frecuencia, t[-1], 0.05, 0, {}, round(1 / (t[1] - t[0])))[:len(t)]

    def pulsar(self, frecuencia, duracion, relajacion, momento, calculadas, samplerate,
               gesto=None):
        """La nota entera. Su azar sale de ella misma, así no depende de las demás."""
        azar = np.random.default_rng(zlib.crc32(f"{momento:.6f} {frecuencia:.4f}".encode()))
        cantidad = max(2, int((duracion + relajacion) * samplerate))
        desvio = azar.choice(PUAS)
        if gesto:  # cada una es distinta: no se guarda
            onda = cuerda_electrica(frecuencia, np.arange(cantidad) / samplerate,
                                    self.pua + desvio, gesto=gesto, **self.ajustes)
        else:
            onda = self.vibrar(frecuencia, desvio, cantidad, calculadas, samplerate)
        onda = onda / np.abs(onda).max()
        roce = roce_de_pua(azar, samplerate)[:cantidad]
        onda[:len(roce)] += roce
        entrada = min(cantidad, int(0.0015 * samplerate))
        salida = min(cantidad, max(1, int(relajacion * samplerate)))
        onda[:entrada] *= np.linspace(0, 1, entrada)
        onda[-salida:] *= np.cos(np.linspace(0, np.pi / 2, salida)) ** 2
        return onda

    def vibrar(self, frecuencia, desvio, cantidad, calculadas, samplerate):
        """La cuerda sin la púa. Guarda la más larga de cada nota: las cortas son su principio."""
        clave = (frecuencia, desvio)
        if len(calculadas.get(clave, ())) < cantidad:
            medio = samplerate // 2
            t = np.arange((cantidad // medio + 1) * medio) / samplerate
            calculadas[clave] = cuerda_electrica(frecuencia, t, self.pua + desvio, **self.ajustes)
        return calculadas[clave][:cantidad]


# --- Muestras --------------------------------------------------------------

def leer_nota(nombre, nota):
    """Frecuencia de una nota escrita como La4, Do#3 o en Hz."""
    if es_numero(nota, 10, 20000):
        return nota
    partes = re.fullmatch(r"(Do|Re|Mi|Fa|Sol|La|Si)([#b]?)([0-8])", str(nota))
    exigir(partes, f"nota de {nombre}", "una nota como La4 o Do#3, o su frecuencia en Hz")
    alteracion = {"#": 1, "b": -1, "": 0}[partes[2]]
    return 440 * 2 ** ((SEMITONOS[partes[1]] + alteracion) / 12 + int(partes[3]) - 4)


def leer_muestra(nombre, datos):
    muestra = datos["muestra"]
    exigir(isinstance(muestra, str) and muestra.lower().endswith(".wav"),
           f"muestra de {nombre}", "el nombre de un archivo .wav")
    carpeta = Path(datos["carpeta"]).resolve()
    ruta = (carpeta / muestra).resolve()
    # Un estilo ajeno no debe leer archivos de otros sitios.
    exigir(ruta.is_relative_to(carpeta), f"muestra de {nombre}",
           "un archivo de la carpeta del estilo, o de una carpeta dentro de ella")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", wavfile.WavFileWarning)
        samplerate, audio = wavfile.read(ruta)
    if audio.dtype == np.uint8:
        audio = audio.astype(float) - 128
    audio = np.nan_to_num(audio.astype(float))
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    exigir(2 <= len(audio) <= MAXIMO_MUESTRA * samplerate and np.abs(audio).max() > 0,
           f"muestra de {nombre}", f"un WAV con sonido, de hasta {MAXIMO_MUESTRA} segundos")
    audio /= np.abs(audio).max()

    original = leer_nota(nombre, datos["nota"]) if "nota" in datos else None
    bucle = datos.get("bucle")
    if bucle is not None:
        exigir(es_lista(bucle, lambda s: es_numero(s, 0, len(audio) / samplerate))
               and len(bucle) == 2 and bucle[1] - bucle[0] >= 0.01, f"bucle de {nombre}",
               "[inicio, fin] en segundos, dentro de la muestra")
    return lambda frecuencia, t: reproducir(
        audio, samplerate, frecuencia / original if original else 1, bucle, t)


def reproducir(audio, samplerate, velocidad, bucle, t):
    """Lee la muestra más rápido o más lento para afinarla, y repite el bucle si lo hay."""
    paso = velocidad * samplerate * (t[1] - t[0])  # muestras del original por cada una de salida
    if paso > 1:  # quita los agudos que no caben, que sonarían como ruido
        audio = sosfilt(butter(6, 0.9 / paso, output="sos"), audio)
    posicion = t * velocidad * samplerate
    if bucle:
        inicio, fin = (segundos * samplerate for segundos in bucle)
        dentro = posicion > fin
        posicion[dentro] = inicio + (posicion[dentro] - inicio) % (fin - inicio)
    onda = np.interp(posicion, np.arange(len(audio)), audio, right=0)
    if not bucle:  # evita un chasquido si la muestra se corta en seco
        onda *= np.clip((len(audio) - posicion) / (0.005 * velocidad * samplerate), 0, 1)
    return onda
