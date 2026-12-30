"""Cambios de sección de una canción: redobles, silencios, notas de paso y volumen.

Se aplican a las notas ya humanizadas y con azar propio: lo que no está junto a un cambio de
sección queda idéntico. Las notas de la melodía no cambian.
"""

import random
from dataclasses import replace

from .acompanamiento import BATERIA, partir_patron, patron_de
from .estilos import COMPASES_POR_SECCION, PULSOS_POR_COMPAS
from .partitura import humanizar

PULSOS = COMPASES_POR_SECCION * PULSOS_POR_COMPAS  # de una sección
MARGEN = 0.06  # pulsos que puede adelantarse una nota al humanizarla
BAJO_MINIMO = 40  # Hz; por debajo, las notas de paso no se distinguen

# Los recursos de cada clase de cambio, dos como mucho; se reparten para no repetirlos seguidos.
RECURSOS = {
    "climax": [("doble", "paso"), ("doble", "silencio"), ("largo", "silencio")],
    "B": [("adelanto", "largo"), ("adelanto", "silencio"), ("adelanto", "paso")],
    "salida": [("vuelta", "paso"), ("vuelta", "silencio")],
    "puente": [("retirada",), ("retirada", "paso")],
    "final": [("paso",)],
    "igual": [(), (), ("corto",)],
    "otro": [("corto",), ("paso",), ("corto", "paso")],
}
# Pulsos antes del cambio en que cae cada golpe de caja.
REDOBLES = {
    "corto": [[1, 0.5, 0.25], [0.5, 0.25], [1, 0.75, 0.5, 0.25]],
    "largo": [[2, 1.75, 1.5, 1.25, 1, 0.75, 0.5, 0.25],
              [2, 1.5, 1.25, 1, 0.5, 0.25],
              [4, 3.5, 3, 2.5, 2, 1.75, 1.5, 1.25, 1, 0.75, 0.5, 0.25]],
    "doble": [[8, 7, 6, 5, 4, 3.5, 3, 2.5, 2, 1.75, 1.5, 1.25, 1, 0.75, 0.5, 0.25]],
    "vuelta": [[2, 1.5, 1, 0.75, 0.5, 0.25], [1.5, 1, 0.75, 0.5, 0.25]],
}


def clase_de_cambio(plan, seccion):
    """Qué clase de cambio lleva a la sección; manda el más señalado."""
    antes, despues = plan.forma[seccion - 1], plan.forma[seccion]
    if antes == despues:
        if seccion != plan.ultima_a():
            return "otro" if plan.vuelta_de(seccion) else "igual"
        return "climax"
    if antes == "puente":
        return "salida"
    if seccion == plan.ultima_a():
        return "climax"
    return despues if despues in ("B", "puente", "final") else "otro"


def elegir_recursos(plan):
    """Los recursos con que se entra en cada sección, desde la segunda."""
    azar = random.Random(repr(("transiciones", plan.tonica, plan.tempo)))
    mazos, elegidos = {}, {}
    for seccion in range(1, len(plan.forma)):
        if (plan.vuelta_de(seccion) or [0, 0])[1]:
            continue  # dentro de una vuelta de blues no hay cambio
        clase = clase_de_cambio(plan, seccion)
        if not mazos.get(clase):
            mazos[clase] = azar.sample(RECURSOS[clase], len(RECURSOS[clase]))
        elegidos[seccion] = mazos[clase].pop()
    return elegidos


class Enlace:
    """Las voces de la canción alrededor de un cambio de sección."""

    def __init__(self, plan, orquesta, partes, seccion):
        self.plan, self.orquesta, self.partes = plan, orquesta, partes
        self.seccion = seccion
        self.cambio = seccion * PULSOS  # pulso en que entra la sección
        self.azar = random.Random(repr(("transicion", plan.tonica, plan.tempo, seccion)))
        self.hueco = 0  # pulsos que calla la banda antes del cambio

    # --- Consultas ---

    def pulso(self, evento):
        return evento.inicio * self.plan.tempo / 60

    def entre(self, voz, desde, hasta):
        """Lo que empieza entre dos pulsos, contados desde el cambio."""
        desde, hasta = self.cambio + desde - MARGEN, self.cambio + hasta - MARGEN
        return [e for e in self.partes[voz] if desde <= self.pulso(e) < hasta]

    def ultimo_compas(self, pieza, seccion):
        """El del patrón que toca esa pieza al final de la sección."""
        patrones = getattr(self.plan.estilo, pieza)
        compases = partir_patron(patron_de(self.plan, patrones, pieza, self.plan.forma[seccion]))
        return compases[(COMPASES_POR_SECCION - 1) % len(compases)]

    # --- Cambios sobre las voces ---

    def quitar(self, voz, eventos):
        fuera = {id(e) for e in eventos}
        self.partes[voz] = [e for e in self.partes[voz] if id(e) not in fuera]

    def poner(self, voz, eventos):
        self.partes[voz] = self.partes[voz] + humanizar(self.azar, eventos,
                                                        self.orquesta.instrumentos)

    def cortar(self, voz, pulso, elegida=lambda evento: True):
        """Suelta en ese pulso, desde el cambio, las notas que siguen sonando."""
        limite = (self.cambio + pulso) * 60 / self.plan.tempo
        self.partes[voz] = [
            replace(e, duracion=limite - e.inicio)
            if e.inicio < limite - MARGEN * 60 / self.plan.tempo
            and e.inicio + e.duracion > limite and elegida(e) else e
            for e in self.partes[voz]]

    def golpes(self, pieza, pulsos_y_fuerzas):
        """Golpes de batería, con los pulsos contados desde el cambio."""
        golpes = []
        for pulso, fuerza in pulsos_y_fuerzas:
            golpe = self.plan.evento(self.cambio + pulso, 0.5, BATERIA[pieza], fuerza, pieza)
            golpe = replace(golpe, intensidad=min(1, fuerza * self.plan.fuerza(golpe)))
            golpes += [replace(golpe, instrumento=nombre)
                       for nombre in self.orquesta.voces.get(pieza, ())]
        self.poner("bateria", golpes)

    def quitar_redoble_fijo(self):
        """El que lleva la batería en todos los cambios; vuelve la caja del ritmo, si la había."""
        if self.plan.empieza_parte(self.seccion):
            suyos = self.ultimo_compas("caja", self.seccion - 1)
            redoble = [p for p in (3.25, 3.5, 3.75) if (p,) not in suyos and p not in suyos]
            self.quitar("bateria", [
                e for pulso in redoble for e in self.entre("bateria", pulso - 4, pulso - 3.75)
                if e.voz == "caja"])

    # --- Recursos ---

    def redoblar(self, tipo):
        tope = 2 * PULSOS_POR_COMPAS if tipo == "doble" else PULSOS_POR_COMPAS
        # Con un silencio detrás, el redoble entero va antes.
        pulsos = [p + self.hueco for p in self.azar.choice(REDOBLES[tipo])]
        pulsos = [p for p in pulsos if p <= tope]
        inicio = -pulsos[0]
        if not self.entre("bateria", -PULSOS_POR_COMPAS, 0) and tipo != "vuelta":
            return  # donde no toca la batería no se redobla
        self.quitar("bateria", self.entre("bateria", inicio, 0))
        crece = self.plan.forma[self.seccion - 1] not in ("intro", "puente")
        # La intro y el puente ya suben de volumen.
        self.golpes("caja", [(-p, 0.95 - (0.45 * p / pulsos[0] if crece else 0.1))
                             for p in pulsos])
        self.golpes("bombo", [(-p, 0.9) for p in range(int(pulsos[0]), 0, -1) if p > self.hueco])

    def retirada(self):
        """La batería se va del puente poco a poco: la caja, el bombo y, al final, el platillo."""
        self.golpes("bombo", [(0, 0.9), (2, 0.8), (4, 0.6)])
        self.golpes("platillo", [(p, 0.9 - 0.08 * p) for p in range(10)])

    def vuelta(self):
        self.golpes("platillo", [(-p, 0.7) for p in (4, 3.5, 3, 2.5)])
        self.golpes("bombo", [(-p, 0.8) for p in (4, 3)])
        self.redoblar("vuelta")

    def adelanto(self):
        """Las guitarras tocan ya el ritmo de la B en el final del último compás."""
        ritmo = self.ultimo_compas("acordes", self.seccion)
        desde = max((pulso for pulso, *_ in ritmo if pulso <= 2), default=0)
        inicio = desde - PULSOS_POR_COMPAS
        moldes = {}
        for e in self.entre("acordes", -PULSOS_POR_COMPAS, 0):
            moldes[e.instrumento, round(e.frecuencia, 3)] = e
        if not moldes:
            return
        self.quitar("acordes", self.entre("acordes", inicio, 0))
        self.cortar("acordes", inicio)
        segundos = 60 / self.plan.tempo
        self.poner("acordes", [
            replace(molde, inicio=(self.cambio - PULSOS_POR_COMPAS + pulso) * segundos,
                    duracion=0.95 * duracion * segundos)
            for pulso, duracion, *_ in ritmo if pulso >= desde for molde in moldes.values()])

    def paso(self):
        """El bajo, o la guitarra si no hay, llega por grados al primer acorde siguiente."""
        voz = next((v for v in ("bajo", "acordes")
                    if self.entre(v, -PULSOS_POR_COMPAS, 0) and self.entre(v, 0, 1)), None)
        if not voz:
            return
        cuantas = self.azar.choice([2, 3])
        previas = self.entre(voz, -PULSOS_POR_COMPAS, -0.5 * cuantas) or self.entre(voz, -4, 0)
        self.quitar(voz, self.entre(voz, -0.5 * cuantas, 0))
        self.cortar(voz, -0.5 * cuantas)
        grado, segundos = self.plan.acordes[self.cambio // PULSOS_POR_COMPAS], 60 / self.plan.tempo
        notas = []
        for nombre in {e.instrumento: None for e in previas}:
            ultima = [e for e in previas if e.instrumento == nombre][-1]
            meta = min((e for e in self.entre(voz, 0, 1) if e.instrumento == nombre),
                       key=lambda e: (round(self.pulso(e), 1), e.frecuencia), default=None)
            if meta is None:
                continue
            # Se cuenta desde la nota que sonará, que ya ha subido de tono si toca.
            baja = ultima.frecuencia > meta.frecuencia * 1.01 or self.lejos(
                meta, grado, -cuantas) < BAJO_MINIMO
            notas += [replace(ultima, inicio=(self.cambio - 0.5 * i) * segundos,
                              duracion=0.45 * segundos,
                              frecuencia=self.lejos(meta, grado, i if baja else -i))
                      for i in range(cuantas, 0, -1)]
        self.poner(voz, notas)

    def lejos(self, meta, grado, pasos):
        """La frecuencia a esos grados de la escala de la nota de llegada."""
        return meta.frecuencia * self.plan.frecuencia(grado + pasos) / self.plan.frecuencia(grado)

    def silencio(self):
        """Calla la banda; queda la melodía, salvo lo que sostenga una guitarra con distorsión."""
        pulso = -self.hueco
        for voz in self.partes:
            if voz == "melodia":
                self.cortar(voz, pulso, lambda e: e.instrumento in self.orquesta.instrumentos
                            and self.orquesta.instrumentos[e.instrumento].distorsion > 0)
            else:
                self.quitar(voz, self.entre(voz, pulso, 0))
                self.cortar(voz, pulso)

    def graduar(self):
        """Lleva el volumen del último compás hasta el de la sección que entra."""
        antes = self.plan.forma[self.seccion - 1]
        if antes in ("intro", "puente"):  # estas ya cambian dentro de Plan.fuerza
            return
        razon = self.plan.fuerza_de(self.seccion) / self.plan.fuerza_de(self.seccion - 1)
        for voz in self.partes:
            cambiadas = {id(e) for e in self.entre(voz, -PULSOS_POR_COMPAS, 0)}
            self.partes[voz] = [
                replace(e, intensidad=min(1, e.intensidad * (1 + (razon - 1) * max(
                    0, (self.pulso(e) - self.cambio) / PULSOS_POR_COMPAS + 1))))
                if id(e) in cambiadas else e for e in self.partes[voz]]

    def aplicar(self, recursos):
        if "silencio" in recursos:  # más corto si las guitarras adelantan el ritmo, para oírlo
            self.hueco = 0.5 if "adelanto" in recursos else self.azar.choice([0.5, 1])
        self.quitar_redoble_fijo()
        for recurso in recursos:
            if recurso in ("corto", "largo", "doble"):
                self.redoblar(recurso)
            elif recurso != "silencio":
                getattr(self, recurso)()
        self.graduar()
        if self.hueco:  # al final, para que calle también lo añadido
            self.silencio()


def enlazar_secciones(plan, orquesta, partes):
    """Las mismas voces, con los cambios de sección preparados."""
    partes = dict(partes)
    for seccion, recursos in elegir_recursos(plan).items():
        Enlace(plan, orquesta, partes, seccion).aplicar(recursos)
    return partes
