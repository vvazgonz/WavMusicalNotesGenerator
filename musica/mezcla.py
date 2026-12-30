"""Convierte la partitura en audio: síntesis, efectos y mezcla."""

import numpy as np
from scipy.signal import butter, oaconvolve, resample_poly, sosfilt

from .caracter import (
    EN_LA_VOZ, MUESTRAS, ajustar_amplificador, aplicar_caracter, igualar_nivel, romper,
)
from .ondas import onda_senoidal, ruido
from .partitura import interpretar
from .timbres import Cuerda
from .voces import APARTE, Canto, curva_de_destacar

SAMPLERATE = 44100


def sintetizar(evento, instrumento, ondas, samplerate=SAMPLERATE):
    """Audio de un evento; ondas guarda las ya calculadas, porque muchas notas se repiten."""
    adsr = instrumento.adsr
    if isinstance(instrumento.onda, Cuerda):  # ya trae su ataque, su caída y su final
        return evento.intensidad * instrumento.volumen * instrumento.onda.pulsar(
            evento.frecuencia, evento.duracion, adsr.relajacion, evento.inicio, ondas, samplerate,
            evento.gesto)
    total = evento.duracion + adsr.relajacion
    t = np.arange(int(np.ceil(total * samplerate)) + 1) / samplerate
    clave = (evento.frecuencia, len(t))
    if clave not in ondas:
        ondas[clave] = instrumento.onda(evento.frecuencia, t)
    return (evento.intensidad * instrumento.volumen * ondas[clave]
            * adsr.envolvente(t, evento.duracion))


def mezclar(partitura, instrumentos, samplerate=SAMPLERATE):
    """Suma todos los eventos en una pista float; pueden solaparse."""
    if not partitura:
        return np.zeros(0)
    partitura = interpretar(partitura, instrumentos)
    fin = max(e.inicio + e.duracion + instrumentos[e.instrumento].adsr.relajacion
              for e in partitura)
    pista = np.zeros(int(fin * samplerate) + 4)
    ondas = {nombre: {} for nombre in instrumentos}
    largo = 0
    for e in partitura:
        onda = sintetizar(e, instrumentos[e.instrumento], ondas[e.instrumento], samplerate)
        inicio = round(e.inicio * samplerate)
        pista[inicio:inicio + len(onda)] += onda
        largo = max(largo, inicio + len(onda))
    return pista[:largo]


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


def amplificar(pista, distorsion, samplerate):
    """Amplificador de guitarra: satura la suma de las notas y la pasa por un altavoz.

    Al saturar el acorde entero, y no cada nota, aparecen los tonos que lo hacen rugir.
    """
    ganancia = 40 ** distorsion
    # Sin tanto grave antes de saturar, los acordes no se emborronan.
    entrada = sosfilt(butter(1, 180, "highpass", fs=samplerate, output="sos"), pista)
    # El desplazamiento da una asimetría como la de una válvula.
    saturada = saturar(entrada, ganancia, 0.25)
    caja = butter(2, [110, 5000], "bandpass", fs=samplerate, output="sos")
    presencia = butter(1, [1500, 3500], "bandpass", fs=samplerate, output="sos")
    saturada = sosfilt(caja, saturada)
    return saturada + 1.8 * sosfilt(presencia, saturada)


def saturar(entrada, ganancia, desplazamiento):
    # Con cuatro veces más muestras, los armónicos nuevos no rebotan como notas falsas. Por
    # bloques, con un margen que después se descarta, para no ocupar tanta memoria.
    saturada, bloque, margen = np.zeros(len(entrada)), 2 ** 19, 256
    for inicio in range(0, len(entrada), bloque):
        desde = max(0, inicio - margen)
        tramo = resample_poly(entrada[desde:inicio + bloque + margen], 4, 1)
        tramo = resample_poly(
            np.tanh(ganancia * tramo + desplazamiento) - np.tanh(desplazamiento), 1, 4)
        parte = tramo[inicio - desde:inicio - desde + bloque]
        saturada[inicio:inicio + bloque] = parte[:len(entrada) - inicio]
    return saturada


def amplificar_con_altavoz(pista, distorsion, corte, samplerate):
    """Otro amplificador, más oscuro: realza los medios y el altavoz corta los agudos."""
    def filtrar(x, tipo, hz, orden=1):
        return sosfilt(butter(orden, hz, tipo, fs=samplerate, output="sos"), x)

    entrada = filtrar(pista, "highpass", 120)
    entrada = entrada + 0.5 * filtrar(entrada, "bandpass", [500, 1100])
    caja = filtrar(saturar(entrada, 40 ** distorsion, 0.35), "highpass", 85, 2)
    caja = (caja + 0.6 * filtrar(caja, "bandpass", [90, 180])
            + 0.5 * filtrar(caja, "bandpass", [1300, 2300]))
    return filtrar(caja, "lowpass", corte, 5)


def pasar_por_amplificador(pista, instrumento, samplerate):
    volumen = instrumento.volumen or 1  # el volumen regula la salida, no la saturación
    if instrumento.altavoz:
        return volumen * amplificar_con_altavoz(
            pista / volumen, instrumento.distorsion, instrumento.altavoz, samplerate)
    if instrumento.distorsion:
        return volumen * amplificar(pista / volumen, instrumento.distorsion, samplerate)
    return pista


def colorear(pista, eventos, instrumento, samplerate, fuerza=1):
    """El sonido del instrumento, por su amplificador y con el carácter que le dio la semilla."""
    caracter = eventos[0].caracter
    if not caracter:
        return pasar_por_amplificador(pista, instrumento, samplerate)
    suyo = ajustar_amplificador(instrumento, caracter)
    cambiada = pasar_por_amplificador(pista, suyo, samplerate)
    if caracter == "roto" and not instrumento.distorsion:
        cambiada = romper(cambiada, saturar, samplerate)
    cambiada = aplicar_caracter(cambiada, caracter, samplerate, fuerza)
    # Para igualar el volumen basta con un tramo del original.
    desde = round(min(e.inicio for e in eventos) * samplerate)
    original = pasar_por_amplificador(pista[:desde + MUESTRAS], instrumento, samplerate)
    return igualar_nivel(cambiada, original, desde)


def quien_canta(eventos, instrumento, instrumentos):
    """El timbre que canta esas notas, o None si no son de una voz con letra."""
    if isinstance(instrumento.onda, Canto):
        return instrumento.onda
    letra = eventos[0].letra
    return instrumentos[letra.cantante].onda if letra else None


def mezclar_estereo(partitura, instrumentos, samplerate=SAMPLERATE):
    """Sitúa cada instrumento entre los dos canales y añade la reverberación."""
    if not partitura:
        return np.zeros((0, 2))
    por_instrumento = {}
    for evento in partitura:
        por_instrumento.setdefault(evento.instrumento, []).append(evento)
    golpes = [evento.inicio for evento in partitura if evento.voz == "bombo"]
    destacan = [e for e in partitura if e.letra and e.letra.destaca]
    directo, envio, envio_catedral = (np.zeros((0, 2)) for _ in range(3))

    def sumar(total, estereo):
        if len(estereo) > len(total):
            total = np.pad(total, ((0, len(estereo) - len(total)), (0, 0)))
        total[:len(estereo)] += estereo
        return total

    for nombre in [nombre for nombre in instrumentos if nombre in por_instrumento]:
        instrumento = instrumentos[nombre]
        eventos = por_instrumento[nombre]
        angulo = (instrumento.paneo + 1) * np.pi / 4  # conserva la potencia al panear
        lados = np.array([np.cos(angulo), np.sin(angulo)])
        if cantante := quien_canta(eventos, instrumento, instrumentos):
            canales = instrumento.volumen * cantante.interpretar(eventos, samplerate).T
            estereo = lados * np.column_stack([
                colorear(canal, eventos, instrumento, samplerate, EN_LA_VOZ)
                for canal in canales])
        else:
            pista = mezclar(eventos, {nombre: instrumento}, samplerate)
            estereo = np.outer(colorear(pista, eventos, instrumento, samplerate), lados)
        if destacan and instrumento.distorsion:
            estereo *= curva_de_destacar(destacan, len(estereo), APARTE, samplerate)[:, None]
        if instrumento.tremolo:
            estereo = aplicar_tremolo(estereo, instrumento.tremolo, samplerate)
        if instrumento.bombeo:
            estereo = aplicar_bombeo(estereo, instrumento.bombeo, golpes, samplerate)
        directo = sumar(directo, estereo)
        envio = sumar(envio, instrumento.reverberacion * estereo)
        if instrumento.catedral:
            envio_catedral = sumar(envio_catedral, instrumento.catedral * estereo)

    # Por canales y sobre la misma pista: una canción larga ocupa mucha memoria.
    salas = [(envio, respuesta_de_sala(samplerate))]
    if len(envio_catedral):
        salas.append((envio_catedral, respuesta_de_sala(samplerate, duracion=4, retardo=0.04)))
    mezcla = np.zeros((max(len(e) + len(sala) - 1 for e, sala in salas), 2))
    for canal in (0, 1):
        for entrada, sala in salas:
            eco = oaconvolve(entrada[:, canal], sala[:, canal])
            mezcla[:len(eco), canal] += eco
    mezcla[:len(directo)] += directo
    return mezcla


def a_int16(pista, pico=0.8):
    """Normaliza la mezcla completa y la convierte una sola vez."""
    maximo = max(np.max(pista, initial=0), -np.min(pista, initial=0))
    if maximo > 0:
        pista = pista * (pico / maximo)
    return np.int16(np.round(pista * 32767))
