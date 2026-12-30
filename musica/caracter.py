"""El carácter de cada instrumento: más suave, más brillante o más roto según la semilla.

Se anota en las notas y se aplica al mezclar, así que no cambia la partitura. El volumen queda
igual.
"""

import random
from dataclasses import replace

import numpy as np
from scipy.signal import butter, sosfilt

CARACTERES = ["suave", "brillante", "roto"]
BATERIA = ("bombo", "caja", "platillo", "remate")
SUAVIZAR = 0.65  # parte de los agudos que se quita: hasta 9 dB en el instrumento solo
ABRILLANTAR = 1.0  # lo que se añade de medios agudos: hasta 6 dB en el instrumento solo
SIN_CHILLAR = 0.4  # lo que se quita después a los agudos altos, para que el brillo no chille
CORTE = 1200  # Hz desde los que se suaviza
PRESENCIA = [1100, 3000]  # Hz que se realzan para dar brillo
CHILLIDO = 5000  # Hz desde los que se contiene
EN_LA_VOZ = 0.6  # la voz cambia menos que los demás
# Con amplificador: cuánto cambia la distorsión, y el corte de agudos del altavoz.
MENOS_ROTO, MAS_ROTO = -0.3, 0.3
ALTAVOZ_SUAVE, ALTAVOZ_ROTO = 0.75, 0.9
MUESTRAS = 2 ** 20  # las que se miden para igualar el volumen


def posibles_de(instrumento):
    """Los que admite: los que diga su archivo o, si no dice nada, según tenga amplificador."""
    if instrumento.caracter is not None:
        return instrumento.caracter
    return CARACTERES if instrumento.distorsion else CARACTERES[:2]


def familia_de(evento):
    """Los de una familia cambian juntos, como las guitarras de los dos lados."""
    return "bateria" if evento.voz in BATERIA else evento.instrumento.split("_")[0]


def dar_caracter(plan, partitura, orquesta):
    """Anota en cada nota el carácter que la semilla da a su instrumento, con su propio azar."""
    if not plan.estilo.caracter:
        return partitura
    elegidos = {}

    def elegir(familia):
        """Entre lo que admite alguno de la familia, o quedarse como siempre."""
        admiten = {c for nombre, instrumento in orquesta.instrumentos.items()
                   if nombre.split("_")[0] == familia for c in posibles_de(instrumento)}
        opciones = CARACTERES[:2] if familia == "bateria" else [
            c for c in CARACTERES if c in admiten]
        azar = random.Random(repr(("caracter", plan.tonica, plan.tempo, plan.modo, familia)))
        return azar.choice(["", *opciones])

    def caracter(evento):
        familia, instrumento = familia_de(evento), orquesta.instrumentos[evento.instrumento]
        if familia not in elegidos:
            elegidos[familia] = elegir(familia)
        # La voz sin letra queda como estaba.
        vale = elegidos[familia] in posibles_de(instrumento) and (
            evento.letra or not instrumento.es_voz)
        return elegidos[familia] if vale else ""

    return [replace(e, caracter=caracter(e)) for e in partitura]


def ajustar_amplificador(instrumento, caracter):
    """El mismo instrumento, con el amplificador más limpio o más forzado."""
    if not instrumento.distorsion or caracter not in ("suave", "roto"):
        return instrumento
    cambio, corte = ((MENOS_ROTO, ALTAVOZ_SUAVE) if caracter == "suave"
                     else (MAS_ROTO, ALTAVOZ_ROTO))
    distorsion = min(1, max(0.5 * instrumento.distorsion, instrumento.distorsion + cambio))
    return replace(instrumento, distorsion=distorsion, altavoz=corte * instrumento.altavoz)


def aplicar_caracter(pista, caracter, samplerate, fuerza=1):
    """Cambia el color de un canal. No añade agudos por encima de los que se realzan."""
    def filtrar(x, tipo, hz):
        return sosfilt(butter(1, hz, tipo, fs=samplerate, output="sos"), x)

    if caracter == "suave":
        return pista - fuerza * SUAVIZAR * filtrar(pista, "highpass", CORTE)
    if caracter == "brillante":
        viva = pista + fuerza * ABRILLANTAR * filtrar(pista, "bandpass", PRESENCIA)
        return viva - fuerza * SIN_CHILLAR * filtrar(viva, "highpass", CHILLIDO)
    return pista


def romper(pista, saturar, samplerate):
    """Fuerza un instrumento sin amplificador, como un previo de válvulas."""
    pico = np.abs(pista).max(initial=0)
    if not pico:
        return pista
    caliente = saturar(pista / pico, 6, 0.3)
    corte = butter(2, 3500, fs=samplerate, output="sos")
    return pico * (0.2 * pista / pico + 0.8 * sosfilt(corte, caliente))


def igualar_nivel(pista, original, desde=0):
    """La pista con el nivel medio que tenía la original, medido desde que empieza a sonar."""
    tramo = slice(desde, desde + MUESTRAS)
    antes, ahora = (float(np.mean(np.square(x[tramo]))) for x in (original, pista))
    return pista * np.sqrt(antes / ahora) if ahora > 0 and antes > 0 else pista
