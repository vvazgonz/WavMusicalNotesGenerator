"""La misma semilla debe dar siempre la misma pieza."""

import unittest

from musica.archivos import estilos_disponibles

from . import referencias

MARGEN = 0.1  # dB
AVISO = ("Si el cambio es a propósito, avisa de que altera semillas guardadas y ejecuta: "
         "python -m tests.referencias {}")


class Semillas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guardadas = referencias.leer()
        cls.estilos = [nombre for nombre in estilos_disponibles() if nombre in cls.guardadas]

    def test_hay_referencia_de_cada_estilo(self):
        self.assertEqual(sorted(self.guardadas), estilos_disponibles(),
                         "actualízalas con: python -m tests.referencias")

    def test_mismas_notas(self):
        for nombre in self.estilos:
            with self.subTest(estilo=nombre):
                self.assertEqual(referencias.notas_de(nombre), self.guardadas[nombre]["notas"],
                                 AVISO.format(nombre))

    def test_mismo_sonido(self):
        for nombre, audio in referencias.en_paralelo(referencias.audio_de, self.estilos).items():
            with self.subTest(estilo=nombre):
                antes = self.guardadas[nombre]["audio"]
                diferencia = max(abs(a - b) for a, b in zip(audio, antes, strict=True))
                self.assertLessEqual(diferencia, MARGEN, AVISO.format(nombre))
