"""La armonía, las notas de blues y las frases con aire de blues-rock."""

import math
import random
import unittest

from musica.archivos import cargar_estilo, estilos_incluidos
from musica.pieza import componer_pieza
from musica.plan import planificar

SEMILLAS = range(5)
MELODIA = ("voz", "guitarra_solista")
NATURALES = {"mayor": {0, 2, 4, 5, 7, 9, 10, 11}, "menor": {0, 2, 3, 5, 7, 8, 10, 11},
             "dorico": {0, 2, 3, 5, 7, 9, 10}}


class Blues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("blues-rock")

    def canciones(self, modo):
        for semilla in SEMILLAS:
            with self.subTest(modo=modo, semilla=semilla):
                rng = random.Random(semilla)
                plan = planificar(rng, self.estilo, modo, True)
                yield plan, componer_pieza(rng, plan, self.orquesta)

    def semitono(self, plan, evento):
        """Desde la tónica, sin reducir a la octava."""
        return round(12 * math.log2(evento.frecuencia / plan.frecuencia(0)))

    def compas(self, plan, evento):
        """El suyo, aunque al humanizarla se haya adelantado un poco."""
        return int(evento.inicio * plan.tempo / 240 + 0.02)

    def test_solo_en_blues_rock(self):
        con = [nombre for nombre in estilos_incluidos() if cargar_estilo(nombre)[0].blues]
        self.assertEqual(con, ["blues-rock"])

    def test_acordes_de_septima(self):
        """Cada acorde lleva tercera y séptima menor; en mayor y en el V7, la tercera es mayor."""
        for modo in self.estilo.progresiones:
            for plan, partitura in self.canciones(modo):
                for compas, acorde in enumerate(plan.acordes):
                    raiz = round(12 * math.log2(plan.frecuencia(acorde) / plan.frecuencia(0)))
                    notas = {(self.semitono(plan, e) - raiz) % 12 for e in partitura
                             if e.instrumento == "guitarra_izquierda"
                             and self.compas(plan, e) == compas}
                    vuelve = acorde == 4 and plan.acordes[compas + 1] == 0
                    mayor = (modo == "mayor" or modo == "menor" and (vuelve or acorde == 5)
                             or modo == "dorico" and acorde == 3)
                    self.assertLessEqual(notas, {0, 4 if mayor else 3, 10})
                    self.assertEqual(plan.romano(compas).isupper(), mayor)

    def test_las_notas_de_blues_resuelven(self):
        for modo in self.estilo.progresiones:
            total = 0
            for plan, partitura in self.canciones(modo):
                melodia = sorted((e for e in partitura if e.instrumento in MELODIA),
                                 key=lambda e: e.inicio)
                for nota, siguiente in zip(melodia, melodia[1:]):
                    tono = self.semitono(plan, nota) % 12
                    acorde = plan.acordes[self.compas(plan, nota)]
                    if modo == "menor" and acorde == 5 and tono == 6:
                        continue  # la séptima del VI7
                    if modo == "mayor" and acorde == 3:
                        self.assertNotEqual(tono, 4)  # sobre IV7, la tercera va rebajada
                        if tono == 3:
                            continue
                    if tono in NATURALES[modo]:
                        continue
                    total += 1
                    salto = abs(self.semitono(plan, siguiente) - self.semitono(plan, nota))
                    espera = (siguiente.inicio - nota.inicio) * plan.tempo / 60
                    self.assertLessEqual(salto, 2)
                    self.assertLessEqual(espera, 1.1)
            self.assertGreater(total, 5)

    def test_las_frases_dejan_sitio_a_la_respuesta(self):
        for plan, partitura in self.canciones(None):
            def suenan(instrumentos, compas, desde, hasta):
                return any(e.instrumento in instrumentos
                           and 4 * compas + desde < e.inicio * plan.tempo / 60
                           < 4 * compas + hasta for e in partitura)

            contestadas = 0
            for seccion, nombre in enumerate(plan.forma):
                if nombre == "A":
                    self.assertFalse(suenan(MELODIA, 4 * seccion + 2, 2.6, 7.9))
                    contestadas += suenan(["guitarra_respuesta"], 4 * seccion + 2, 2.2, 7.9)
            self.assertEqual(contestadas, plan.forma.count("A"))


if __name__ == "__main__":
    unittest.main()
