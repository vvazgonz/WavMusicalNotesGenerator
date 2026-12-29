"""Cada formato debe guardar lo mismo que se ha generado."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

from musica.mezcla import SAMPLERATE, a_int16, amplificar
from musica.salida import guardar, guardar_por_partes


def pista_de_prueba():
    """Tres segundos con notas distintas en cada canal."""
    t = np.arange(3 * SAMPLERATE) / SAMPLERATE
    izquierda = np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 1760 * t)
    derecha = np.sin(2 * np.pi * 330 * t) + 0.3 * np.sin(2 * np.pi * 3000 * t)
    return a_int16(np.column_stack([izquierda, derecha]) * (0.6 + 0.4 * np.sin(5 * t))[:, None])


@unittest.skipUnless(importlib.util.find_spec("soundfile"), "necesita soundfile")
class Formatos(unittest.TestCase):
    def comprobar(self, guardar_pista):
        import soundfile

        pista = pista_de_prueba()
        original = pista / 32768
        with tempfile.TemporaryDirectory() as carpeta:
            # Señal frente a error mínima, en dB; los comprimidos pierden algo.
            for formato, minimo in (("wav", 80), ("flac", 80), ("ogg", 15), ("mp3", 15)):
                with self.subTest(formato=formato):
                    ruta = Path(carpeta) / f"a.{formato}"
                    guardar_pista(str(ruta), pista)
                    leida, samplerate = soundfile.read(ruta)
                    self.assertEqual(samplerate, SAMPLERATE)
                    self.assertEqual(leida.shape, original.shape)
                    error = np.mean((leida - original) ** 2) + 1e-12
                    self.assertGreater(10 * np.log10(np.mean(original ** 2) / error), minimo)

    def test_pieza(self):
        self.comprobar(lambda ruta, pista: guardar(ruta, SAMPLERATE, pista))

    def test_album(self):
        self.comprobar(lambda ruta, pista: guardar_por_partes(
            ruta, SAMPLERATE, np.array_split(pista, 3)))


class Amplificador(unittest.TestCase):
    def test_los_bloques_no_se_notan(self):
        t = np.arange(2 ** 19 + 30000) / SAMPLERATE
        audio = amplificar(np.sin(2 * np.pi * 330 * t), 0.7, SAMPLERATE)
        self.assertEqual(len(audio), len(t))
        # Once ciclos de 330 Hz son 1470 muestras: la onda debe repetirse también en la unión.
        union = np.arange(2 ** 19 - 300, 2 ** 19 + 300)
        self.assertLess(np.abs(audio[union] - audio[union - 1470]).max(), 1e-4)
