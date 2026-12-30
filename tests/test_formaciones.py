"""Las formaciones de blues: quién toca cada canción, sin cambiar lo que se compone."""

import random
import unittest
from collections import Counter
from dataclasses import replace

from musica.archivos import CARPETA_ESTILOS, cargar_estilo, completar, montar_estilo
from musica.pieza import componer_pieza
from musica.plan import planificar

FORMACIONES = {
    "armonica": {"voz", "armonica", "guitarra_blues", "piano", "contrabajo", "caja"},
    "guitarra": {"voz", "guitarra_solista", "guitarra_blues", "organo", "bajo_electrico", "caja"},
    "piano": {"voz", "piano_bar_solista", "piano_bar_octava", "guitarra_blues", "piano_bar",
              "contrabajo", "caja"},
    "acustica": {"voz", "acustica_solista", "armonica_respuesta", "acustica", "contrabajo",
                 "escobilla"},
    "saxofon": {"saxofon", "guitarra_solista", "piano_respuesta", "rhodes", "bajo_electrico",
                "caja"},
}
COMUNES = {"bombo", "platillo", "plato"}


def propio(**tablas):
    """Un estilo que hereda de blues."""
    return montar_estilo(completar({"base": "blues"} | tablas, CARPETA_ESTILOS))


class Formaciones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("blues")

    def tocar(self, semilla, cancion=True, formacion=None, estilo=None, orquesta=None):
        estilo = estilo or self.estilo
        if formacion:
            estilo = replace(estilo, arreglos=[a for a in estilo.arreglos
                                               if a.nombre == formacion])
        rng = random.Random(semilla)
        plan = planificar(rng, estilo, None, cancion)
        return plan, componer_pieza(rng, plan, orquesta or self.orquesta)

    def test_salen_todas_y_la_corta_lleva_la_de_su_cancion(self):
        salen = Counter()
        for semilla in range(200):
            corta, cancion = (planificar(random.Random(semilla), self.estilo, None, larga)
                              for larga in (False, True))
            self.assertEqual(corta.arreglo, cancion.arreglo)
            salen[cancion.arreglo.nombre] += 1
        self.assertEqual(set(salen), set(FORMACIONES))
        self.assertGreater(min(salen.values()), 20)

    def test_tocan_los_suyos(self):
        for formacion, suyos in FORMACIONES.items():
            for semilla in range(3):
                with self.subTest(formacion=formacion, semilla=semilla):
                    _, partitura = self.tocar(semilla, formacion=formacion)
                    self.assertEqual({e.instrumento for e in partitura}, suyos | COMUNES)

    def test_no_cambian_la_melodia(self):
        """El mismo número de notas, a la vez y con la misma altura, salvo la octava."""
        def melodia(semilla, formacion):
            plan, partitura = self.tocar(semilla, formacion=formacion)
            voces = plan.arreglo.voces
            tocan = {voces.get(voz, self.orquesta.voces[voz])[0] for voz in ("melodia", "solo")}
            return sorted((e.inicio, e.frecuencia) for e in partitura if e.instrumento in tocan)

        for semilla in range(3):
            original = melodia(semilla, "armonica")
            for formacion in FORMACIONES:
                otra = melodia(semilla, formacion)
                self.assertEqual(len(otra), len(original))
                for (antes, nota), (despues, suya) in zip(original, otra):
                    self.assertAlmostEqual(antes, despues, delta=0.15)
                    razon = suya / nota
                    self.assertTrue(any(abs(razon - 2 ** n) < 0.01 for n in (-1, 0, 1)), razon)

    def test_en_la_primera_vuelta_no_falta_nadie(self):
        """Crecen las vueltas, no los arreglos: la batería conserva sus golpes a contratiempo."""
        for semilla in range(4):
            plan, partitura = self.tocar(semilla)
            inicio = next(p[1] for p in plan.partes() if p[0] in ("A", "solo"))
            pulsos = [e.inicio * plan.tempo / 60 - 16 * inicio for e in partitura
                      if e.voz == "platillo"]
            self.assertTrue(any(16 < p < 46 and abs(p - round(p)) > 0.2 for p in pulsos))

    def test_un_estilo_derivado_puede_quedarse_con_una(self):
        estilo, orquesta = propio(cancion={"arreglos": ["piano"]})
        for semilla in range(3):
            plan, _ = self.tocar(semilla, estilo=estilo, orquesta=orquesta)
            self.assertEqual(plan.arreglo.nombre, "piano")

    def test_lo_que_elige_un_estilo_derivado_manda(self):
        estilo, orquesta = propio(voces={"solo": "flauta"})
        for formacion in FORMACIONES:
            _, partitura = self.tocar(1, formacion=formacion, estilo=estilo, orquesta=orquesta)
            self.assertIn("flauta", {e.instrumento for e in partitura})


if __name__ == "__main__":
    unittest.main()
