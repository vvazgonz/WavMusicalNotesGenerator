"""Las vueltas de doce compases del blues: cuántas caben y cómo toca la banda cada una.

Una vuelta son tres secciones de cuatro compases con el mismo nombre. Solo las usan los estilos con
progresiones de doce compases.
"""

import random
from dataclasses import replace

from .estilos import COMPASES_POR_SECCION, FRASES, PULSOS_POR_COMPAS, VUELTAS

LARGA = 215  # segundos; una canción solo pasa de aquí si se pide la forma o la duración
FINAL = [0, 3, 0, 4]  # grados de la sección final, que resuelve en el compás de cierre
SECO = 0.35  # pulsos que dura un golpe seco
A_TIEMPO = 0.05  # pulsos


# --- Forma -----------------------------------------------------------------

def segundos_de(partes, tempo):
    """Lo que dura una forma escrita por vueltas, con su compás de cierre."""
    secciones = sum(FRASES if nombre in VUELTAS else 1 for nombre in partes)
    return (secciones * COMPASES_POR_SECCION + 1) * PULSOS_POR_COMPAS * 60 / tempo


def que_caben(formas, tempo):
    """Los números de las formas que no se alargan demasiado, desde 1."""
    segundos = [segundos_de(forma, tempo) for forma in formas]
    return [i for i, dura in enumerate(segundos, 1) if dura <= max(LARGA, min(segundos))]


def ajustar_vueltas(forma, tempo, duracion):
    """Añade o quita vueltas enteras para acercarse a los segundos pedidos; queda al menos una."""
    vueltas = [nombre for nombre in forma if nombre in VUELTAS]
    inicio = forma.index(vueltas[0])
    antes, despues = forma[:inicio], [n for n in forma[inicio:] if n not in VUELTAS]
    una = segundos_de(["A"], tempo) - segundos_de([], tempo)
    cuantas = max(1, round((duracion - segundos_de(antes + despues, tempo)) / una))
    # La última se conserva, y las demás se repiten en su orden.
    previas = (vueltas[:-1] or vueltas) * cuantas
    return antes + previas[:cuantas - 1] + vueltas[-1:] + despues


def desplegar(partes):
    """Las secciones de cuatro compases de una forma escrita por vueltas."""
    return [nombre for nombre in partes for _ in range(FRASES if nombre in VUELTAS else 1)]


def acordes_de_vueltas(partes, progresion):
    """La intro toca el final de una vuelta, y la última vuelta acaba en la tónica."""
    ultima = max(i for i, nombre in enumerate(partes) if nombre in VUELTAS)
    acordes = []
    for i, nombre in enumerate(partes):
        if nombre == "intro":
            acordes += progresion[-COMPASES_POR_SECCION:]
        elif nombre == "final":
            acordes += FINAL
        else:
            acordes += progresion[:-1] + [0] if i == ultima else progresion
    return acordes


def repartir_papeles(partes, tonica, tempo):
    """Cómo se toca cada vuelta: "golpes", "retirada", "intensa" o, si es normal, vacío."""
    cuantas = sum(nombre in VUELTAS for nombre in partes)
    especiales = ["golpes", "retirada"]
    if cuantas <= 3:  # sin sitio para una normal
        return [*especiales[:cuantas - 1], "intensa"]
    random.Random(repr(("vueltas", tonica, tempo))).shuffle(especiales)
    previas = ["", *especiales] * cuantas
    return [*previas[:cuantas - 1], "intensa"]


def avisar_duracion(plan, pedida, segundos):
    """Lo que hay que decir si la canción no dura lo pedido; vacío si no hace falta."""
    if not (plan.estilo.doce and pedida) or abs(segundos - pedida) <= 5:
        return ""
    real, pedida_en_minutos = (f"{int(s) // 60}:{int(s) % 60:02}" for s in (segundos, pedida))
    if len(plan.papeles) == 1 and segundos > pedida:
        return f"En {pedida_en_minutos} no cabe una vuelta de doce compases: dura {real}."
    return f"Las vueltas de doce compases no se cortan: dura {real} en vez de {pedida_en_minutos}."


# --- Banda -----------------------------------------------------------------

def vestir_vueltas(plan, voz, partitura):
    """Lo que toca una voz, según el papel de cada vuelta."""
    if not plan.papeles:
        return partitura
    tocadas = (tocar_en_su_papel(plan, evento, evento.voz or voz) for evento in partitura)
    return [evento for evento in tocadas if evento]


def tocar_en_su_papel(plan, evento, voz):
    """El evento como suena en su vuelta, o None si en ella calla."""
    compas = plan.compas_de(evento)
    seccion, en_frase = divmod(compas, COMPASES_POR_SECCION)
    papel = plan.papel_de(seccion)
    if papel not in ("golpes", "retirada") or voz in ("melodia", "respuesta"):
        return evento
    frase = plan.vuelta_de(seccion)[1]
    segundos = 60 / plan.tempo
    pulso = evento.inicio / segundos - compas * PULSOS_POR_COMPAS
    if papel == "golpes":
        if frase:
            return evento
        if voz == "remate" or pulso > A_TIEMPO:
            return None
        return replace(evento, duracion=min(evento.duracion, SECO * segundos))
    ultimo = frase == FRASES - 1 and en_frase == COMPASES_POR_SECCION - 1
    if voz == "bajo":  # una nota tenida por compás, y al final trae de vuelta a la banda
        if ultimo:
            return evento
        return replace(evento, duracion=3 * segundos, intensidad=0.8 * evento.intensidad
                       ) if pulso <= A_TIEMPO else None
    if voz == "platillo" and abs(pulso - round(pulso)) <= A_TIEMPO:
        return replace(evento, intensidad=0.5 * evento.intensidad)
    return evento if voz == "caja" and ultimo and pulso >= PULSOS_POR_COMPAS - 1 else None
