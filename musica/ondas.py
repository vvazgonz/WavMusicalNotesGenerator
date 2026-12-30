"""Formas de onda: cada una recibe la frecuencia y los instantes de muestreo."""

import numpy as np
from scipy.signal import butter, sosfilt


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


def cuerda_electrica(frecuencia, t, pua, pastilla, vibrato, vibrato_hz, vibrato_tarda, brillo,
                     apagado, gesto=None):
    """Modos de una cuerda rígida de guitarra: los agudos se apagan antes que los graves.

    El punto donde se pulsa y el de la pastilla, en fracciones de la cuerda, dan el timbre.
    Con un gesto, la nota se estira al empezar, y el vibrato espera a que llegue.
    """
    rigidez = 1.2e-4  # separa los modos altos de los armónicos exactos
    tarda = vibrato_tarda + (gesto.fin if gesto else 0)
    desvio = (np.interp(t, [tarda, tarda + 0.33], [0, 1]) * vibrato
              * onda_senoidal(vibrato_hz, t))
    if gesto:
        desvio = (1 + desvio) * 2 ** (gesto.curva(t) / 12) - 1
    fase = 2 * np.pi * frecuencia * (t + np.cumsum(desvio) * (t[1] - t[0]))
    onda = np.zeros(len(t))
    for k in range(1, max(1, min(45, int(7000 / frecuencia))) + 1):
        peso = np.sin(np.pi * k * pua) * np.sin(np.pi * k * pastilla) / k ** (1 / brillo)
        caida = apagado * (0.6 + 0.28 * k + 0.004 * k * k) * (frecuencia / 200) ** 0.4
        onda += peso * np.exp(-caida * t) * np.sin(k * np.sqrt(1 + rigidez * k * k) * fase)
    return onda


def roce_de_pua(azar, samplerate):
    """El chasquido de la púa al soltar la cuerda, de pocos milisegundos."""
    largo = int(0.012 * samplerate)
    filtro = butter(1, [900, 3800], "bandpass", fs=samplerate, output="sos")
    return (0.35 * sosfilt(filtro, azar.uniform(-1, 1, largo))
            * np.exp(-np.arange(largo) / samplerate / 0.003))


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
