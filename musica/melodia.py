"""Composición de la melodía a partir de un motivo."""

import random
from dataclasses import dataclass, replace

import numpy as np

from .estilos import PULSOS_POR_COMPAS
from .partitura import Evento

GRADOS_MELODIA = range(-2, 10)  # desde algo por debajo de la tónica hasta la décima
PESOS_INTERVALO = [1, 6, 3, 1.5, 1]  # según los grados de distancia: 0, 1, 2, 3, 4
SALTO_GRANDE = 3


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
    """Las frases de la forma A-A-B-A: el material de la pieza corta y de la canción."""
    acordes = {nombre: plan.acordes_de(plan.forma.index(nombre) if nombre in plan.forma else 0)
               for nombre in ("A", "B")}
    primera = componer_frase(rng, plan.estilo, motivo, acordes["A"], [motivo[0].grado])
    segunda = cambiar_final(rng, plan.estilo, primera, acordes["A"][-1])
    contraste = componer_frase(rng, plan.estilo, invertir(motivo), acordes["B"],
                               grados_de(primera + segunda))
    return {"A": [primera, segunda, adornar(rng, primera)], "B": [contraste]}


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
    motivo = inventar_motivo(rng, estilo, plan.acordes[0])
    tema = componer_tema(rng, plan, motivo)
    # Lo que la canción añade al tema tiene su propio azar, así la pieza corta es su núcleo.
    azar = random.Random(repr(tema))
    veces = {"A": 0, "B": 0}
    compases = []
    for seccion, nombre in enumerate(plan.forma):
        acordes = plan.acordes_de(seccion)
        previos = grados_de(compases) or [motivo[0].grado]
        if nombre in tema:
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
    # Cada nota se suelta un poco antes para separarla de la siguiente.
    return [plan.evento(i * PULSOS_POR_COMPAS + nota.pulso, 0.9 * nota.duracion,
                        plan.frecuencia(nota.grado), nota.intensidad)
            for i, compas in enumerate(compases) for nota in compas]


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
