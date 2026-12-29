"""Reúne las voces, las reparte entre los instrumentos y las humaniza."""

import math
from dataclasses import replace

from .acompanamiento import (
    BATERIA, componer_acordes, componer_arpegio, componer_bajo, componer_bateria, componer_coro,
)
from .melodia import componer_melodia

# El orden importa: cambiarlo altera la pieza que da cada semilla.
VOCES = {
    "melodia": componer_melodia,
    "acordes": componer_acordes,
    "bajo": componer_bajo,
    "bateria": componer_bateria,
    "coro": componer_coro,
    "arpegio": componer_arpegio,
}

# Las voces a las que un estilo da instrumento: la batería se reparte por piezas, y "contraste"
# y "solo" son la melodía de esas secciones cuando la toca otro instrumento.
VOCES_ASIGNABLES = ["melodia", "contraste", "solo", "acordes", "bajo", "arpegio", "coro", *BATERIA]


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


def repartir_melodia(partitura, plan, orquesta):
    """La B puede tocarla la voz de contraste, y los solos la suya; si faltan, otra las cubre."""
    candidatas = {"B": ["contraste"], "solo": ["solo", "contraste"]}
    partes = {}
    for evento in partitura:
        nombre = plan.nombre_seccion(plan.seccion_de(evento))
        voz = next((v for v in candidatas.get(nombre, []) if v in orquesta.voces), "melodia")
        partes.setdefault(voz, []).append(evento)
    repartida = [evento for voz, parte in partes.items() if voz in orquesta.voces
                 for evento in asignar_instrumento(parte, voz, orquesta)]
    # Las notas sin instrumento se conservan, mudas, para no alterar el azar del resto.
    mudas = [] if "melodia" in orquesta.voces else partes.get("melodia", [])
    return sorted(repartida + mudas, key=lambda evento: evento.inicio)


def asignar_instrumento(partitura, voz, orquesta):
    """Da la voz a un instrumento, bajándola entera de octava si queda muy aguda."""
    nombre = orquesta.voces[voz]
    instrumento = orquesta.instrumentos[nombre]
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
    for voz, parte in partes.items():
        partes[voz] = [replace(e, intensidad=e.intensidad * plan.fuerza(e))
                       for e in transportar(parte, plan, voz) if suena(e, plan, voz)]

    partes["bateria"] = [replace(golpe, instrumento=orquesta.voces.get(golpe.voz, ""))
                         for golpe in partes["bateria"]]
    for voz in ("acordes", "bajo", "coro", "arpegio"):
        if voz in orquesta.voces:
            partes[voz] = asignar_instrumento(partes[voz], voz, orquesta)
    partes["melodia"] = repartir_melodia(partes["melodia"], plan, orquesta)
    partes = {voz: humanizar(rng, parte, orquesta.instrumentos) for voz, parte in partes.items()}
    # Las voces sin instrumento se quedan en silencio.
    return [evento for voz in VOCES if voz in voces for evento in partes[voz]
            if evento.instrumento]
