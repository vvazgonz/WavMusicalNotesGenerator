"""Convierte la partitura en audio: síntesis, efectos y mezcla."""

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from .ondas import onda_senoidal, ruido

SAMPLERATE = 44100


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
