"""Las notas estiradas y el vibrato lento de las guitarras de blues-rock."""

import random
import unittest
from dataclasses import replace

import numpy as np

from musica.archivos import cargar_estilo, estilos_incluidos
from musica.gestos import FINAL, LARGA, Gesto
from musica.mezcla import SAMPLERATE, mezclar
from musica.partitura import Evento, interpretar
from musica.pieza import componer_pieza
from musica.plan import planificar

GUITARRAS = ("guitarra_solista", "guitarra_respuesta")


def tono(pista, desde, hasta, cerca):
    """Frecuencia más fuerte de un tramo, a menos de tres semitonos de la dada."""
    tramo = pista[int(desde * SAMPLERATE):int(hasta * SAMPLERATE)]
    espectro = np.abs(np.fft.rfft(tramo * np.hanning(len(tramo)), 8 * SAMPLERATE))
    bajo, alto = int(8 * cerca * 2 ** (-3 / 12)), int(8 * cerca * 2 ** (3 / 12))
    return (bajo + np.argmax(espectro[bajo:alto])) / 8


class Gestos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("blues-rock")
        cls.estilo = replace(cls.estilo, arreglos=cls.estilo.arreglos[:1])  # la de guitarra
        cls.instrumentos = cls.orquesta.instrumentos

    def partituras(self):
        for semilla in range(8):
            rng = random.Random(semilla)
            plan = planificar(rng, self.estilo, None, True)
            partitura = componer_pieza(rng, plan, self.orquesta)
            for nombre in GUITARRAS:
                with self.subTest(semilla=semilla, instrumento=nombre):
                    yield sorted((e for e in partitura if e.instrumento == nombre),
                                 key=lambda e: e.inicio)

    def test_solo_en_las_guitarras_de_blues(self):
        for estilo in estilos_incluidos():
            instrumentos = cargar_estilo(estilo)[1].instrumentos
            con = {nombre for nombre, i in instrumentos.items() if i.estira_cada}
            suyas = {"blues-rock": {*GUITARRAS, "guitarra_tema"},
                     "blues": {"guitarra_blues", "guitarra_solista",
                               "acustica_solista"}}
            self.assertEqual(con, suyas.get(estilo, set()))

    def test_pocas_y_solo_donde_toca(self):
        faltan = 0
        for notas in self.partituras():
            tocadas = interpretar(notas, self.instrumentos)
            self.assertEqual(tocadas, interpretar(notas, self.instrumentos))
            estiradas = [e for e in tocadas if e.gesto]
            self.assertTrue(estiradas)
            self.assertLessEqual(len(estiradas), len(notas) / 5 + 1)
            finales = [e.inicio + e.duracion for e in notas]
            for nota in estiradas:
                fin = nota.inicio + nota.duracion
                despues = [e.inicio for e in notas if e.inicio > fin - 0.05]
                es_final = not despues or min(despues) - fin >= FINAL - 0.01
                desde_blue = nota.gesto.espera > 0.05  # aguanta la nota de blues antes de subir
                self.assertTrue(nota.blue or desde_blue or nota.duracion >= LARGA or es_final)
                self.assertTrue(any(abs(fin - otro) < 0.2 for otro in finales))
                self.assertIn(nota.gesto.semitonos, (1, 2))
                self.assertTrue(0.08 <= nota.gesto.subida <= 0.2)
                self.assertLess(nota.gesto.fin, nota.duracion)
                if nota.gesto.falta:
                    faltan += 1
                    self.assertTrue(nota.blue)
        self.assertTrue(faltan)

    def test_la_curva_es_suave_y_llega(self):
        t = np.linspace(0, 0.5, 5001)
        curva = Gesto(2, 0.1, 0.2).curva(t)
        self.assertEqual((curva[0], curva[-1]), (-2, 0))
        self.assertTrue((np.diff(curva) >= 0).all())
        pendiente = np.diff(curva) / np.diff(t)
        self.assertLess(np.abs(np.diff(pendiente)).max(), 0.1)  # sin esquinas
        self.assertAlmostEqual(Gesto(1, 0, 0.1, 0.3).curva(t)[-1], -0.3)

    def test_el_tono_sube_hasta_la_nota(self):
        limpia = replace(self.instrumentos["guitarra_solista"], estira_cada=0)
        for falta in (0, 0.35):
            nota = Evento(0, 1.2, 440, 0.8, "g", gesto=Gesto(2, 0.2, 0.1, falta))
            pista = mezclar([nota], {"g": limpia})
            antes, despues = tono(pista, 0.03, 0.2, 440), tono(pista, 0.35, 0.65, 440)
            self.assertAlmostEqual(12 * np.log2(antes / 440), -2, delta=0.1)
            self.assertAlmostEqual(12 * np.log2(despues / 440), -falta, delta=0.1)

    def test_sin_cuerda_no_se_estira(self):
        piano = replace(cargar_estilo("pop")[1].instrumentos["piano"], estira_cada=1)
        notas = [Evento(i, 0.9, 440, 0.8, "piano") for i in range(5)]
        self.assertFalse(any(e.gesto for e in interpretar(notas, {"piano": piano})))


if __name__ == "__main__":
    unittest.main()
