"""Plan de la pieza: tonalidad, tempo y acordes que comparten todas las voces."""

import random
from dataclasses import dataclass, field, replace

from . import blues, vueltas
from .estilos import (
    Arreglo, COMPASES_POR_SECCION, ESCALAS, Estilo, FORMA, FRASES, PULSOS_POR_COMPAS, ROMANOS,
    VUELTAS,
)
from .partitura import Evento

NOTAS = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
RETIRADA = 0.8  # fuerza de una vuelta en que la banda se retira, respecto a las demás
DO_CENTRAL = 440 * 2 ** (-9 / 12)


@dataclass(frozen=True)
class Plan:
    """Lo que comparten todas las voces de una pieza."""
    tonica: int  # semitonos sobre Do
    estilo: Estilo
    modo: str
    tempo: int  # pulsos por minuto
    acordes: list  # grado del acorde de cada compás; el último es el cierre
    forma: list  # sección de cada grupo de compases
    subida: int = 0  # semitonos que sube desde la última A
    dinamica: dict = None  # fuerza de cada sección; sin ella, todas suenan igual
    intro: str = ""  # cuál de las del estilo
    numero_forma: int = 0  # cuál de las del estilo, desde 1; 0 en una pieza corta
    arreglo: Arreglo = None  # si el estilo los tiene
    papeles: list = field(default_factory=list)  # cómo se toca cada vuelta de una canción de blues
    progresion: list = None  # la de las vueltas, sin cambiar el compás final de la última
    # Se anota al componer: posición del ritmo principal y del de contraste de cada pieza.
    ritmos: dict = field(default_factory=dict, compare=False)

    def frecuencia(self, grado, compas=None):
        """La de un grado de la escala; con el compás, alterado como pida su acorde de blues."""
        octava, posicion = divmod(grado, 7)
        semitonos = self.tonica + 12 * octava + ESCALAS[self.modo][posicion]
        if compas is not None and self.estilo.blues:
            semitonos += blues.alteracion(self, grado, compas)
        return DO_CENTRAL * 2 ** (semitonos / 12)

    def con_swing(self, pulso):
        """Retrasa un poco la segunda semicorchea de cada corchea."""
        swing = self.estilo.swing
        corchea, resto = divmod(2 * pulso, 1)
        if resto < 0.5:
            return (corchea + 2 * resto * swing) / 2
        return (corchea + swing + (2 * resto - 1) * (1 - swing)) / 2

    def evento(self, pulso, duracion, frecuencia, intensidad, voz=""):
        """Crea un evento a partir de tiempos en pulsos."""
        segundos = 60 / self.tempo
        if self.estilo.swing != 0.5:
            inicio = self.con_swing(pulso)
            pulso, duracion = inicio, self.con_swing(pulso + duracion) - inicio
        return Evento(pulso * segundos, duracion * segundos, frecuencia, intensidad, voz=voz)

    def seccion_de(self, evento):
        """Número de la sección en que empieza el evento; el compás de cierre va aparte."""
        return self.compas_de(evento) // COMPASES_POR_SECCION

    def compas_de(self, evento):
        return int(evento.inicio * self.tempo / 60 / PULSOS_POR_COMPAS + 1e-6)

    def nombre_seccion(self, seccion):
        """Vacío en el compás de cierre."""
        return self.forma[seccion] if seccion < len(self.forma) else ""

    def es_anacrusa(self, evento):
        """Si cae en el último pulso de una sección, y por tanto lleva a la siguiente."""
        pulsos = PULSOS_POR_COMPAS * COMPASES_POR_SECCION
        return (evento.inicio * self.tempo / 60 + 1e-6) % pulsos >= pulsos - 1

    def vuelta_de(self, seccion):
        """Número de vuelta y de frase dentro de ella, desde 0; None si no está en ninguna."""
        if not self.estilo.doce or self.nombre_seccion(seccion) not in VUELTAS:
            return None
        return divmod(sum(nombre in VUELTAS for nombre in self.forma[:seccion]), FRASES)

    def papel_de(self, seccion):
        vuelta = self.vuelta_de(seccion)
        return self.papeles[vuelta[0]] if vuelta and self.papeles else ""

    def empieza_parte(self, seccion):
        """Si en ella empieza algo distinto de lo anterior, otra vuelta o el cierre."""
        vuelta = self.vuelta_de(seccion)
        return (seccion == 0 or self.nombre_seccion(seccion) != self.forma[seccion - 1]
                or vuelta is not None and vuelta[1] == 0)

    def partes(self):
        """Nombre, primera sección y la que sigue de cada parte: una sección o una vuelta."""
        partes, seccion = [], 0
        while seccion < len(self.forma):
            fin = seccion + (FRASES if self.vuelta_de(seccion) else 1)
            partes.append((self.forma[seccion], seccion, fin))
            seccion = fin
        return partes

    def ultima_a(self):
        """Donde empieza la última A."""
        return max(inicio for nombre, inicio, _ in self.partes() if nombre == "A")

    def fuerza_de(self, seccion):
        """La que tiene la sección, sin contar cómo crece o baja dentro de ella."""
        papel = self.papel_de(seccion)
        if papel == "intensa" or not self.papeles and seccion == self.ultima_a():
            return self.dinamica["climax"]
        fuerza = self.dinamica[self.nombre_seccion(seccion) or self.forma[-1]]
        return RETIRADA * fuerza if papel == "retirada" else fuerza

    def fuerza(self, evento):
        """Fuerza de la sección. La intro crece entera, y el puente en su último compás."""
        if not self.dinamica:
            return 1

        de = self.fuerza_de
        seccion = self.seccion_de(evento)
        compas = evento.inicio * self.tempo / 60 / PULSOS_POR_COMPAS
        if self.nombre_seccion(seccion) == "intro":
            inicio, fin = self.tramo_intro(self.compas_de(evento))
            avance = (compas - inicio) / (fin - inicio)
            return de(seccion) + avance * (de(fin // COMPASES_POR_SECCION) - de(seccion))
        if self.nombre_seccion(seccion) == "puente":
            avance = max(0, compas - (seccion + 1) * COMPASES_POR_SECCION + 1)
            return de(seccion) + avance * (de(seccion + 1) - de(seccion))
        return de(seccion)

    def tramo_intro(self, compas):
        """Primer compás de la intro que incluye el dado, y el que la sigue."""
        inicio = fin = compas // COMPASES_POR_SECCION
        while inicio > 0 and self.forma[inicio - 1] == "intro":
            inicio -= 1
        while self.nombre_seccion(fin) == "intro":
            fin += 1
        return inicio * COMPASES_POR_SECCION, fin * COMPASES_POR_SECCION

    def compas_de_intro(self, compas):
        """Posición del compás en la intro, desde 1; 0 si no está en ella."""
        if self.nombre_seccion(compas // COMPASES_POR_SECCION) != "intro":
            return 0
        return compas - self.tramo_intro(compas)[0] + 1

    def acordes_de(self, seccion):
        inicio = seccion * COMPASES_POR_SECCION
        return self.acordes[inicio:inicio + COMPASES_POR_SECCION]

    def acordes_del_tema(self):
        """Los de la primera A, aunque la canción empiece por otra sección."""
        if self.estilo.doce:
            return self.progresion
        return self.acordes_de(self.forma.index("A"))

    def tonalidad(self):
        return f"{NOTAS[self.tonica]} {self.modo}, {self.tempo} ppm"

    def romano(self, compas):
        escrito = ROMANOS[self.modo][self.acordes[compas]]
        return blues.romano(self, compas, escrito) if self.estilo.blues else escrito

    def __str__(self):
        forma = "-".join(nombre for nombre, *_ in self.partes())
        partes = [f"{self.tonalidad()}, " + f"forma {self.numero_forma or ''}".rstrip()
                  + f" {forma}"]
        for letra in [nombre for nombre in ("A", "B", "puente") if nombre in self.forma]:
            inicio, fin = next(parte[1:] for parte in self.partes() if parte[0] == letra)
            partes.append(f"{letra}: " + " ".join(self.romano(compas) for compas in range(
                inicio * COMPASES_POR_SECCION, fin * COMPASES_POR_SECCION)))
        if self.papeles:
            partes.append("vueltas: " + ", ".join(papel or "normal" for papel in self.papeles))
        if self.intro:
            partes.append(f"intro: {self.intro}")
        if self.arreglo:
            partes.append(f"arreglo: {self.arreglo.nombre}")
        if self.subida:
            partes.append(f"sube {self.subida} semitonos en la última A")
        return " | ".join(partes)


def ajustar_forma(forma, tempo, duracion):
    """Repite o recorta el cuerpo de la canción para acercarse a los segundos pedidos."""
    inicio = next(i for i, nombre in enumerate(forma) if nombre != "intro")
    fin = next(i for i in range(len(forma), 0, -1) if forma[i - 1] != "final")
    intro, cuerpo, final = forma[:inicio], forma[inicio:fin], forma[fin:]
    compases = duracion * tempo / 60 / PULSOS_POR_COMPAS - 1  # sin el de cierre
    secciones = round(compases / COMPASES_POR_SECCION) - len(intro) - len(final)
    ajustado = []
    # Al enlazar una vuelta con otra se evitan más de dos A seguidas; varias vueltas bastan
    # siempre, salvo que la forma sea solo de A.
    for nombre in cuerpo * (2 * max(1, secciones)):
        if nombre != "A" or ajustado[-2:] != ["A", "A"] or set(cuerpo) == {"A"}:
            ajustado.append(nombre)
    ajustado = ajustado[:max(1, secciones)]
    ajustado[-1] = "A"  # se vuelve al tema antes de terminar
    if ajustado[-3:] == ["A", "A", "A"] and "B" in cuerpo:
        ajustado[-2] = "B"
    return intro + ajustado + final


def elegir_forma(estilo, tonica, tempo, numero=None):
    """El número y las secciones de una forma del estilo: la pedida, o una al azar.

    Su azar no depende de los acordes, para que editarlos no cambie también la forma.
    """
    azar = random.Random(repr(("forma", tonica, tempo)))
    if estilo.doce:
        numero = numero or azar.choice(vueltas.que_caben(estilo.formas, tempo))
    numero = numero or azar.randint(1, len(estilo.formas))
    return numero, estilo.formas[numero - 1]


def planificar(rng, estilo, modo=None, cancion=False, duracion=None, intro=None, forma=None):
    """Sortea el plan de una pieza corta o, con la misma semilla, el de su canción.

    La forma se pide por su número, desde 1.
    """
    # El modo se sortea siempre, para que fijarlo no altere el resto del azar.
    sorteado = rng.choice(list(estilo.progresiones))
    modo = modo or sorteado
    progresion_a = rng.choice(estilo.progresiones[modo])
    tonica, tempo = rng.randrange(12), rng.randint(*estilo.tempo)
    if estilo.doce:
        plan = Plan(tonica, estilo, modo, tempo, [], [], progresion=progresion_a)
        plan = planificar_vueltas(plan, cancion, duracion, forma)
        if cancion or duracion:
            return completar_cancion(plan, intro, progresion_a)
        return elegir_arreglo(plan)
    progresion_b = rng.choice([p for p in estilo.progresiones[modo] if p != progresion_a])
    # El puente usa otra progresión si la hay. Tiene su propio azar para no alterar el del tema.
    otras = [p for p in estilo.progresiones[modo] if p not in (progresion_a, progresion_b)]
    azar_puente = random.Random(repr((tonica, tempo, progresion_a, progresion_b)))
    progresiones = {"B": progresion_b, "puente": azar_puente.choice(otras or [progresion_b])}

    numero, secciones = 0, FORMA
    if cancion or duracion:
        numero, secciones = elegir_forma(estilo, tonica, tempo, forma)
    if duracion:
        secciones = ajustar_forma(secciones, elegir_arreglo(
            Plan(tonica, estilo, modo, tempo, [], secciones, numero_forma=numero)).tempo, duracion)
    acordes = [acorde for nombre in secciones for acorde in progresiones.get(nombre, progresion_a)]
    # Un compás extra de tónica para que la pieza termine resuelta.
    plan = Plan(tonica, estilo, modo, tempo, acordes + [0], secciones,
                numero_forma=numero)
    if numero:
        return completar_cancion(plan, intro, progresion_b, progresion_a)
    return elegir_arreglo(plan)


def planificar_vueltas(plan, cancion, duracion, forma):
    """La forma y los acordes de un blues de doce compases; la pieza corta es una sola vuelta."""
    numero, partes = 0, ["A"]
    if cancion or duracion:
        numero, partes = elegir_forma(plan.estilo, plan.tonica, plan.tempo, forma)
    if duracion:
        partes = vueltas.ajustar_vueltas(partes, plan.tempo, duracion)
    papeles = vueltas.repartir_papeles(partes, plan.tonica, plan.tempo) if numero else []
    acordes = vueltas.acordes_de_vueltas(partes, plan.progresion)
    return replace(plan, forma=vueltas.desplegar(partes), acordes=acordes + [0],
                   numero_forma=numero, papeles=papeles)


def completar_cancion(plan, intro, *progresiones):
    """Lo que una canción añade a su forma: intro, arreglo, subida y dinámica."""
    estilo, tonica, tempo = plan.estilo, plan.tonica, plan.tempo
    if "intro" in plan.forma:
        azar_intro = random.Random(repr((tempo, tonica, *progresiones)))
        sorteada = azar_intro.choice(list(estilo.intros))
        plan = replace(plan, intro=intro or sorteada)
    return replace(elegir_arreglo(plan), subida=estilo.subida, dinamica=estilo.dinamica)


def elegir_arreglo(plan):
    """El de una canción; si es una formación, también el de su pieza corta."""
    if not plan.estilo.arreglos or not (plan.numero_forma or plan.estilo.formaciones):
        return plan
    azar = random.Random(repr(("arreglo", plan.tonica, plan.tempo)))
    arreglo = azar.choice(plan.estilo.arreglos)
    return replace(plan, arreglo=arreglo, tempo=tempo_del_arreglo(plan, arreglo))


def tempo_del_arreglo(plan, arreglo):
    """El sorteado, llevado al mismo punto del tempo del arreglo; así no hay que sortear otro."""
    if not arreglo.tempo:
        return plan.tempo
    (minimo, maximo), (lento, rapido) = plan.estilo.tempo, arreglo.tempo
    avance = (plan.tempo - minimo) / (maximo - minimo) if maximo > minimo else 0.5
    return round(lento + avance * (rapido - lento))
