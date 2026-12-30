"""Las formaciones de cada estilo: quién toca cada canción, sin cambiar lo que se compone."""

import random
import unittest
from collections import Counter
from dataclasses import replace

from musica.archivos import CARPETA_ESTILOS, cargar_estilo, completar, montar_estilo
from musica.pieza import componer_pieza
from musica.plan import planificar


class Blues(unittest.TestCase):
    nombre = "blues"
    formaciones = {
        "armonica": {"voz", "armonica", "guitarra_blues", "piano", "contrabajo", "caja"},
        "guitarra": {"voz", "guitarra_solista", "guitarra_blues", "organo", "bajo_electrico",
                     "caja"},
        "piano": {"voz", "piano_bar_solista", "piano_bar_octava", "guitarra_blues", "piano_bar",
                  "contrabajo", "caja"},
        "acustica": {"voz", "acustica_solista", "armonica_respuesta", "acustica", "contrabajo",
                     "escobilla"},
        "saxofon": {"saxofon", "guitarra_solista", "piano_respuesta", "rhodes", "bajo_electrico",
                    "caja"},
    }
    comunes = {"bombo", "platillo", "plato"}

    def propio(self, **tablas):
        """Un estilo que hereda de este."""
        return montar_estilo(completar({"base": self.nombre} | tablas, CARPETA_ESTILOS))

    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo(cls.nombre)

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
        self.assertEqual(set(salen), set(self.formaciones))
        self.assertGreater(min(salen.values()), 20)

    def test_tocan_los_suyos(self):
        for formacion, suyos in self.formaciones.items():
            for semilla in range(3):
                with self.subTest(formacion=formacion, semilla=semilla):
                    _, partitura = self.tocar(semilla, formacion=formacion)
                    self.assertEqual({e.instrumento for e in partitura}, suyos | self.comunes)

    def test_no_cambian_la_melodia(self):
        """El mismo número de notas, a la vez y con la misma altura, salvo la octava."""
        def melodia(semilla, formacion):
            plan, partitura = self.tocar(semilla, formacion=formacion)
            voces = self.orquesta.voces | plan.arreglo.voces
            tocan = {voces[voz][0] for voz in ("melodia", "contraste", "solo") if voz in voces}
            return sorted((e.inicio, e.frecuencia) for e in partitura if e.instrumento in tocan)

        for semilla in range(3):
            original = melodia(semilla, self.estilo.arreglos[0].nombre)
            for formacion in self.formaciones:
                otra = melodia(semilla, formacion)
                self.assertEqual(len(otra), len(original))
                for (antes, nota), (despues, suya) in zip(original, otra):
                    self.assertAlmostEqual(antes, despues, delta=0.15)
                    razon = suya / nota
                    self.assertTrue(any(abs(razon - 2 ** n) < 0.01 for n in (-1, 0, 1)), razon)

    def test_la_primera_es_la_de_antes(self):
        """Suena como sin formaciones, también la primera A: solo cambian quién toca."""
        sin = replace(self.estilo, arreglos=[])
        for semilla in range(3):
            for cancion in (False, True):
                _, partitura = self.tocar(semilla, cancion, self.estilo.arreglos[0].nombre)
                self.assertEqual(partitura, self.tocar(semilla, cancion, estilo=sin)[1])

    def test_un_estilo_derivado_puede_quedarse_con_una(self):
        estilo, orquesta = self.propio(cancion={"arreglos": [list(self.formaciones)[1]]})
        for semilla in range(3):
            plan, _ = self.tocar(semilla, estilo=estilo, orquesta=orquesta)
            self.assertEqual(plan.arreglo.nombre, list(self.formaciones)[1])

    def test_lo_que_elige_un_estilo_derivado_manda(self):
        estilo, orquesta = self.propio(voces={"solo": "campana"})
        for formacion in self.formaciones:
            _, partitura = self.tocar(1, formacion=formacion, estilo=estilo, orquesta=orquesta)
            self.assertIn("campana", {e.instrumento for e in partitura})


class BluesRock(Blues):
    nombre = "blues-rock"
    formaciones = {
        "guitarra": {"voz", "guitarra_solista", "guitarra_respuesta", "guitarra_izquierda",
                     "organo", "coro_a_cuatro"},
        "organo": {"voz", "organo_solista", "guitarra_respuesta", "guitarra_izquierda",
                   "guitarra_derecha", "coro_a_cuatro"},
        "piano": {"voz", "piano_bar_solista", "piano_bar_octava", "guitarra_respuesta",
                  "guitarra_izquierda", "piano_bar", "coro_a_cuatro"},
        "trio": {"guitarra_tema", "guitarra_solista", "guitarra_respuesta", "guitarra_izquierda"},
    }
    comunes = {"bajo_electrico", "bombo", "caja", "platillo", "plato"}


class JazzFunk(Blues):
    nombre = "jazz-funk"
    formaciones = {
        "saxofon": {"voz", "saxofon", "rhodes"},
        "trompeta": {"trompeta", "saxofon", "clavinete"},
        "flauta": {"flauta_travesera", "voz_doblada", "rhodes"},
        "rhodes": {"voz", "rhodes_solista", "guitarra_funk"},
    }
    comunes = {"bajo_electrico", "bombo", "caja_seca", "platillo", "coro"}


if __name__ == "__main__":
    unittest.main()
