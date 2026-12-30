"""Composición de acordes, bajo, batería, percusión, coro y arpegio."""

import random

from .estilos import APROXIMACION, COMPASES_POR_SECCION, PULSOS_POR_COMPAS

# Hz de cada golpe: tono final del bombo, cuerpo de la caja, corte del platillo.
BATERIA = {"bombo": 50, "caja": 180, "platillo": 7000}
PLATO = 300  # Hz; el parcial más grave del que remata las secciones
# Fuerza del coro: en las A calla la primera vez y luego crece.
CORO_EN_A = [0, 0.6, 0.85]
CORO_POR_SECCION = {"intro": 0.8, "B": 1, "solo": 0.5, "puente": 1, "final": 0.7}
ACORDE_MAS_GRAVE = 130  # Hz; la nota inferior queda en la octava que empieza aquí
BAJO_MAS_GRAVE = 55


def llevar_a_octava(plan, grado, minimo):
    """Lleva el grado a la octava que empieza en la frecuencia mínima."""
    while plan.frecuencia(grado) >= 2 * minimo:
        grado -= 7
    while plan.frecuencia(grado) < minimo:
        grado += 7
    return grado


def voces_del_acorde(plan, acorde):
    """Grados que suenan sobre la fundamental, sin la novena si está a un semitono de ella."""
    def semitono(grado):
        return plan.frecuencia(acorde + grado) / plan.frecuencia(acorde + grado - 1) < 1.08

    return [7 if g == 8 and semitono(8) else g for g in plan.estilo.voces_acorde]


def enlazar_acordes(plan):
    """Elige para cada acorde la inversión que menos mueve las voces."""
    enlazados = []
    for acorde in plan.acordes:
        inversiones = []
        voces = voces_del_acorde(plan, acorde)
        for i in range(len(voces)):
            intervalos = voces[i:] + [g + 7 for g in voces[:i]]
            grave = llevar_a_octava(plan, acorde + intervalos[0], ACORDE_MAS_GRAVE)
            inversiones.append([grave + i - intervalos[0] for i in intervalos])
        if enlazados:
            previo = enlazados[-1]
            elegida = min(inversiones, key=lambda v: sum(abs(a - b) for a, b in zip(v, previo)))
        else:
            elegida = inversiones[0]
        enlazados.append(elegida)
    return enlazados


def partir_patron(patron):
    """Los compases de un patrón: dos si algún pulso pasa del primero."""
    compases = [[], []]
    for golpe in patron:
        pulso, *resto = golpe if isinstance(golpe, (list, tuple)) else [golpe]
        compas, pulso = divmod(pulso, PULSOS_POR_COMPAS)
        compases[int(compas)].append((pulso, *resto) if resto else pulso)
    return compases if compases[1] else compases[:1]


def patron_de(plan, patrones, pieza, nombre):
    """El que toca la pieza en esa clase de sección: el del arreglo o el que eligió la semilla."""
    contraste = nombre in ("B", "puente") or plan.estilo.doce and nombre == "solo"
    if plan.arreglo and pieza in plan.arreglo.patrones:
        return plan.arreglo.patrones[pieza][contraste or nombre in plan.arreglo.fuertes]
    return patrones[plan.ritmos[pieza][contraste]]


def patrones_por_compas(rng, plan, patrones, pieza):
    """Un patrón para la B y el puente, o los solos de blues, y otro para el resto."""
    # Se sortea aunque el arreglo traiga los suyos, para que no altere el resto del azar.
    elegidos = rng.sample(range(len(patrones)), 2) if len(patrones) > 1 else [0, 0]
    if not (plan.arreglo and pieza in plan.arreglo.patrones):
        hay_contraste = not plan.estilo.doce or "solo" in plan.forma
        plan.ritmos[pieza] = elegidos if hay_contraste else elegidos[:1] * 2
    repetidos = []
    for nombre in plan.forma:
        compases = partir_patron(patron_de(plan, patrones, pieza, nombre))
        repetidos += [compases[i % len(compases)] for i in range(COMPASES_POR_SECCION)]
    return repetidos


def notas_de_golpe(plan, compas, grados, golpe):
    """Un golpe de los acordes: todas sus notas o, si indica un grado, solo esa."""
    pulso, duracion, *nota = golpe
    if nota:
        raiz = llevar_a_octava(plan, plan.acordes[compas], ACORDE_MAS_GRAVE)
        grados = [raiz + nota[0]]
    return [plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                        plan.frecuencia(grado, compas), 0.9) for grado in grados]


def componer_acordes(rng, plan):
    patrones = patrones_por_compas(rng, plan, plan.estilo.acordes, "acordes")
    patrones.append([(0, PULSOS_POR_COMPAS)])
    tenidos = plan.estilo.intros[plan.intro].get("tenidos", 0) if plan.intro else 0
    partitura = []
    for compas, grados in enumerate(enlazar_acordes(plan)):
        patron = patrones[compas]
        if 1 <= plan.compas_de_intro(compas) <= tenidos:
            patron = [(0, PULSOS_POR_COMPAS)]
        for golpe in patron:
            partitura += notas_de_golpe(plan, compas, grados, golpe)
    return partitura


def componer_bajo(rng, plan):
    patrones = patrones_por_compas(rng, plan, plan.estilo.bajo, "bajo")
    patrones.append([(0, PULSOS_POR_COMPAS, 0)])
    partitura = []
    for compas, acorde in enumerate(plan.acordes):
        fundamental = llevar_a_octava(plan, acorde, BAJO_MAS_GRAVE)
        anterior = fundamental
        for pulso, duracion, intervalo in patrones[compas]:
            if intervalo == APROXIMACION:
                siguiente = llevar_a_octava(plan, plan.acordes[compas + 1], BAJO_MAS_GRAVE)
                grado = siguiente + (1 if anterior > siguiente else -1)
            else:
                grado = fundamental + intervalo
            anterior = grado
            partitura.append(plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.95 * duracion,
                                         plan.frecuencia(grado, compas),
                                         0.85 if pulso else 1.0))
    return partitura


def componer_bateria(rng, plan):
    bombos = patrones_por_compas(rng, plan, plan.estilo.bombo, "bombo")
    platillos = patrones_por_compas(rng, plan, plan.estilo.platillo, "platillo")
    cajas = patrones_por_compas(rng, plan, plan.estilo.caja, "caja")
    partitura = []

    def golpear(pieza, pulso, intensidad):
        partitura.append(plan.evento(pulso, 0.5, BATERIA[pieza], intensidad, pieza))

    compases = len(plan.acordes) - 1
    for compas in range(compases):
        inicio = compas * PULSOS_POR_COMPAS
        # Un redoble anuncia cada cambio de sección y el final.
        seccion, resto = divmod(compas + 1, COMPASES_POR_SECCION)
        hay_cambio = resto == 0 and plan.empieza_parte(seccion)
        redoble = [3.25, 3.5, 3.75] if hay_cambio else []
        for pulso in bombos[compas]:
            golpear("bombo", inicio + pulso, 0.8 if pulso % 1 else 1.0)
        for pulso in cajas[compas]:
            if pulso not in redoble:
                golpear("caja", inicio + pulso, plan.estilo.caja_debil if pulso % 1 else 1.0)
        for pulso in redoble:
            golpear("caja", inicio + pulso, 0.7)
        for pulso in platillos[compas]:
            golpear("platillo", inicio + pulso,
                    0.4 if pulso % 0.5 else 0.6 if pulso % 1 else 1.0)
    golpear("bombo", compases * PULSOS_POR_COMPAS, 1.0)
    return partitura


def componer_percusion(plan):
    """Los golpes de cada pieza propia del estilo; con su azar, añadir una no altera el resto."""
    partes = {}
    for nombre, pieza in plan.estilo.percusion.items():
        azar = random.Random(repr((plan.tonica, plan.tempo, "percusion", nombre)))
        patrones = patrones_por_compas(azar, plan, pieza.patrones, nombre)
        partes[nombre] = [plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.5, pieza.frecuencia,
                                      fuerza, nombre)
                          for compas, patron in enumerate(patrones) for pulso, fuerza in patron]
    return partes


def componer_remates(plan):
    """Un plato al entrar en cada sección distinta de la anterior, y otro en el cierre.

    En un blues, también cuando la banda vuelve tras los golpes secos y en cada frase de la última
    vuelta.
    """
    cambios = [seccion for seccion in range(1, len(plan.forma))
               if plan.empieza_parte(seccion) or plan.papel_de(seccion) == "intensa"
               or plan.papel_de(seccion) == "golpes" and plan.vuelta_de(seccion)[1] == 1]
    return [plan.evento(seccion * COMPASES_POR_SECCION * PULSOS_POR_COMPAS, PULSOS_POR_COMPAS,
                        PLATO, 1.0, "remate") for seccion in [*cambios, len(plan.forma)]]


def componer_coro(rng, plan):
    """Acordes tenidos una octava por encima; no sortea nada, así activarlo no cambia el resto."""
    fuerzas = []
    for seccion, nombre in enumerate(plan.forma):
        if nombre == "A":
            vez = sum(n == "A" and fin <= seccion for n, _, fin in plan.partes())
            fuerza = CORO_EN_A[min(vez, len(CORO_EN_A) - 1)]
        else:
            fuerza = CORO_POR_SECCION[nombre]
        fuerzas += [fuerza] * COMPASES_POR_SECCION
    fuerzas.append(1)
    return [plan.evento(compas * PULSOS_POR_COMPAS, PULSOS_POR_COMPAS,
                        plan.frecuencia(grado + 7, compas), fuerza)
            for compas, (grados, fuerza) in enumerate(zip(enlazar_acordes(plan), fuerzas))
            for grado in grados if fuerza]


def componer_arpegio(rng, plan):
    """Secuencia de sintetizador. Calla en la primera A, para que se note cuando vuelve."""
    if not plan.estilo.arpegio:
        return []
    patrones = patrones_por_compas(rng, plan, plan.estilo.arpegio, "arpegio")
    primera_a = plan.forma.index("A")
    return arpegiar(plan, {compas: patron for compas, patron in enumerate(patrones)
                           if compas // COMPASES_POR_SECCION != primera_a})


def componer_arpegio_inicial(plan):
    """El de la primera A, para los estilos que sin él se quedarían allí sin armonía."""
    if not (plan.estilo.arpegio and plan.estilo.arpegio_inicial):
        return []
    compases = partir_patron(patron_de(plan, plan.estilo.arpegio, "arpegio", "A"))
    inicio = plan.forma.index("A") * COMPASES_POR_SECCION
    return arpegiar(plan, {inicio + i: compases[i % len(compases)]
                           for i in range(COMPASES_POR_SECCION)})


def arpegiar(plan, patrones):
    """Las notas de cada compás, con el patrón que le toca."""
    acordes = enlazar_acordes(plan)
    return [plan.evento(compas * PULSOS_POR_COMPAS + pulso, 0.2,
                        plan.frecuencia(acordes[compas][nota] + 7, compas),
                        0.75 if pulso % 1 else 1.0)
            for compas, patron in patrones.items() for pulso, nota in patron]
