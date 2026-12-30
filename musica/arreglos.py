"""El arreglo de una canción: con qué instrumentos y ritmos se toca, y cómo crecen sus A.

La semilla elige uno de los del estilo con azar propio. No cambia tonalidad, tempo, acordes ni tema.
"""

import random
from dataclasses import replace

from .acompanamiento import enlazar_acordes, notas_de_golpe
from .coro import es_a_cuatro
from .estilos import COMPASES_POR_SECCION, PULSOS_POR_COMPAS
from .partitura import asignar_instrumento, humanizar

PULSOS = COMPASES_POR_SECCION * PULSOS_POR_COMPAS
MARGEN = 0.06  # pulsos que puede adelantarse una nota al humanizarla
FUERTE = "_fuerte"  # la voz, en las secciones en que el arreglo le da otros instrumentos


def vestir(orquesta, plan):
    """La orquesta con los instrumentos del arreglo."""
    if not plan.arreglo:
        return orquesta
    fuertes = {voz + FUERTE: nombres for voz, nombres in plan.arreglo.voces_fuertes.items()}
    voces = orquesta.voces | plan.arreglo.voces | fuertes
    # Las que el arreglo deja vacías callan.
    return replace(orquesta, voces={voz: nombres for voz, nombres in voces.items() if nombres})


def separar_fuertes(voz, partitura, plan):
    """Las notas de la voz, aparte las que el arreglo da a otros instrumentos."""
    if not plan.arreglo or voz not in plan.arreglo.voces_fuertes:
        return {voz: partitura}
    partes = {voz: [], voz + FUERTE: []}
    for evento in partitura:
        fuerte = plan.nombre_seccion(plan.seccion_de(evento)) in plan.arreglo.fuertes
        partes[voz + FUERTE if fuerte else voz].append(evento)
    return partes


def en_seccion(plan, evento, seccion):
    pulso = evento.inicio * plan.tempo / 60 + MARGEN
    return seccion * PULSOS <= pulso < (seccion + 1) * PULSOS


def aligerar(plan, orquesta, partes):
    """La primera A: una sola guitarra y la batería sin adornos."""
    seccion = plan.forma.index("A")
    sobran = {*orquesta.voces.get("acordes", ())[1:]}
    callan = plan.arreglo.callan

    def sigue(evento, voz):
        if not en_seccion(plan, evento, seccion):
            return True
        pulso = evento.inicio * plan.tempo / 60
        if evento.voz in ("platillo", "bombo") and abs(pulso - round(pulso)) > 2 * MARGEN:
            return False
        return not (evento.voz in callan or voz in callan
                    or voz == "acordes" and evento.instrumento in sobran)

    return {voz: [e for e in parte if sigue(e, voz)] for voz, parte in partes.items()}


def octava(plan, orquesta, partes):
    """Una guitarra toca el tema una octava por debajo."""
    return "melodia", [replace(e, frecuencia=e.frecuencia / 2, instrumento="guitarra_octava")
                       for e in partes["melodia"] if e.instrumento]


def coro(plan, orquesta, partes):
    return "coro", [replace(e, instrumento="coro") for e in partes["coro"]]


def segunda(plan, orquesta, partes):
    """Otra guitarra con su propio ritmo."""
    ultima, notas = plan.ultima_a(), []
    acordes, razon = enlazar_acordes(plan), 2 ** (plan.subida / 12)
    for compas in range(ultima * COMPASES_POR_SECCION, (ultima + 1) * COMPASES_POR_SECCION):
        for golpe in plan.arreglo.segunda["patron"]:
            notas += notas_de_golpe(plan, compas, acordes[compas], golpe)
    notas = [replace(e, frecuencia=e.frecuencia * razon, intensidad=e.intensidad * plan.fuerza(e))
             for e in notas]
    return "acordes", [e for nombre in plan.arreglo.segunda["instrumentos"]
                       for e in asignar_instrumento(notas, nombre, orquesta)]


NOVEDADES = {"octava": octava, "coro": coro, "segunda": segunda}


def elegir_novedad(plan, orquesta):
    """Lo que añade la última A: algo que no estuviera sonando ya."""
    azar = random.Random(repr(("novedad", plan.tonica, plan.tempo)))
    a_cuatro = es_a_cuatro(orquesta)
    posibles = [n for n in plan.arreglo.novedades
                if n != "coro" or a_cuatro or "coro" not in orquesta.voces]
    elegida = azar.choice(posibles) if posibles else None
    # El coro a cuatro voces ya entra en la última A: es él la novedad.
    return None if elegida == "coro" and a_cuatro else elegida


def hacer_crecer(plan, orquesta, partes):
    """La primera A con menos instrumentos, las siguientes completas y la última con algo nuevo."""
    ultima = plan.ultima_a()
    if plan.forma.index("A") != ultima:
        partes = aligerar(plan, orquesta, partes)
    if novedad := elegir_novedad(plan, orquesta):
        azar = random.Random(repr(("crecer", plan.tonica, plan.tempo)))
        voz, notas = NOVEDADES[novedad](plan, orquesta, partes)
        notas = [e for e in notas if en_seccion(plan, e, ultima)]
        partes = partes | {voz: partes[voz] + humanizar(azar, notas, orquesta.instrumentos)}
    return partes
