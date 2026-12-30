"""Lo que hace que un estilo suene a blues: séptimas, notas de blues y frases que respiran.

Solo actúa con `blues = true` en [musica]. No sortea nada: la misma frase se tiñe siempre igual.
"""

from dataclasses import replace
from math import log2

from .estilos import COMPASES_POR_SECCION, FRASES, PULSOS_POR_COMPAS

TONICA, SEGUNDA, TERCERA, CUARTA, QUINTA, SEXTA, SEPTIMA = range(7)  # grados de la escala
CERCA = 1  # pulsos; una nota de blues solo suena si la que la resuelve llega antes
BREVE = 0.75  # pulsos que puede durar una nota de paso
APOYO = 0.25  # pulsos que se apoya la nota de blues antes de una larga
LARGA = 1  # pulsos desde los que una nota se apoya en su nota de blues
SILENCIO_MINIMO = 1.25  # pulsos en los que cabe una respuesta
REGISTRO = range(-2, 10)  # el de la melodía
# Dónde reposa la melodía sobre cada acorde, al preguntar y al cerrar.
PREGUNTA = {TONICA: (TERCERA, QUINTA), CUARTA: (TERCERA, CUARTA), QUINTA: (QUINTA, SEGUNDA)}
CIERRE = {TONICA: (TONICA,), CUARTA: (TERCERA,), QUINTA: (QUINTA,)}
RESPIRAN = ("A", "B", "puente", "solo")


# --- Armonía ---------------------------------------------------------------

def es_dominante(plan, compas):
    """Si el v de una menor vuelve al i, y por tanto se toca como V7."""
    return (plan.modo == "menor" and plan.acordes[compas] == QUINTA
            and plan.acordes[compas + 1:compas + 2] == [TONICA])


def alteracion(plan, grado, compas):
    """Semitonos que se mueve un grado de la escala para que cada acorde sea de blues.

    En mayor, I7 e IV7 rebajan su séptima; la del IV es la tercera de la tonalidad. En menor, la
    del VI7 es la quinta rebajada.
    """
    acorde, grado = plan.acordes[compas], grado % 7
    if plan.modo == "mayor":
        rebajados = {TONICA: (SEPTIMA,), CUARTA: (TERCERA, SEPTIMA)}.get(acorde, ())
        return -1 if grado in rebajados else 0
    if plan.modo == "menor" and acorde == SEXTA and grado == QUINTA:
        return -1
    return 1 if grado == SEPTIMA and es_dominante(plan, compas) else 0


def romano(plan, compas, escrito):
    if plan.modo == "menor" and es_dominante(plan, compas):
        escrito = escrito.upper()
    return escrito if "7" in escrito or "°" in escrito else escrito + "7"


# --- Melodía ---------------------------------------------------------------

def frasear(plan, compases):
    """La melodía con aire al final de cada media frase y con sus notas de blues."""
    compases = [list(compas) for compas in compases]
    for seccion, nombre in enumerate(plan.forma):
        if nombre not in RESPIRAN:
            continue
        inicio = seccion * COMPASES_POR_SECCION
        if plan.estilo.doce and nombre == "A":  # canta dos compases y descansa en el tercero
            cierra = plan.vuelta_de(seccion)[1] == FRASES - 1
            reposar(plan, compases, inicio + 2, 1, 2.5, CIERRE if cierra else PREGUNTA)
            continue
        # La primera mitad pregunta y la segunda cierra; en los solos, la pregunta es más larga.
        limite, fin = (2, 3.5) if nombre == "solo" else (1, 2.5)
        reposar(plan, compases, inicio + 1, limite, fin, PREGUNTA)
        reposar(plan, compases, inicio + 3, 0.5, 2.25, CIERRE)
    return tenir(plan, evitar_blandas(plan, compases))


def reposar(plan, compases, numero, limite, fin, metas):
    """Corta el compás en una nota larga, en un grado propio del blues, y calla después."""
    *previas, larga = [nota for nota in compases[numero] if nota.pulso <= limite]
    preferidos = metas.get(plan.acordes[numero], (plan.acordes[numero],))
    grado = min((g for g in REGISTRO if g % 7 in preferidos),
                key=lambda g: (abs(g - larga.grado), g))
    larga = replace(larga, grado=grado, duracion=fin - larga.pulso,
                    intensidad=max(0.85, larga.intensidad))
    compases[numero] = [*previas, larga]


def evitar_blandas(plan, compases):
    """En menor, las notas breves de fuera de la pentatónica pasan a ser de blues.

    La sexta que baja se vuelve quinta rebajada, y la segunda que cae a la tónica, tercera.
    """
    if plan.modo == "mayor":
        return compases
    notas = [(numero, nota) for numero, compas in enumerate(compases) for nota in compas]
    cambiados = [[] for _ in compases]
    for (numero, nota), siguiente in zip(notas, [*notas[1:], None]):
        if puede_pasar(numero, nota, siguiente):
            paso = siguiente[1].grado - nota.grado
            if nota.grado % 7 == SEXTA and paso in (-1, -2):
                nota = replace(nota, grado=nota.grado - 1, alteracion=-1)
            elif nota.grado % 7 == SEXTA and paso > 0 or nota.grado % 7 == SEGUNDA and paso == -1:
                nota = replace(nota, grado=nota.grado + 1)
        cambiados[numero].append(nota)
    return cambiados


def puede_pasar(numero, nota, siguiente):
    """Si es breve, cae en tiempo débil y la siguiente llega enseguida."""
    if siguiente is None or nota.fuerte or nota.duracion > BREVE:
        return False
    destino, meta = siguiente
    return (destino - numero) * PULSOS_POR_COMPAS + meta.pulso - nota.pulso <= CERCA


def tenir(plan, compases):
    """Altera cada nota según su acorde, y las de tensión que resuelven, a notas de blues."""
    notas = [(numero, nota) for numero, compas in enumerate(compases) for nota in compas]
    tenidas = [[] for _ in compases]
    for (numero, nota), siguiente in zip(notas, [*notas[1:], None]):
        if nota.alteracion:
            tenidas[numero].append(nota)
            continue
        del_acorde = alteracion(plan, nota.grado, numero)
        desvio = blue_vecina(plan, nota.grado, numero)
        if desvio and nota.duracion >= LARGA:
            # Se alcanza desde su nota de blues.
            apoyo = replace(nota, duracion=APOYO, alteracion=desvio)
            tenidas[numero] += [apoyo, replace(nota, pulso=nota.pulso + APOYO,
                                               duracion=nota.duracion - APOYO)]
            continue
        if not del_acorde and puede_pasar(numero, nota, siguiente):
            del_acorde = de_paso(plan, numero, nota, siguiente)
        tenidas[numero].append(replace(nota, alteracion=del_acorde))
    return tenidas


def blue_vecina(plan, grado, compas):
    """Semitonos hasta la nota de blues que resuelve en ese grado; 0 si no tiene ninguna."""
    if alteracion(plan, grado, compas):
        return 0
    if grado % 7 == QUINTA or grado % 7 == TERCERA and plan.modo == "mayor":
        return -1  # quinta o tercera rebajadas, que suben
    return 1 if grado % 7 == CUARTA else 0  # quinta rebajada, que baja a la cuarta


def de_paso(plan, numero, nota, siguiente):
    """Semitonos que convierten una nota breve en nota de blues, si la siguiente la resuelve."""
    destino, meta = siguiente
    paso = meta.grado - nota.grado
    if meta.alteracion or paso not in (-1, 0, 1):
        return 0
    if paso == -1:  # la quinta o la tercera, rebajadas, caen al grado de abajo
        return min(0, blue_vecina(plan, nota.grado, numero))
    if meta.grado % 7 == CUARTA:
        return 0  # solo se llega a ella bajando
    desvio = blue_vecina(plan, meta.grado, destino)
    if not desvio:
        return 0
    distancia = 12 * log2(plan.frecuencia(meta.grado) / plan.frecuencia(nota.grado))
    return round(distancia) + desvio


def marcar(plan, partitura):
    """Señala las terceras y quintas rebajadas, para quien quiera tocarlas de otra manera."""
    def es_blue(evento):
        return round(12 * log2(evento.frecuencia / plan.frecuencia(TONICA))) % 12 in (3, 6)

    return [replace(evento, blue=es_blue(evento)) for evento in partitura]


# --- Respuesta -------------------------------------------------------------

def buscar_silencios(notas, inicio):
    """Tramos de una sección en que la melodía calla. Cada nota es (pulso, fin)."""
    final = inicio + COMPASES_POR_SECCION * PULSOS_POR_COMPAS
    silencios = []
    for (pulso, fin), (siguiente, _) in zip(notas, notas[1:]):
        if inicio <= pulso < final and min(siguiente, final) - fin >= SILENCIO_MINIMO:
            silencios.append((fin, min(siguiente, final), False))
    return silencios
