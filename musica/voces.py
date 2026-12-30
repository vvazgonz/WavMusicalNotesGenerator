"""Voces que cantan la melodía entera como una sola línea, con sílabas, ligados y respiración.

No cambian la partitura: la octava, la letra y los ligados se deciden aquí, al sintetizar.
"""

import random
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

import numpy as np
from scipy.signal import butter, sosfilt, sosfiltfilt

from .comprobar import es_numero, exigir
from .estilos import FRASES

CONTROL = 441  # instantes por segundo en que se recalcula la boca
BLOQUE = 256  # instantes que se calculan a la vez, para que quepan en la caché
SILENCIO = 1e-9  # nivel por debajo del cual no se calcula nada

VOCALES = {  # Hz de las cinco resonancias de la boca
    "soprano": {"a": (900, 1350, 2950, 4000, 5100), "o": (540, 980, 2900, 3900, 5100),
                "e": (600, 2200, 3050, 4100, 5150)},
    "mujer": {"a": (850, 1250, 2800, 3800, 4900), "o": (500, 900, 2750, 3700, 4900),
              "e": (560, 2100, 2900, 3900, 4950)},
    "hombre": {"a": (720, 1100, 2500, 3000, 3700), "o": (450, 820, 2450, 2950, 3650),
               "e": (500, 1750, 2500, 3050, 3700)},
    "bajo": {"a": (620, 980, 2350, 2750, 3300), "o": (400, 740, 2300, 2700, 3250),
             "e": (440, 1580, 2350, 2800, 3300)},
}
ANCHOS = np.array([80, 95, 130, 180, 250])
# Consonantes sonoras: duración, nivel, resonancias que imponen y cierre de los agudos.
CONSONANTES = {"m": (0.075, 0.35, (260, 1050, 2200), 0.12),
               "n": (0.065, 0.38, (270, 1500, 2500), 0.15),
               "l": (0.055, 0.55, (350, 1200, 2700), 0.5),
               "d": (0.035, 0.05, (300, 1700, 2600), 0.3), "": (0, 1, None, 1)}
SILABAS = tuple((consonante, vocal) for consonante in "mnld" for vocal in "aoe")

# Aire y tensión de cada voz.
TIPOS = {"soprano": (0.03, 0.6), "mujer": (0.03, 1.05), "hombre": (0.025, 1.15),
         "bajo": (0.02, 1.3)}
# Hz alrededor de los que canta cada una, y de los que no pasa ninguna frase.
REGISTROS = {"soprano": (622, 1110), "mujer": (311, 740), "hombre": (311, 520),
             "bajo": (155, 330)}

# Coro: tono más grave en Hz, paneo y nivel de cada cuerda. La canta más de uno.
CUERDAS = {"soprano": (330, -0.35, 0.7), "mujer": (208, 0.35, 0.85), "hombre": (147, 0.15, 0.9),
           "bajo": (82, -0.1, 1.0)}
CANTANTES_POR_CUERDA = 2
SILABAS_CORO = (("", "a"), ("", "o"))
AIRE_CORO, TENSION_CORO = 0.035, 0.75

LIGADO = 0.13  # segundos; con un hueco menor, las notas se unen
RESPIRO = 0.3  # segundos; con uno mayor, empieza otra frase
A_LA_VEZ = 0.03  # segundos; de las notas que empiezan juntas, se canta la más aguda
NOTAS_POR_FRASE = 3  # menos no se mudan solas de octava
POCAS = 0.25  # parte de las frases que pueden cantarse una octava por debajo del resto
ESPERA = 1.5  # segundos; los silencios más largos de un coro no se calculan
ENTRADA = 0.5  # segundos que se guardan antes de cada entrada, para la respiración
HILOS = 4  # tomas que se cantan a la vez
REALCE = 4  # dB que sube el coro donde destaca
APARTE = -2  # dB que bajan entonces las guitarras con distorsión
NIVEL = 0.29  # nivel medio cantando, para que el volumen valga como en los demás instrumentos
AJUSTES_CANTO = {"aire": (0, 0.3), "tension": (0, 2)}


@dataclass(frozen=True)
class Letra:
    """Quién canta una nota y qué sílabas le tocan. No forma parte de la partitura."""
    cantante: str  # instrumento con timbre de canto
    semilla: int  # la de la canción: expresión y respiraciones
    seccion: int = 0
    silabas: int = 0  # semilla de la letra: las secciones con la misma empiezan igual
    destaca: bool = False  # el coro, donde la banda toca más fuerte


@dataclass(frozen=True)
class Nota:
    inicio: float
    fin: float
    frecuencia: float
    fuerza: float
    letra: Letra = None


def leer_canto(nombre, datos):
    """Un timbre { canto = { tipo = "mujer", doble = true } }."""
    if sobran := [campo for campo in datos if campo != "canto"]:
        raise ValueError(f"'{nombre}' no admite: {', '.join(sobran)}; "
                         "los ajustes de la voz van dentro de 'canto'")
    canto, campos = datos["canto"], ["tipo", "doble", *AJUSTES_CANTO]
    exigir(isinstance(canto, dict) and set(canto) <= set(campos) and "tipo" in canto,
           f"canto de {nombre}", f"una tabla como {{ tipo = \"mujer\" }}; hay: {', '.join(campos)}")
    tipos = TIPOS | {"coro": (AIRE_CORO, TENSION_CORO)}
    exigir(canto["tipo"] in list(tipos), f"tipo de {nombre}", f"una voz: {', '.join(tipos)}")
    exigir(type(canto.get("doble", False)) is bool, f"doble de {nombre}", "true o false")
    aire, tension = tipos[canto["tipo"]]
    ajustes = {"aire": aire, "tension": tension, "doble": False} | canto
    for campo, (minimo, maximo) in AJUSTES_CANTO.items():
        exigir(es_numero(ajustes[campo], minimo, maximo), f"{campo} de {nombre}",
               f"un número de {minimo} a {maximo}")
    return (Coro if canto["tipo"] == "coro" else Canto)(**ajustes)


# --- Quién canta y qué -----------------------------------------------------

def repartir_letra(plan, partitura, orquesta):
    """Anota en las notas cantadas la voz y la letra que elige la semilla, con su propio azar."""
    clave = (plan.tonica, plan.tempo, plan.modo)
    elegida, cantantes = None, plan.estilo.cantantes
    if plan.arreglo and plan.arreglo.cantantes is not None:
        cantantes = plan.arreglo.cantantes
    if cantantes:
        elegida = random.Random(repr(("cantante", *clave))).choice(cantantes)

    def cantante(nombre):
        instrumento = orquesta.instrumentos.get(nombre)
        if instrumento and isinstance(instrumento.onda, Canto):
            return nombre
        return elegida if instrumento and instrumento.es_voz else None

    def letra(evento):
        seccion = plan.seccion_de(evento) + plan.es_anacrusa(evento)
        vuelta = plan.vuelta_de(seccion)
        # En una vuelta de blues, la segunda frase repite la letra de la primera.
        frase = int(vuelta[1] == FRASES - 1) if vuelta else 0
        parte = (*clave, plan.nombre_seccion(seccion), frase)
        quien = cantante(evento.instrumento)
        coral = isinstance(orquesta.instrumentos[quien].onda, Coro)
        return Letra(quien, zlib.crc32(repr(clave).encode()), seccion,
                     zlib.crc32(repr(parte).encode()),
                     coral and plan.nombre_seccion(seccion) == "B")

    return [replace(e, letra=letra(e)) if cantante(e.instrumento) else e for e in partitura]


def elegir_silabas(notas, silabas, azar):
    """Una sílaba por nota; las notas breves ligadas siguen a veces en la misma vocal."""
    elegidas, anterior = [], None
    for i, nota in enumerate(notas):
        ligada = i and nota.inicio - notas[i - 1].fin < LIGADO
        if ligada and nota.fin - nota.inicio < 0.32 and azar.random() < 0.45:
            elegidas.append(("", anterior[1]))
        else:
            opciones = [silaba for silaba in silabas if silaba != anterior] or list(silabas)
            anterior = opciones[azar.integers(len(opciones))]
            elegidas.append(anterior)
    return elegidas


def escribir_letra(notas, silabas=SILABAS):
    """Las sílabas de toda la melodía; cada sección empieza su letra desde el principio."""
    texto, inicio = [], 0
    for i in range(1, len(notas) + 1):
        if i == len(notas) or notas[i].letra.seccion != notas[inicio].letra.seccion:
            azar = np.random.default_rng(notas[inicio].letra.silabas)
            texto += elegir_silabas(notas[inicio:i], silabas, azar)
            inicio = i
    return texto


# --- Registro --------------------------------------------------------------

def separar_frases(notas):
    """Grupos de notas entre respiraciones; los muy cortos se quedan con el anterior."""
    frases = []
    for i, nota in enumerate(notas):
        if not i or nota.inicio - notas[i - 1].fin >= RESPIRO and len(
                frases[-1]) >= NOTAS_POR_FRASE:
            frases.append([])
        frases[-1].append(nota)
    if len(frases) > 1 and len(frases[-1]) < NOTAS_POR_FRASE:
        frases[-2:] = [frases[-2] + frases[-1]]
    return frases


def situar(notas, tipo):
    """Lleva la melodía al registro de la voz, en una sola octava si se puede.

    Si pocas frases se salen por arriba, bajan solo ellas, enteras; si son más, baja la canción.
    """
    centro, techo = REGISTROS[tipo]
    octavas = round(np.log2(centro / np.median([nota.frecuencia for nota in notas])))
    frases = separar_frases(notas)
    altas = [max(nota.frecuencia for nota in frase) * 2 ** octavas > techo for frase in frases]
    if np.mean(altas) > POCAS:
        octavas -= 1
        altas = [False] * len(frases)
    return [replace(nota, frecuencia=nota.frecuencia * 2 ** (octavas - alta))
            for frase, alta in zip(frases, altas) for nota in frase]


def ordenar(eventos):
    """Las notas en orden y de una en una."""
    notas = []
    for e in sorted(eventos, key=lambda e: (e.inicio, e.frecuencia)):
        nota = Nota(e.inicio, e.inicio + e.duracion, e.frecuencia, e.intensidad,
                    e.letra or Letra("", 7))
        if notas and nota.inicio - notas[-1].inicio < A_LA_VEZ:
            if nota.frecuencia > notas[-1].frecuencia:
                notas[-1] = replace(nota, inicio=notas[-1].inicio)
        else:
            notas.append(nota)
    return notas


# --- Canto -----------------------------------------------------------------

@dataclass(frozen=True)
class Canto:
    """El timbre de una voz. No suena nota a nota: canta la melodía completa."""
    tipo: str
    aire: float
    tension: float
    doble: bool = False

    def interpretar(self, eventos, samplerate):
        """La melodía en estéreo, con el mismo nivel medio en todas las canciones."""
        notas = situar(ordenar(eventos), self.tipo)
        texto, semilla = escribir_letra(notas), notas[0].letra.semilla
        pista = self.doblar(notas, texto, semilla, samplerate) if self.doble else np.column_stack(
            [self.cantar(notas, texto, np.random.default_rng(semilla), samplerate)] * 2)
        return igualar(pista)

    def cantar(self, notas, texto, azar, samplerate):
        return cantar(notas, texto, azar, self.tipo, self.aire, self.tension, samplerate)

    def doblar(self, notas, texto, semilla, samplerate, desfase=0.018):
        """Dos tomas más de la misma voz y la misma letra, una a cada lado."""
        azar = np.random.default_rng(21)
        tomas = [(notas, np.random.default_rng(semilla))]
        for variante in (31, 32):
            tomas.append((desplazar(notas, azar, desfase),
                          np.random.default_rng([semilla, variante])))
        with ThreadPoolExecutor(3) as hilos:
            cantadas = list(hilos.map(
                lambda toma: self.cantar(toma[0], texto, toma[1], samplerate), tomas))
        return unir_tomas(*cantadas)


@dataclass(frozen=True)
class Coro(Canto):
    """Cuatro cuerdas, cada una con sus cantantes. El campo voz de cada nota dice de quién es."""

    def interpretar(self, eventos, samplerate):
        """El coro en estéreo; si las notas no son de ninguna cuerda, las cantan todas."""
        originales = eventos
        eventos, tramos = quitar_esperas(eventos)
        azar, tomas = np.random.default_rng(40), []
        for i, (cuerda, (_, paneo, nivel)) in enumerate(CUERDAS.items()):
            suyas = [e for e in eventos if e.voz == cuerda]
            if not suyas and any(e.voz in CUERDAS for e in eventos):
                continue
            notas = ordenar(suyas) if suyas else situar(ordenar(eventos), cuerda)
            texto = escribir_letra(notas, SILABAS_CORO)
            for cantante in range(CANTANTES_POR_CUERDA):
                propias = desplazar(notas, azar, 0.022)
                propio = np.random.default_rng([notas[0].letra.semilla, 50 + 10 * i + cantante])
                lado = np.clip(paneo + (0.3 if cantante else -0.3), -1, 1)
                tomas.append((cuerda, propias, texto, propio, lado, nivel))

        def tomar(toma):
            cuerda, notas, texto, propio, lado, nivel = toma
            voz = cantar(notas, texto, propio, cuerda, self.aire, self.tension, samplerate)
            angulo = (lado + 1) * np.pi / 4
            return (nivel * voz / np.sqrt(np.mean(voz ** 2, dtype=float)),
                    (np.cos(angulo), np.sin(angulo)))

        fin = max(nota.fin for _, notas, *_ in tomas for nota in notas) + 0.7
        seguida = np.zeros((int(fin * samplerate), 2), np.float32)
        with ThreadPoolExecutor(HILOS) as hilos:
            for voz, lados in hilos.map(tomar, tomas):
                for canal, peso in enumerate(lados):
                    seguida[:len(voz), canal] += peso * voz
        pista = devolver_esperas(igualar(seguida), tramos, samplerate)
        if not any(e.letra and e.letra.destaca for e in originales):
            return pista
        return pista * curva_de_destacar(originales, len(pista), REALCE, samplerate)[:, None]


def curva_de_destacar(eventos, muestras, decibelios, samplerate):
    """Cuánto cambia el volumen en cada instante: esos decibelios donde el coro destaca."""
    paso = round(samplerate / CONTROL)
    donde = np.zeros(muestras // paso + 2)
    for e in eventos:
        if e.letra and e.letra.destaca:
            # El margen une las respiraciones, para que el volumen no suba y baje en ellas.
            donde[int(e.inicio * CONTROL):int((e.inicio + e.duracion + 0.3) * CONTROL)] = 1
    return en_muestras(10 ** (decibelios * suavizar(donde, 0.3) / 20), paso, muestras)


def quitar_esperas(eventos):
    """Acerca lo que canta cada sección, para no calcular los silencios largos.

    Da también los tramos: cuándo empieza cada uno así, y cuánto se ha adelantado.
    """
    juntos, tramos, fin, adelanto = [], [], -np.inf, 0
    for e in sorted(eventos, key=lambda e: e.inicio):
        if e.inicio - fin > ESPERA:
            sitio = ENTRADA if not tramos else fin - adelanto + ESPERA
            adelanto = max(adelanto, e.inicio - sitio)
            tramos.append((e.inicio - adelanto - ENTRADA, adelanto))
        fin = max(fin, e.inicio + e.duracion)
        juntos.append(replace(e, inicio=e.inicio - adelanto))
    return juntos, tramos


def devolver_esperas(seguida, tramos, samplerate):
    """Lleva cada tramo a su sitio."""
    cortes = [max(0, int(desde * samplerate)) for desde, _ in tramos] + [len(seguida)]
    pasos = [int(adelanto * samplerate) for _, adelanto in tramos]
    pista = np.zeros((len(seguida) + pasos[-1], 2), np.float32)
    for desde, hasta, paso in zip(cortes, cortes[1:], pasos):
        pista[desde + paso:hasta + paso] = seguida[desde:hasta]
    return pista


def igualar(pista):
    """Le da el nivel medio de siempre. Solo cuenta mientras canta, no los silencios."""
    potencia = np.mean(pista ** 2, axis=1)
    media = np.sqrt(potencia[potencia > 1e-3 * potencia.max()].mean(dtype=float))
    return pista * (NIVEL / media)


def desplazar(notas, azar, desfase):
    """Las mismas notas, cada una un poco antes o después."""
    movidas = []
    for nota in notas:
        inicio = max(0, nota.inicio + azar.normal(0, desfase))
        movidas.append(replace(nota, inicio=inicio, fin=inicio + nota.fin - nota.inicio))
    return movidas


def unir_tomas(centro, izquierda, derecha):
    pista = np.zeros((max(map(len, (centro, izquierda, derecha))), 2), np.float32)
    for canal, lado in enumerate((izquierda, derecha)):
        pista[:len(centro), canal] += centro
        pista[:len(lado), canal] += 0.45 * lado
    return pista


def suavizar(x, segundos, fs=CONTROL):
    n = max(1, int(segundos * fs))
    ventana = np.hanning(n + 2)[1:-1]
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), "edge"), ventana / ventana.sum(),
                       "valid")


def gesticular(notas, texto, azar, tipo, n):
    """Lo que hace la boca en cada instante: tono, nivel, resonancias, cierre, vibrato y aire."""
    tono, nivel, vibrato, soplos = (np.zeros(n) for _ in range(4))
    resonancias, cierre = np.zeros((n, 5)), np.ones(n)
    previo = 0
    for i, (nota, (consonante, vocal)) in enumerate(zip(notas, texto)):
        hueco = nota.inicio - notas[i - 1].fin if i else np.inf
        ultima = i + 1 == len(notas) or notas[i + 1].inicio - nota.fin >= LIGADO
        a = int(nota.inicio * CONTROL)
        b = max(a + 1, int((nota.fin if ultima else notas[i + 1].inicio) * CONTROL))
        dura, baja, imponen, tapa = CONSONANTES[consonante]
        # La consonante se adelanta, para que la vocal caiga en el pulso.
        a = max(previo - int(0.1 * CONTROL) if i else 0, a - int(0.8 * dura * CONTROL), 0)
        tono[min(previo, a):b] = np.log2(nota.frecuencia)
        if hueco >= LIGADO:  # entra algo por debajo y sube
            m = min(b - a, int(0.09 * CONTROL))
            tono[a:a + m] -= azar.uniform(0.5, 1.4) / 12 * (1 - np.linspace(0, 1, m)) ** 2
        # Nadie dice dos veces igual la misma vocal.
        objetivo = np.array(VOCALES[tipo][vocal], float) * azar.normal(1, 0.035, 5)
        objetivo[0] = max(objetivo[0], 1.05 * nota.frecuencia)  # como los cantantes al subir
        resonancias[min(previo, a):b] = objetivo
        arco = 0.88 + 0.12 * np.sin(np.pi * np.minimum(1, np.linspace(0, 1, b - a) * 1.2))
        nivel[a:b] = (0.55 + 0.45 * nota.fuerza) * arco * azar.uniform(0.85, 1.05)
        if ultima:  # la frase se relaja al acabar
            cola = min(b - a, int(0.18 * CONTROL))
            nivel[b - cola:b] *= np.linspace(1, 0.35, cola)
            tono[b - cola:b] -= np.linspace(0, 0.35, cola) ** 2 / 12
        if (b - a) / CONTROL > 0.35:
            vibrato[a:b] = np.interp(np.arange(b - a) / CONTROL, [0.22, 0.6], [0, 1])
        c = min(int(dura * CONTROL), (b - a) // 3)
        if c:
            nivel[a:a + c] *= baja
            resonancias[a:a + c, :3] = imponen
            cierre[a:a + c] = tapa
        if i and hueco > RESPIRO:  # toma aire antes de la frase
            r = int(0.22 * CONTROL)
            s = max(0, a - r - int(0.03 * CONTROL))
            soplos[s:s + r] = np.hanning(r) * 0.5
        previo = b
    tono[previo:] = tono[previo - 1]
    resonancias[previo:] = resonancias[previo - 1]

    tono = suavizar(tono, 0.075)  # se desliza de nota a nota
    resonancias = np.column_stack([suavizar(x, 0.05) for x in resonancias.T])
    nivel, cierre = suavizar(nivel, 0.045), suavizar(cierre, 0.035)
    deriva = suavizar(azar.normal(0, 1, n), 0.25)
    temblor = suavizar(azar.normal(0, 1, n), 0.012)
    ritmo = 5.3 + 0.5 * deriva / (deriva.std() + 1e-9)
    amplitud = 1 + 0.35 * suavizar(azar.normal(0, 1, n), 0.4) * 8
    ondula = amplitud.clip(0.5, 1.5) * np.sin(2 * np.pi * np.cumsum(ritmo) / CONTROL)
    vibrato = suavizar(vibrato, 0.06)
    tono += (38 * vibrato * ondula + 7 * deriva / deriva.std()
             + 3 * temblor / temblor.std()) / 1200
    nivel *= 1 + 0.07 * vibrato * ondula + 0.02 * temblor / temblor.std()
    return tono, nivel, resonancias, cierre, soplos


def cantar(notas, texto, azar, tipo, aire, tension, samplerate):
    """Una toma, con pico 1. El azar mueve la entonación, el color y el aire, no la letra."""
    total = notas[-1].fin + 0.6
    n = int(total * CONTROL) + 1
    tono, nivel, resonancias, cierre, soplos = gesticular(notas, texto, azar, tipo, n)
    paso, m = round(samplerate / CONTROL), int(total * samplerate)

    def filtrar(x, orden, hz, clase):
        return sosfilt(butter(orden, hz, clase, fs=samplerate, output="sos"), x)

    def ruido():
        return azar.normal(0, 1, m).astype(np.float32)

    # Pequeñas irregularidades de un ciclo al siguiente, como las de unas cuerdas vocales.
    grano = filtrar(azar.normal(0, 1, m), 1, 70, "lowpass").astype(np.float32)
    grano /= grano.std()
    fase = np.cumsum(2 ** en_muestras(tono, paso, m, float) * (1 + 0.006 * grano))
    fase = (2 * np.pi * (fase / samplerate % 1)).astype(np.float32)
    anchos = ANCHOS * (1.25 if tipo in ("mujer", "soprano") else 1)
    onda = sumar_armonicos(fase, paso, 2 ** tono, nivel, resonancias, cierre, anchos,
                           1.55 - 0.35 * tension * np.clip(nivel, 0, 1))
    onda *= 1 + 0.05 * np.roll(grano, 500)
    del grano

    # El aire pasa a golpes, al ritmo de las cuerdas vocales; al inspirar, seguido.
    referencia = np.sqrt(np.mean(onda[np.abs(onda) > 1e-6] ** 2, dtype=float))
    soplo = ruido()
    alto = filtrar(soplo, 2, [1800, 6500], "bandpass")
    inspira = 0.6 * filtrar(soplo, 1, [900, 2600], "bandpass") + alto
    del soplo
    np.sin(fase, out=fase)
    onda += referencia * aire * 2.2 * alto * en_muestras(nivel, paso, m) * (0.6 + 0.4 * fase)
    onda += referencia * aire * 3 * inspira * en_muestras(soplos, paso, m)
    del alto, inspira, fase
    onda = filtrar(onda.astype(float), 2, 110, "highpass")
    # Iguala un poco las notas en que un armónico cae justo en una resonancia.
    envolvente = np.sqrt(sosfiltfilt(butter(1, 6, fs=samplerate, output="sos"),
                                     onda ** 2).clip(1e-12))
    envolvente /= envolvente.max()
    onda *= (envolvente + 0.02) ** -0.45
    return (onda / np.abs(onda).max()).astype(np.float32)


def en_muestras(x, paso, m, tipo=np.float32):
    """Los valores de cada instante, unidos en línea recta y a tantos por muestra."""
    avance = np.arange(paso, dtype=tipo) / paso
    antes, despues = x[:-1, None].astype(tipo), x[1:, None].astype(tipo)
    muestras = (antes + (despues - antes) * avance).ravel()
    return np.pad(muestras, (0, max(0, m - len(muestras))), "edge")[:m]


def sumar_armonicos(fase, paso, fundamental, nivel, resonancias, cierre, anchos, pendiente):
    """La suma de armónicos, por bloques y solo donde canta.

    Cada armónico se obtiene del anterior con un giro, en vez de calcular su seno. La boca los
    refuerza y los desfasa como unas resonancias en serie: sin el desfase suena a sintetizador.
    """
    # Una fila por instante: entre él y el siguiente, los valores cambian en línea recta.
    filas, m = len(fundamental) - 1, len(fase)
    onda = np.zeros((filas, paso), np.float32)
    fase = np.pad(fase, (0, max(0, onda.size - m)))[:onda.size].reshape(filas, paso)
    avance = np.arange(paso, dtype=np.float32) / paso
    cantan = np.flatnonzero(np.maximum(nivel[:-1], nivel[1:]) > SILENCIO)
    for inicio in range(0, len(cantan), BLOQUE):
        tramo = cantan[inicio:inicio + BLOQUE]
        extremos = np.concatenate([tramo, tramo + 1])
        bocas = resonar(fundamental[extremos], nivel[extremos], resonancias[extremos] ** 2,
                        cierre[extremos], anchos, pendiente[extremos])
        giro = np.exp(1j * fase[tramo])
        vuelta, valor = np.ones_like(giro), np.empty_like(giro)
        suma = np.zeros(giro.shape, np.float32)
        for antes, despues in zip(bocas[:, :len(tramo), None], bocas[:, len(tramo):, None]):
            # Sin pedir memoria en cada vuelta, los hilos no se esperan unos a otros.
            np.multiply(vuelta, giro, out=vuelta)
            np.multiply(despues - antes, avance, out=valor)
            np.add(valor, antes, out=valor)
            np.multiply(valor, vuelta, out=valor)
            np.add(suma, valor.imag, out=suma)
        onda[tramo] = suma
    onda = onda.ravel()
    return np.pad(onda, (0, max(0, m - len(onda))))[:m]


def resonar(fundamental, nivel, centros, cierre, anchos, pendiente):
    """Lo que hace la boca con cada armónico (filas) en cada instante: ganancia y desfase."""
    k = np.arange(1, int(8000 / fundamental.min()) + 1)[:, None]
    f = k * fundamental
    # La glotis: a más fuerza, más brillo. En las notas flojas domina la fundamental.
    pesos = k ** -pendiente * nivel * cierre ** np.minimum(k - 1, 4) * np.where(
        f < 8000, np.clip((8500 - f) / 2500, 0, 1), 0)
    bocas = pesos.astype(complex)
    for centro, ancho in zip(centros.T, anchos):
        # Cada resonancia es F² / (F² - f² + iBf).
        bocas *= centro / (centro - f ** 2 + 1j * ancho * f)
    return bocas.astype(np.complex64)
