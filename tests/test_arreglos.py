"""Los arreglos de rock cambian cómo se toca la canción, no la canción."""

import math
import random
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path

from interfaz import editor
from musica.archivos import cargar_estilo, estilos_incluidos
from musica.arreglos import elegir_novedad
from musica.pieza import componer_pieza
from musica.plan import planificar

TEMA = ("voz", "guitarra_solista", "guitarra_melodia")


class Arreglos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("rock")
        cls.nombres = [arreglo.nombre for arreglo in cls.estilo.arreglos]

    def tocar(self, semilla, arreglo=None, cancion=True, forma=None, orquesta=None, **voces):
        """Con el arreglo que le toca, con otro por su nombre o, con "", sin ninguno."""
        elegidos = self.estilo.arreglos if arreglo is None else [
            a for a in self.estilo.arreglos if a.nombre == arreglo]
        rng = random.Random(semilla)
        plan = planificar(rng, replace(self.estilo, arreglos=elegidos), None, cancion, None, None,
                          forma)
        return plan, componer_pieza(rng, plan, orquesta or self.orquesta, **voces)

    def en_la_a(self, plan, partitura, vez):
        """Lo que suena en los tres primeros compases de una A; el último lleva el redoble."""
        seccion = [i for i, nombre in enumerate(plan.forma) if nombre == "A"][vez]
        return [e for e in partitura
                if 16 * seccion <= e.inicio * plan.tempo / 60 + 0.06 < 16 * seccion + 12]

    def test_solo_en_las_canciones_de_rock(self):
        # Los otros se prueban en test_formaciones.py y test_ritmos.py.
        self.assertEqual([n for n in estilos_incluidos() if cargar_estilo(n)[0].arreglos],
                         ["blues", "blues-rock", "bossa-nova", "cumbia", "cumbia-percusion",
                          "jazz-funk", "reggae", "rock", "salsa"])
        self.assertEqual(self.tocar(5, cancion=False)[1], self.tocar(5, "", False)[1])

    def test_la_semilla_elige_y_repite(self):
        vistos = Counter()
        for semilla in range(60):
            planes = [planificar(random.Random(semilla), self.estilo, None, True)
                      for _ in range(2)]
            self.assertEqual(planes[0].arreglo, planes[1].arreglo)
            vistos[planes[0].arreglo.nombre] += 1
        self.assertEqual(set(vistos), set(self.nombres))
        self.assertGreater(min(vistos.values()), 5)

    def test_no_cambia_plan_ni_tema(self):
        def tema(plan, partitura):
            """Semicorchea y nota, sin la octava, que depende del instrumento."""
            return {(round(e.inicio * plan.tempo / 15),
                     round(12 * math.log2(e.frecuencia / 440)) % 12)
                    for e in partitura if e.instrumento in TEMA}

        for semilla in range(4):
            for forma in (1, 2, 3):
                sin, notas = self.tocar(semilla, "", forma=forma)
                for nombre in self.nombres:
                    with self.subTest(semilla=semilla, forma=forma, arreglo=nombre):
                        con, partitura = self.tocar(semilla, nombre, forma=forma)
                        self.assertEqual(con.arreglo.nombre, nombre)
                        for campo in ("tonica", "modo", "tempo", "acordes", "forma", "intro"):
                            self.assertEqual(getattr(con, campo), getattr(sin, campo))
                        self.assertEqual(tema(con, partitura), tema(sin, notas))

    def test_las_a_crecen(self):
        for semilla in range(8):
            for nombre in self.nombres:
                with self.subTest(semilla=semilla, arreglo=nombre):
                    plan, partitura = self.tocar(semilla, nombre)
                    primera, segunda, ultima = (
                        self.en_la_a(plan, partitura, vez) for vez in (0, 1, -1))
                    self.assertLess(len(primera), len(segunda))
                    instrumentos = [{e.instrumento for e in parte} - {"plato"}
                                    for parte in (primera, segunda, ultima)]
                    self.assertLess(instrumentos[0], instrumentos[1])
                    self.assertTrue(instrumentos[2] - instrumentos[1])

    def test_con_una_sola_a_no_se_aligera(self):
        rng = random.Random(5)
        estilo = replace(self.estilo, formas=[["intro", "A", "final"]],
                         arreglos=self.estilo.arreglos[:1])
        plan = planificar(rng, estilo, None, True)
        guitarras = {e.instrumento for e in self.en_la_a(
            plan, componer_pieza(rng, plan, self.orquesta), 0)}
        self.assertLess({"guitarra_izquierda", "guitarra_derecha"}, guitarras)

    def test_se_distinguen(self):
        """En la segunda A, cada arreglo tiene su propio ritmo de guitarra y batería."""
        huellas = {}
        for nombre in self.nombres:
            plan, partitura = self.tocar(42, nombre)
            huellas[nombre] = frozenset(
                (e.voz or e.instrumento, round(e.inicio * plan.tempo / 30) % 8)
                for e in self.en_la_a(plan, partitura, 1))
        for uno in self.nombres:
            for otro in self.nombres:
                if uno < otro:
                    comunes = huellas[uno] & huellas[otro]
                    self.assertLess(len(comunes), 0.75 * len(huellas[uno] | huellas[otro]))

    def test_voces_aisladas_y_solista(self):
        for nombre in self.nombres:
            completa = Counter(self.tocar(42, nombre)[1])
            for voz in ("melodia", "acordes", "bajo", "bateria"):
                sola = Counter(self.tocar(42, nombre, voces=[voz])[1])
                self.assertTrue(sola)
                self.assertFalse(sola - completa)
        estilo, orquesta = cargar_estilo("rock", solista="flauta")
        for arreglo in estilo.arreglos:
            self.assertFalse({"melodia", "contraste", "solo"} & {*arreglo.voces})
        self.assertEqual(orquesta.voces["melodia"], ["flauta"])

    def test_coro_que_ya_suena_no_es_novedad(self):
        orquesta = cargar_estilo("rock", coro=True)[1]
        for semilla in range(20):
            plan = planificar(random.Random(semilla), self.estilo, None, True)
            self.assertNotEqual(elegir_novedad(plan, orquesta), "coro")

    def test_lo_propio_manda_sobre_los_arreglos(self):
        """Lo que se cambia en el editor o en un estilo derivado se oye con cualquier arreglo."""
        estilo, _ = editor.cargar_modificado("rock", {
            "voces": {"melodia": ["flauta"]}, "ritmos": {"caja": [[0, 2]]}})
        self.assertEqual([a.nombre for a in estilo.arreglos], self.nombres)
        for arreglo in estilo.arreglos:
            self.assertNotIn("melodia", arreglo.voces)
            self.assertNotIn("caja", arreglo.patrones)
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "mio.toml"
            ruta.write_text('base = "rock"\n[voces]\nacordes = "piano"\n', encoding="utf-8")
            for arreglo in cargar_estilo(str(ruta))[0].arreglos:
                self.assertNotIn("acordes", arreglo.voces | arreglo.voces_fuertes)


if __name__ == "__main__":
    unittest.main()
