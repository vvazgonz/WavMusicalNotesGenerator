"""Composición de la melodía a partir de un motivo."""

import random
from dataclasses import dataclass, field, replace

import numpy as np

from . import blues
from .estilos import COMPASES_POR_SECCION, FRASES, PULSOS_POR_COMPAS
from .partitura import Evento

GRADOS_MELODIA = range(-2, 10)  # desde algo por debajo de la tónica hasta la décima
PESOS_INTERVALO = [1, 6, 3, 1.5, 1]  # según los grados de distancia: 0, 1, 2, 3, 4
SALTO_GRANDE = 3
GRADOS_RESPUESTA = range(-5, 7)  # algo por debajo de la melodía, para no taparla
HUECO_MINIMO = 1.5  # pulsos sin notas nuevas en los que cabe una respuesta
PROB_RESPUESTA = 0.9


def grados_del_acorde(estilo, acorde):
    return [g for g in GRADOS_MELODIA if (g - acorde) % 7 in estilo.tonos]


def elegir_grado(rng, candidatos, anterior, salto):
    """Favorece los pasos cortos y, tras un salto grande, volver hacia atrás."""
    pesos = []
    for grado in candidatos:
        paso = grado - anterior
        peso = PESOS_INTERVALO[abs(paso)] if abs(paso) < len(PESOS_INTERVALO) else 0.1
        if abs(salto) >= SALTO_GRANDE and paso * salto < 0:
            peso *= 4
        pesos.append(peso)
    return rng.choices(candidatos, pesos)[0]


@dataclass(frozen=True)
class Nota:
    """Nota de la melodía, con el pulso contado desde el inicio de su compás."""
    pulso: float
    duracion: float
    grado: int
    intensidad: float
    # Semitonos que la aparta de su grado. Fuera del repr, que es la semilla de otros sorteos.
    alteracion: int = field(default=0, repr=False)

    @property
    def fuerte(self):
        return self.pulso % 2 == 0


def grados_de(compases):
    return [nota.grado for compas in compases for nota in compas]


def inventar_compas(rng, estilo, acorde, previos):
    """Compás nuevo que continúa los grados previos de la melodía."""
    del_acorde = grados_del_acorde(estilo, acorde)
    anterior = previos[-1]
    salto = anterior - previos[-2] if len(previos) > 1 else 0
    compas = []
    for mitad in range(2):
        pulso = 2 * mitad
        for i, duracion in enumerate(rng.choices(estilo.celulas, estilo.pesos_celulas)[0]):
            fuerte = i == 0
            if fuerte or rng.random() >= estilo.prob_silencio:
                candidatos = del_acorde if fuerte else GRADOS_MELODIA
                grado = elegir_grado(rng, candidatos, anterior, salto)
                intensidad = 0.7 if not fuerte else 0.85 if mitad else 1.0
                compas.append(Nota(pulso, duracion, grado, intensidad))
                anterior, salto = grado, grado - anterior
            pulso += duracion
    return compas


def inventar_motivo(rng, estilo, acorde):
    """Un compás con suficiente contorno para reconocerlo cuando vuelva."""
    while True:
        motivo = inventar_compas(rng, estilo, acorde, [rng.choice([0, 2, 4])])
        if len(motivo) >= 3 and len({nota.grado for nota in motivo}) >= 3:
            return motivo


def invertir(motivo):
    """Refleja el contorno: lo que subía baja, y al revés."""
    eje = motivo[0].grado
    return [replace(nota, grado=2 * eje - nota.grado) for nota in motivo]


def adaptar(estilo, motivo, acorde, anterior):
    """Transpone el motivo al acorde y ajusta sus tiempos fuertes a notas de este."""
    del_acorde = grados_del_acorde(estilo, acorde)

    def ajustar(nota, desplazamiento):
        grado = nota.grado + desplazamiento
        if nota.fuerte:
            grado = min(del_acorde, key=lambda g: abs(g - grado))
        return replace(nota, grado=grado)

    opciones = []
    for desplazamiento in range(-14, 15):
        if all(nota.grado + desplazamiento in GRADOS_MELODIA for nota in motivo):
            compas = [ajustar(nota, desplazamiento) for nota in motivo]
            deformacion = sum(abs(n.grado - m.grado - desplazamiento)
                              for n, m in zip(compas, motivo))
            costo = 3 * deformacion + abs(compas[0].grado - anterior)
            opciones.append((costo, desplazamiento, compas))
    return min(opciones, key=lambda opcion: opcion[:2])[2]


def componer_frase(rng, estilo, motivo, acordes, previos):
    """Motivo, respuesta, motivo transpuesto y final."""
    frase = [adaptar(estilo, motivo, acordes[0], previos[-1])]
    frase.append(inventar_compas(rng, estilo, acordes[1], grados_de(frase)))
    frase.append(adaptar(estilo, motivo, acordes[2], frase[-1][-1].grado))
    frase.append(inventar_compas(rng, estilo, acordes[3], grados_de(frase)))
    return frase


def cambiar_final(rng, estilo, frase, acorde):
    while True:
        final = inventar_compas(rng, estilo, acorde, grados_de(frase[:-1]))
        if final != frase[-1]:
            return frase[:-1] + [final]


def adornar(rng, frase):
    """Añade notas breves tras algunas notas largas; el primer compás queda intacto."""
    notas = [(i, nota) for i, compas in enumerate(frase) for nota in compas]
    largas = [k for k, (i, nota) in enumerate(notas) if i > 0 and nota.duracion >= 1]
    elegidas = rng.sample(largas, (len(largas) + 2) // 3)  # un tercio, hacia arriba
    adornada = [[] for _ in frase]
    for k, (i, nota) in enumerate(notas):
        if k not in elegidas:
            adornada[i].append(nota)
            continue
        distancia = notas[k + 1][1].grado - nota.grado if k + 1 < len(notas) else 0
        # Nota de paso si hay hueco hasta la siguiente; si no, bordadura opuesta.
        paso = 1 if distancia >= 2 or distancia in (-1, 0) else -1
        if nota.grado + paso not in GRADOS_MELODIA:
            paso = -paso
        larga = replace(nota, duracion=nota.duracion - 0.5)
        breve = Nota(nota.pulso + larga.duracion, 0.5, nota.grado + paso, 0.6)
        adornada[i] += [larga, breve]
    return adornada


def componer_tema(rng, plan, motivo):
    """Las frases de la forma A-A-B-A, o la vuelta de un blues: el material de toda la pieza."""
    if plan.estilo.doce:
        return {"A": [componer_vuelta(rng, plan, motivo)]}
    acordes = {nombre: plan.acordes_de(plan.forma.index(nombre) if nombre in plan.forma else 0)
               for nombre in ("A", "B")}
    primera = componer_frase(rng, plan.estilo, motivo, acordes["A"], [motivo[0].grado])
    segunda = cambiar_final(rng, plan.estilo, primera, acordes["A"][-1])
    contraste = componer_frase(rng, plan.estilo, invertir(motivo), acordes["B"],
                               grados_de(primera + segunda))
    return {"A": [primera, segunda, adornar(rng, primera)], "B": [contraste]}


def componer_vuelta(rng, plan, motivo, primera=None):
    """Doce compases en tres frases: la segunda repite la primera y la tercera contesta.

    Cada una deja libre su último compás, para que le respondan.
    """
    estilo, acordes = plan.estilo, plan.progresion
    if not primera:
        primera = [adaptar(estilo, motivo, acordes[0], motivo[0].grado)]
        for acorde in acordes[1:3]:
            primera.append(inventar_compas(rng, estilo, acorde, grados_de(primera)))
        primera.append([])
    vuelta = primera + repetir(estilo, primera, acordes[4:8])
    vuelta.append(adaptar(estilo, invertir(motivo), acordes[8], grados_de(vuelta)[-1]))
    for acorde in acordes[9:11]:
        vuelta.append(inventar_compas(rng, estilo, acorde, grados_de(vuelta)))
    return [*vuelta, []]


def repetir(estilo, frase, acordes):
    """La misma frase, movida lo justo para que encaje en otros acordes."""
    return [compas and adaptar(estilo, compas, acorde, compas[0].grado)
            for compas, acorde in zip(frase, acordes)]


def improvisar_vuelta(rng, estilo, acordes, previos):
    """Un solo de doce compases, con sus frases ordenadas como las de la voz."""
    primera = improvisar(rng, estilo, acordes[:COMPASES_POR_SECCION], previos)
    vuelta = primera + repetir(estilo, primera, acordes[4:8])
    return vuelta + improvisar(rng, estilo, acordes[8:], grados_de(vuelta))


def variar(rng, estilo, frase, vez, acorde):
    """Las repeticiones alternan entre cambiar el final y añadir adornos."""
    return adornar(rng, frase) if vez % 2 == 0 else cambiar_final(rng, estilo, frase, acorde)


def improvisar(rng, estilo, acordes, previos):
    """Solo: compases siempre nuevos y con menos silencios."""
    suelto = replace(estilo, prob_silencio=estilo.prob_silencio / 2)
    frase = []
    for acorde in acordes:
        frase.append(inventar_compas(rng, suelto, acorde, previos + grados_de(frase)))
    return frase


def componer_melodia(rng, plan):
    estilo = plan.estilo
    motivo = inventar_motivo(rng, estilo, plan.acordes_del_tema()[0])
    tema = componer_tema(rng, plan, motivo)
    # Lo que la canción añade al tema tiene su propio azar, así la pieza corta es su núcleo.
    azar = random.Random(repr(tema))
    veces = {"A": 0, "B": 0}
    compases = []
    for seccion, nombre in enumerate(plan.forma):
        acordes = plan.acordes_de(seccion)
        previos = grados_de(compases) or [motivo[0].grado]
        if vuelta := plan.vuelta_de(seccion):
            if vuelta[1]:
                continue  # la vuelta se compone entera en su primera frase
            if nombre == "solo":
                inicio = seccion * COMPASES_POR_SECCION
                frase = improvisar_vuelta(
                    azar, estilo, plan.acordes[inicio:inicio + FRASES * COMPASES_POR_SECCION],
                    previos)
            else:
                frase = tema["A"][0]
                if veces["A"]:  # las siguientes adornan la frase y la contestan de otra manera
                    primera = frase[:COMPASES_POR_SECCION]
                    frase = componer_vuelta(azar, plan, motivo, adornar(azar, primera))
                veces["A"] += 1
        elif nombre in tema:
            vez = veces[nombre]
            veces[nombre] += 1
            if vez < len(tema[nombre]):
                frase = tema[nombre][vez]
            else:
                frase = variar(azar, estilo, tema[nombre][0], vez, acordes[-1])
        elif nombre == "solo":
            frase = improvisar(azar, estilo, acordes, previos)
        elif nombre == "puente":
            frase = componer_frase(azar, estilo, inventar_motivo(azar, estilo, acordes[0]),
                                   acordes, previos)
        elif nombre == "final":  # el motivo se despide, con un compás de aire tras cada vez
            frase = [adaptar(estilo, motivo, acordes[0], previos[-1]), [],
                     adaptar(estilo, motivo, acordes[2], previos[-1]), []]
        else:  # la intro anticipa el motivo en compases alternos
            frase = [adaptar(estilo, motivo, acorde, motivo[0].grado) if i % 2 == 0 else []
                     for i, acorde in enumerate(acordes)]
        compases += frase

    ultimo = (grados_de(compases) or [0])[-1]
    tonica = min((0, 7), key=lambda g: abs(g - ultimo))
    compases.append([Nota(0, PULSOS_POR_COMPAS, tonica, 1.0)])
    if estilo.blues:
        compases = blues.frasear(plan, compases)
    # Cada nota se suelta un poco antes para separarla de la siguiente.
    partitura = [plan.evento(i * PULSOS_POR_COMPAS + nota.pulso, 0.9 * nota.duracion,
                             plan.frecuencia(nota.grado) * 2 ** (nota.alteracion / 12),
                             nota.intensidad)
                 for i, compas in enumerate(compases) for nota in compas]
    return blues.marcar(plan, partitura) if estilo.blues else partitura


def contestar(azar, plan, previas, inicio, fin, solo_acorde, tope=1, maximo=5):
    """Imita el ritmo y el contorno de las últimas notas, o los refleja, y acaba en el acorde."""
    pulsos, grados = zip(*previas)
    ritmo = [min(tope, max(0.25, b - a)) for a, b in zip(pulsos, pulsos[1:])] or [0.5]
    pasos = [b - a for a, b in zip(grados, grados[1:])] or [-1]
    sentido = azar.choice([1, -1])
    notas, grado, pulso = [], grados[-1] - 2, inicio
    while pulso + ritmo[len(notas) % len(ritmo)] <= fin and len(notas) < maximo:
        i = len(notas)
        duracion = ritmo[i % len(ritmo)]
        acorde = plan.acordes[int(pulso // PULSOS_POR_COMPAS)]
        es_ultima = pulso + duracion + ritmo[(i + 1) % len(ritmo)] > fin or i == maximo - 1
        candidatos = [g for g in GRADOS_RESPUESTA if not notas or g != notas[-1][2]]
        if solo_acorde or pulso % 1 == 0 or i == 0 or es_ultima:
            candidatos = [g for g in candidatos if (g - acorde) % 7 in plan.estilo.tonos]
        grado += sentido * pasos[i % len(pasos)] if i else 0
        grado = min(candidatos, key=lambda g: abs(g - grado))
        notas.append((pulso, duracion, grado, 0.9 if i == 0 else 0.75))
        pulso += duracion
    return notas if len(notas) > 1 else []


def contestar_en_vuelta(azar, plan, previas, inicio, fin):
    """Una respuesta más larga, porque tiene compás y medio, que se sostiene al acabar."""
    notas = contestar(azar, plan, previas, inicio, fin, False, 0.5, 8)
    if not notas:
        return []
    *notas, (pulso, _, grado, fuerza) = notas
    return [*notas, (pulso, min(1.5, fin - pulso), grado, fuerza)]


def buscar_huecos(notas, inicio):
    """Tramos de una sección donde cabe una respuesta, y si suena a la vez que la melodía."""
    fin = inicio + COMPASES_POR_SECCION * PULSOS_POR_COMPAS
    huecos = []
    for (pulso, _), (siguiente, _) in zip(notas, notas[1:]):
        if inicio <= pulso < fin and siguiente - pulso >= HUECO_MINIMO:
            espera = 1 if siguiente - pulso >= 2.5 else 0.5
            huecos.append((pulso + espera, min(siguiente, fin), False))
    # Si la melodía apenas respira, se la acompaña en el final de cada media sección.
    for final in (inicio + 2 * PULSOS_POR_COMPAS, fin):
        if not any(final - 2 * PULSOS_POR_COMPAS <= hueco[0] < final for hueco in huecos):
            huecos.append((final - 2, final, True))
    return sorted(huecos)


def componer_respuesta(plan, melodia):
    """Segunda melodía, que contesta en los huecos de la primera.

    Calla en los solos y, salvo en el blues, en la primera A, para que se oiga el tema solo.
    """
    azar = random.Random(repr((plan.tonica, plan.tempo, "respuesta")))

    def grado_de(frecuencia):  # el más cercano, porque una nota de blues no está en la escala
        return min(range(-14, 22), key=lambda g: abs(np.log(plan.frecuencia(g) / frecuencia)))

    notas = [(round(4 * e.inicio * plan.tempo / 60) / 4, grado_de(e.frecuencia)) for e in melodia]
    tramos = [(pulso, pulso + round(4 * e.duracion / 0.9 * plan.tempo / 60) / 4)
              for (pulso, _), e in zip(notas, melodia)]
    primera_a = plan.forma.index("A")
    partitura = []
    doce = plan.estilo.doce
    for seccion, nombre in enumerate(plan.forma):
        if nombre == "solo" or seccion == primera_a and not (plan.estilo.blues or doce):
            continue
        comienzo = seccion * COMPASES_POR_SECCION * PULSOS_POR_COMPAS
        for inicio, fin, a_la_vez in (blues.buscar_silencios(tramos, comienzo)
                                      if plan.estilo.blues else buscar_huecos(notas, comienzo)):
            previas = [nota for nota in notas if nota[0] < inicio][-4:]
            if not previas or azar.random() > PROB_RESPUESTA and not doce:
                continue
            if doce and not a_la_vez:
                respuesta = contestar_en_vuelta(azar, plan, previas, inicio, fin)
            else:
                respuesta = contestar(azar, plan, previas, inicio, fin, a_la_vez,
                                      0.5 if plan.estilo.blues else 1)
            partitura += [plan.evento(pulso, 0.9 * duracion,
                                      plan.frecuencia(grado, int(pulso // PULSOS_POR_COMPAS)),
                                      fuerza, "respuesta")
                          for pulso, duracion, grado, fuerza in respuesta]
    return blues.marcar(plan, partitura) if plan.estilo.blues else partitura


def componer_armonicos(rng, cantidad=50, duracion=0.35):
    """Melodía al azar sobre los armónicos 1 a 9 de una misma fundamental."""
    base = rng.uniform(300, 440)
    frecuencias = []
    for armonico in range(1, 10):
        frecuencia = base * armonico / 2
        if frecuencia > 1000:
            frecuencia /= 2
        frecuencias.append(frecuencia)

    partitura = []
    ultima = None
    for i in range(cantidad):
        # Dos armónicos pueden dar la misma nota al bajarlos de octava.
        opciones = [f for f in frecuencias if ultima is None or not np.isclose(f, ultima)]
        ultima = rng.choice(opciones)
        partitura.append(Evento(i * duracion, duracion, ultima, instrumento="senoidal"))
    return partitura
