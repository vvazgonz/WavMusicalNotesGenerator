"""Los cambios de sección de rock se preparan sin tocar el tema ni el resto de la canción."""

import random
import unittest
from collections import Counter
from dataclasses import replace

from musica.archivos import cargar_estilo, estilos_incluidos
from musica.pieza import componer_pieza
from musica.plan import planificar
from musica.transiciones import PULSOS, clase_de_cambio, elegir_recursos

SEMILLAS = range(8)
MELODIA = ("voz", "guitarra_solista", "guitarra_melodia", "guitarra_octava")
LLAMATIVOS = {"largo", "doble", "silencio", "adelanto", "vuelta"}


class Transiciones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("rock")
        cls.sin = replace(cls.estilo, transiciones=False)

    def tocar(self, estilo, semilla, forma=None, cancion=True, **voces):
        rng = random.Random(semilla)
        plan = planificar(rng, estilo, None, cancion, None, None, forma)
        return plan, componer_pieza(rng, plan, self.orquesta, **voces)

    def canciones(self):
        for semilla in SEMILLAS:
            for forma in (1, 2, 3):
                with self.subTest(semilla=semilla, forma=forma):
                    plan, antes = self.tocar(self.sin, semilla, forma)
                    yield plan, antes, self.tocar(self.estilo, semilla, forma)[1]

    def desde_el_cambio(self, plan, evento, seccion):
        return evento.inicio * plan.tempo / 60 - seccion * PULSOS

    def test_solo_en_las_canciones_de_rock(self):
        con = [nombre for nombre in estilos_incluidos() if cargar_estilo(nombre)[0].transiciones]
        self.assertEqual(con, ["rock"])
        self.assertEqual(self.tocar(self.estilo, 5, cancion=False)[1],
                         self.tocar(self.sin, 5, cancion=False)[1])

    def test_la_melodia_no_cambia(self):
        for _, antes, ahora in self.canciones():
            notas = [[(e.inicio, e.frecuencia) for e in partitura
                      if e.instrumento in MELODIA]
                     for partitura in (antes, ahora)]
            self.assertEqual(*notas)

    def test_lejos_de_los_cambios_todo_sigue_igual(self):
        def lejanas(plan, partitura):
            """Las que no están en los dos compases previos a un cambio, ni en el puente."""
            pulsos = [(e.inicio * plan.tempo / 60, e) for e in partitura]
            return Counter(replace(e, duracion=0) for pulso, e in pulsos
                           if pulso % PULSOS < PULSOS / 2 - 0.5
                           and plan.nombre_seccion(int(pulso // PULSOS)) != "puente")

        for plan, antes, ahora in self.canciones():
            self.assertEqual(lejanas(plan, antes), lejanas(plan, ahora))

    def test_recursos(self):
        vistos = set()
        for plan, _, ahora in self.canciones():
            self.assertEqual(elegir_recursos(plan), elegir_recursos(plan))
            for seccion, recursos in elegir_recursos(plan).items():
                clase = clase_de_cambio(plan, seccion)
                vistos |= {*recursos}
                self.assertLessEqual(len(recursos), 2)
                if LLAMATIVOS & {*recursos}:
                    self.assertIn(clase, ("B", "salida", "climax"))
                self.assertEqual("adelanto" in recursos, clase == "B")
                if "doble" in recursos:
                    self.assertEqual(seccion, plan.ultima_a())
        self.assertEqual(vistos, LLAMATIVOS | {"corto", "paso", "retirada"})

    def test_en_el_silencio_solo_queda_la_melodia(self):
        for plan, _, ahora in self.canciones():
            for seccion, recursos in elegir_recursos(plan).items():
                if "silencio" not in recursos:
                    continue
                for e in ahora:
                    pulso = self.desde_el_cambio(plan, e, seccion)
                    fin = pulso + e.duracion * plan.tempo / 60
                    if e.instrumento != "voz" and e.voz == "" and pulso < -0.6:
                        self.assertLess(fin, -0.4)
                    if e.instrumento not in MELODIA:
                        self.assertFalse(-0.4 < pulso < -0.1)

    def test_la_bateria_sale_y_vuelve_en_el_puente(self):
        for plan, _, ahora in self.canciones():
            if "puente" not in plan.forma:
                continue
            puente = plan.forma.index("puente")
            golpes = [[e for e in ahora if e.voz in ("bombo", "caja", "platillo")
                       and 4 * compas <= self.desde_el_cambio(plan, e, puente) + 0.1
                       < 4 * compas + 4] for compas in range(4)]
            cuantos = [len(compas) for compas in golpes]
            self.assertGreater(cuantos[0], cuantos[1])
            self.assertGreater(cuantos[1], cuantos[2])
            self.assertGreater(cuantos[3], cuantos[0])
            self.assertFalse([e for compas in golpes[:3] for e in compas if e.voz == "caja"])

    def test_el_paso_lleva_al_acorde_siguiente(self):
        for plan, _, ahora in self.canciones():
            bajo = sorted((e for e in ahora if e.instrumento == "bajo_electrico"),
                          key=lambda e: e.inicio)
            for seccion, recursos in elegir_recursos(plan).items():
                if "paso" in recursos:
                    ultima = [e for e in bajo if self.desde_el_cambio(plan, e, seccion) < -0.1][-1]
                    meta = bajo[bajo.index(ultima) + 1]
                    razon = max(ultima.frecuencia, meta.frecuencia) / min(ultima.frecuencia,
                                                                          meta.frecuencia)
                    self.assertTrue(2 ** (0.9 / 12) < razon < 2 ** (2.1 / 12))

    def test_una_voz_aislada_suena_igual(self):
        for voz in ("melodia", "acordes", "bajo", "bateria"):
            completa = Counter(self.tocar(self.estilo, 42)[1])
            sola = Counter(self.tocar(self.estilo, 42, voces=[voz])[1])
            self.assertTrue(sola)
            self.assertFalse(sola - completa)


if __name__ == "__main__":
    unittest.main()
