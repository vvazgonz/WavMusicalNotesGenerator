"""Reúne las voces, las reparte entre los instrumentos y las humaniza."""

import math
import random
from dataclasses import replace

from .acompanamiento import (
    BATERIA, componer_acordes, componer_arpegio, componer_arpegio_inicial, componer_bajo,
    componer_bateria, componer_coro, componer_percusion, componer_remates,
)
from .melodia import componer_melodia, componer_respuesta
from .caracter import dar_caracter
from .coro import componer_a_cuatro, es_a_cuatro
from .arreglos import hacer_crecer, separar_fuertes, vestir
from .partitura import asignar_instrumento, humanizar
from .transiciones import enlazar_secciones
from .voces import repartir_letra
from .vueltas import vestir_vueltas

# El orden importa: cambiarlo altera la pieza que da cada semilla.
VOCES = {
    "melodia": componer_melodia,
    "acordes": componer_acordes,
    "bajo": componer_bajo,
    "bateria": componer_bateria,
    "coro": componer_coro,
    "arpegio": componer_arpegio,
}

# Las que se pueden pedir. La respuesta no está en VOCES porque depende de la melodía.
VOCES_PEDIBLES = [*VOCES, "respuesta"]
# Las voces a las que un estilo da instrumento: la batería se reparte por piezas, y "contraste"
# y "solo" son la melodía de esas secciones cuando la toca otro instrumento.
VOCES_ASIGNABLES = ["melodia", "contraste", "solo", "acordes", "bajo", "arpegio", "coro", *BATERIA,
                    "remate", "respuesta"]


def transportar(partitura, plan, voz):
    """Sube de tono desde la última A, si la canción lo pide."""
    if not plan.subida or voz == "bateria":
        return partitura
    razon = 2 ** (plan.subida / 12)
    return [replace(e, frecuencia=e.frecuencia * razon)
            if plan.seccion_de(e) >= plan.ultima_a() else e for e in partitura]


def suena(evento, plan, voz):
    """Si la sección incluye esa voz. Lo que lleva a la sección siguiente depende de ella."""
    def incluye(seccion):
        capas = plan.estilo.capas.get(plan.nombre_seccion(seccion))
        return capas is None or voz in capas or evento.voz in capas

    seccion = plan.seccion_de(evento)
    if plan.nombre_seccion(seccion) == "intro":
        intro = plan.estilo.intros[plan.intro]
        entrada = min(intro.get(voz, math.inf), intro.get(evento.voz, math.inf))
        if plan.compas_de_intro(plan.compas_de(evento)) >= entrada:
            return True
        # Antes de su entrada, una voz solo puede sonar para llevar a la primera A.
        return (plan.es_anacrusa(evento) and plan.nombre_seccion(seccion + 1) != "intro"
                and incluye(seccion + 1))
    return incluye(seccion) or (plan.es_anacrusa(evento) and incluye(seccion + 1))


def separar_melodia(partitura, plan, orquesta):
    """La B puede tocarla la voz de contraste, y los solos la suya; si faltan, otra las cubre."""
    candidatas = {"B": ["contraste"], "solo": ["solo", "contraste"]}
    partes = {}
    for evento in partitura:
        nombre = plan.nombre_seccion(plan.seccion_de(evento))
        voz = next((v for v in candidatas.get(nombre, []) if v in orquesta.voces), "melodia")
        partes.setdefault(voz, []).append(evento)
    return partes


def repartir_melodia(partitura, plan, orquesta):
    partes = separar_melodia(partitura, plan, orquesta)
    repartida = [evento for voz, parte in partes.items() if voz in orquesta.voces
                 for evento in asignar_instrumento(parte, orquesta.voces[voz][0], orquesta)]
    # Las notas sin instrumento se conservan, mudas, para no alterar el azar del resto.
    mudas = [] if "melodia" in orquesta.voces else partes.get("melodia", [])
    return sorted(repartida + mudas, key=lambda evento: evento.inicio)


def doblar(voz, partitura, plan, orquesta):
    """Lo que tocan los demás instrumentos de una voz: las mismas notas, cada uno a su manera."""
    if voz == "melodia":
        partes = separar_melodia(partitura, plan, orquesta)
    elif voz == "bateria":
        partes = {pieza: [e for e in partitura if e.voz == pieza] for pieza in BATERIA}
    else:
        partes = separar_fuertes(voz, partitura, plan)
    dobles = []
    for nombre_voz, parte in partes.items():
        for nombre in orquesta.voces.get(nombre_voz, ())[1:]:
            # Con azar propio, añadir un instrumento no altera a los demás.
            azar = random.Random(repr((plan.tonica, plan.tempo, nombre_voz, nombre)))
            if voz == "bateria":
                propia = [replace(golpe, instrumento=nombre) for golpe in parte]
            else:
                propia = asignar_instrumento(parte, nombre, orquesta)
            dobles += humanizar(azar, propia, orquesta.instrumentos)
    return dobles


def tocar_percusion(plan, orquesta):
    """La percusión propia y los remates, que suenan donde la batería o donde se los nombre."""
    partitura = []
    for pieza, golpes in (componer_percusion(plan) | {"remate": componer_remates(plan)}).items():
        golpes = [replace(e, intensidad=e.intensidad * plan.fuerza(e))
                  for e in vestir_vueltas(plan, pieza, golpes) if suena(e, plan, "bateria")]
        for nombre in orquesta.voces.get(pieza, ()):
            azar = random.Random(repr((plan.tonica, plan.tempo, pieza, nombre)))
            propia = [replace(golpe, instrumento=nombre) for golpe in golpes]
            partitura += humanizar(azar, propia, orquesta.instrumentos)
    return partitura


def tocar_arpegio_inicial(arpegio, plan, orquesta):
    """El arpegio de la primera A, si el estilo lo pide, en la octava del resto."""
    notas = [replace(e, intensidad=e.intensidad * plan.fuerza(e))
             for e in transportar(componer_arpegio_inicial(plan), plan, "arpegio")
             if suena(e, plan, "arpegio")]
    partitura = []
    for nombre in orquesta.voces.get("arpegio", ()):
        # Con azar propio, el resto de la pieza queda como estaba.
        azar = random.Random(repr((plan.tonica, plan.tempo, "arpegio inicial", nombre)))
        partitura += humanizar(azar, asignar_instrumento(notas, nombre, orquesta, arpegio),
                               orquesta.instrumentos)
    return partitura


def tocar_respuesta(melodia, plan, orquesta):
    partitura = []
    if "respuesta" in orquesta.voces:
        notas = [replace(e, intensidad=e.intensidad * plan.fuerza(e))
                 for e in transportar(componer_respuesta(plan, melodia), plan, "respuesta")
                 if suena(e, plan, "respuesta")]
        for nombre in orquesta.voces["respuesta"]:
            azar = random.Random(repr((plan.tonica, plan.tempo, "respuesta", nombre)))
            partitura += humanizar(azar, asignar_instrumento(notas, nombre, orquesta),
                                   orquesta.instrumentos)
    return partitura


def componer_pieza(rng, plan, orquesta, voces=tuple(VOCES_PEDIBLES)):
    orquesta = vestir(orquesta, plan)
    # Se componen todas aunque se pidan algunas, para que aisladas suenen igual.
    partes = {voz: componer(rng, plan) for voz, componer in VOCES.items()}
    respuesta = tocar_respuesta(partes["melodia"], plan, orquesta)
    for voz, parte in partes.items():
        partes[voz] = [replace(e, intensidad=e.intensidad * plan.fuerza(e))
                       for e in vestir_vueltas(plan, voz, transportar(parte, plan, voz))
                       if suena(e, plan, voz)]

    dobles = {voz: doblar(voz, parte, plan, orquesta) for voz, parte in partes.items()}
    dobles["bateria"] += tocar_percusion(plan, orquesta)
    dobles["arpegio"] += tocar_arpegio_inicial(partes["arpegio"], plan, orquesta)
    partes["bateria"] = [replace(golpe, instrumento=orquesta.voces.get(golpe.voz, [""])[0])
                         for golpe in partes["bateria"]]
    for voz in ("acordes", "bajo", "coro", "arpegio"):
        if voz in orquesta.voces:
            partes[voz] = sorted(
                (e for nombre, parte in separar_fuertes(voz, partes[voz], plan).items()
                 for e in asignar_instrumento(parte, orquesta.voces[nombre][0], orquesta)),
                key=lambda evento: evento.inicio)
    partes["melodia"] = repartir_melodia(partes["melodia"], plan, orquesta)
    partes = {voz: humanizar(rng, parte, orquesta.instrumentos) for voz, parte in partes.items()}
    completas = {voz: partes[voz] + dobles[voz] for voz in VOCES} | {"respuesta": respuesta}
    if es_a_cuatro(orquesta):
        completas["coro"] = componer_a_cuatro(plan, orquesta)
    if plan.arreglo and not plan.estilo.formaciones:
        completas = hacer_crecer(plan, orquesta, completas)
    if plan.numero_forma and plan.estilo.transiciones:
        completas = enlazar_secciones(plan, orquesta, completas)
    # Las voces sin instrumento se quedan en silencio.
    partitura = [evento for voz in VOCES_PEDIBLES if voz in voces for evento in completas[voz]
                 if evento.instrumento]
    return dar_caracter(plan, repartir_letra(plan, partitura, orquesta), orquesta)
