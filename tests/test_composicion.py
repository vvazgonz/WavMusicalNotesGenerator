"""Reglas de la composición que no dependen de cómo suene."""

import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from musica.album import elegir_canciones
from musica.archivos import cargar_estilo, estilos_disponibles
from musica.pieza import componer_pieza
from musica.plan import planificar

from .referencias import componer


class Composicion(unittest.TestCase):
    def test_todos_los_modos_e_intros(self):
        for nombre in estilos_disponibles():
            estilo, orquesta = cargar_estilo(nombre)
            for modo in estilo.progresiones:
                for intro in estilo.intros:
                    with self.subTest(estilo=nombre, modo=modo, intro=intro):
                        for semilla in range(3):
                            rng = random.Random(semilla)
                            plan = planificar(rng, estilo, modo, True, None, intro)
                            partitura = componer_pieza(rng, plan, orquesta)
                            self.assertTrue(partitura)
                            self.assertTrue(all(e.inicio >= 0 and e.duracion > 0
                                                and 20 <= e.frecuencia <= 20000
                                                and 0 <= e.intensidad <= 1 for e in partitura))

    def test_una_voz_aislada_toca_lo_mismo(self):
        estilo, orquesta = cargar_estilo("salsa")

        def tocar(*voces):
            rng = random.Random(5)
            return componer_pieza(rng, planificar(rng, estilo), orquesta, *voces)

        completa = Counter(tocar())
        for voz in ("melodia", "acordes", "bajo", "bateria", "arpegio"):
            with self.subTest(voz=voz):
                sola = Counter(tocar([voz]))
                self.assertTrue(sola)
                self.assertFalse(sola - completa)

    def test_anadir_instrumentos_y_percusion_no_cambia_el_resto(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "doble.toml"
            ruta.write_text('base = "pop"\n[voces]\nmelodia = ["saxofon", "flauta"]\n'
                            'caja = ["caja", "palmada"]\n[percusion.congas]\n'
                            'instrumento = "conga"\npatrones = [[1, 3.5]]\n', encoding="utf-8")
            for cancion in (False, True):
                antes = Counter(componer("pop", 5, cancion)[1])
                ahora = Counter(componer(str(ruta), 5, cancion)[1])
                self.assertFalse(antes - ahora)
                self.assertEqual({e.instrumento for e in ahora - antes},
                                 {"flauta", "palmada", "conga"})

    def test_cancion_de_album_igual_que_suelta(self):
        estilos = [(nombre, *cargar_estilo(nombre)) for nombre in ("jazz-funk", "rock")]
        voces = ["melodia", "acordes", "bajo", "bateria", "coro", "arpegio"]
        for cancion in elegir_canciones(5, 3, estilos):
            with self.subTest(semilla=cancion.semilla):
                suelta = componer(cancion.nombre_estilo, cancion.semilla, True)[1]
                self.assertEqual(cancion.componer(voces), suelta)
