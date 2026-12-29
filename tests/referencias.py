"""Huellas de las piezas de cada estilo, para saber si un cambio altera lo que ya sonaba.

    python -m tests.referencias             # añade los estilos que no tengan referencia
    python -m tests.referencias rock metal  # rehace estos, porque se han cambiado a propósito
"""

import hashlib
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from musica.archivos import cargar_estilo, estilos_incluidos
from musica.mezcla import SAMPLERATE, mezclar_estereo
from musica.pieza import componer_pieza
from musica.plan import planificar

ARCHIVO = Path(__file__).parent / "referencias.json"
SEMILLAS = [5, 42]
BANDAS = [0, 150, 500, 1500, 5000, SAMPLERATE / 2]  # Hz
TRAMOS = 6
SUELO = -80  # dB; por debajo de esto no se compara
PROCESOS = 4  # cada uno ocupa memoria


def componer(nombre, semilla, cancion=False, modo=None, intro=None, forma=None):
    """Plan, partitura y orquesta, sorteados como en main.py."""
    estilo, orquesta = cargar_estilo(nombre)
    rng = random.Random(semilla)
    plan = planificar(rng, estilo, modo, cancion, None, intro, forma)
    return plan, componer_pieza(rng, plan, orquesta), orquesta


def huella_de_notas(partitura):
    notas = [(round(e.inicio, 6), round(e.duracion, 6), round(e.frecuencia, 4),
              round(e.intensidad, 6), e.instrumento, e.voz) for e in partitura]
    return hashlib.sha256(repr(notas).encode()).hexdigest()[:16]


def huella_de_audio(pista):
    """Nivel en dB de cada canal, tramo y banda: resiste cambios de redondeo, no de sonido."""
    niveles = [round(len(pista) / SAMPLERATE, 2)]
    for canal in pista.T:
        for tramo in np.array_split(canal, TRAMOS):
            potencia = np.abs(np.fft.rfft(tramo)) ** 2 / len(tramo) ** 2
            cortes = np.fft.rfftfreq(len(tramo), 1 / SAMPLERATE)
            for grave, agudo in zip(BANDAS, BANDAS[1:]):
                suma = potencia[(cortes >= grave) & (cortes < agudo)].sum()
                niveles.append(round(max(SUELO, 10 * np.log10(suma + 1e-12)), 2))
    return niveles


def notas_de(nombre):
    """La canción con la forma 1 es la de las favoritas que no apuntaron su forma."""
    clases = {"corta": (False, None), "canción": (True, None), "canción, forma 1": (True, 1)}
    return {f"{clase} {semilla}":
            huella_de_notas(componer(nombre, semilla, cancion, forma=forma)[1])
            for semilla in SEMILLAS for clase, (cancion, forma) in clases.items()}


def audio_de(nombre):
    _, partitura, orquesta = componer(nombre, SEMILLAS[0])
    return huella_de_audio(mezclar_estereo(partitura, orquesta.instrumentos))


def en_paralelo(funcion, nombres):
    with ProcessPoolExecutor(PROCESOS) as procesos:
        return dict(zip(nombres, procesos.map(funcion, nombres)))


def leer():
    return json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else {}


def actualizar(pedidos):
    guardadas = leer()
    estilos = estilos_incluidos()
    if ajenos := [nombre for nombre in pedidos if nombre not in estilos]:
        sys.exit(f"no existe el estilo {', '.join(ajenos)}; hay: {', '.join(estilos)}")
    nombres = pedidos or [nombre for nombre in estilos if nombre not in guardadas]
    audios = en_paralelo(audio_de, nombres)
    for nombre in nombres:
        guardadas[nombre] = {"notas": notas_de(nombre), "audio": audios[nombre]}
    vigentes = {nombre: guardadas[nombre] for nombre in estilos if nombre in guardadas}
    lineas = [f"{json.dumps(nombre)}: {json.dumps(datos, ensure_ascii=False)}"
              for nombre, datos in vigentes.items()]
    ARCHIVO.write_text("{\n" + ",\n".join(lineas) + "\n}\n", encoding="utf-8")
    print(f"Referencias guardadas: {', '.join(nombres) or 'ninguna nueva'}")


if __name__ == "__main__":
    actualizar(sys.argv[1:])
