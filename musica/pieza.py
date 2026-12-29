"""Reúne las voces, las reparte entre los instrumentos y las humaniza."""

from dataclasses import replace

from .acompanamiento import (
    componer_acordes, componer_arpegio, componer_bajo, componer_bateria, componer_coro,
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

# La batería no se asigna: usa los instrumentos bombo, caja y platillo.
# "contraste" es opcional: otro instrumento para la melodía de las secciones B.
VOCES_AFINADAS = [voz for voz in VOCES if voz != "bateria"] + ["contraste"]


def asignar_instrumento(partitura, nombre, instrumento):
    """Da la voz a un instrumento, bajándola entera de octava si queda muy aguda."""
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
    if "contraste" in orquesta.voces:
        en_b = [plan.seccion_de(evento) == "B" for evento in partes["melodia"]]
        partes["contraste"] = [e for e, es_b in zip(partes["melodia"], en_b) if es_b]
        partes["melodia"] = [e for e, es_b in zip(partes["melodia"], en_b) if not es_b]
    for voz, nombre in orquesta.voces.items():
        partes[voz] = asignar_instrumento(partes[voz], nombre, orquesta.instrumentos[nombre])
    if "contraste" in partes:
        partes["melodia"] = sorted(partes["melodia"] + partes.pop("contraste"),
                                   key=lambda evento: evento.inicio)
    partes = {voz: humanizar(rng, parte, orquesta.instrumentos) for voz, parte in partes.items()}
    # Lo que no tiene instrumento en el archivo se queda en silencio.
    return [evento for voz in VOCES if voz in voces for evento in partes[voz]
            if evento.instrumento in orquesta.instrumentos]
