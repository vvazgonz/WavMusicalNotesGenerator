"""Las voces con letra: suenan como la referencia elegida de oído y no cambian la partitura."""

import random
import unittest
from collections import Counter
from dataclasses import replace

import numpy as np

from musica.archivos import cargar_estilo, estilos_incluidos
from musica.mezcla import SAMPLERATE, mezclar_estereo
from musica.partitura import Evento
from musica.pieza import componer_pieza
from musica.plan import planificar
from musica.voces import (
    REGISTROS, SILABAS, TIPOS, Canto, Nota, cantar, elegir_silabas, ordenar, separar_frases,
    situar,
)
from tests.referencias import huella_de_notas

BANDAS = [80, 250, 500, 1000, 2000, 3500]  # Hz
# Nivel de cada banda, en dB, con la síntesis que eligió el usuario; octava y esos niveles.
REFERENCIA = {"soprano": (0, [-42.6, -7.0, -1.7, -9.2, -24.3]),
              "mujer": (-1, [-8.9, -5.3, -3.8, -8.0, -23.8]),
              "hombre": (-1, [-10.7, -3.9, -3.4, -14.0, -23.3]),
              "bajo": (-2, [-7.0, -4.0, -4.2, -16.8, -24.4])}
ESCALA = (440, 494, 587, 440, 392, 523, 659, 440)
CANTANTES = {"rock": {"voz_mujer_doble", "voz_hombre_doble"},
             "blues-rock": {"voz_mujer", "voz_bajo"},
             "hard-rock": {"voz_mujer_doble", "voz_hombre_doble"},
             "grunge": {"voz_mujer_doble", "voz_hombre_doble"},
             "punk": {"voz_mujer_doble", "voz_hombre_doble"},
             "metal": {"voz_soprano_doble", "voz_hombre_doble"},
             "balada-rock": {"voz_mujer", "voz_hombre"},
             "blues": {"voz_bajo", "voz_mujer"},
             "jazz-funk": {"voz_mujer", "voz_hombre", "voz_mujer_doble", "voz_hombre_doble"},
             "mezcla1": {"voz_mujer_doble", "voz_hombre_doble"},
             "reggae": {"voz_mujer", "voz_hombre"},
             "bossa-nova": {"voz_mujer"}}
MUESTRA = ["rock", "blues-rock", "metal", "reggae"]  # para lo que hay que sintetizar o repetir


def frase(octavas=0):
    return [Nota(inicio := 0.1 + 0.75 * i + 0.5 * (i > 4), inicio + 0.7, f * 2.0 ** octavas, 0.8)
            for i, f in enumerate(ESCALA)]


class Voces(unittest.TestCase):
    def tocar(self, estilo, semilla, cancion=True, **voces):
        musica, orquesta = cargar_estilo(estilo)
        rng = random.Random(semilla)
        plan = planificar(rng, musica, None, cancion)
        return componer_pieza(rng, plan, orquesta, **voces), orquesta

    def letras(self, partitura):
        return [e.letra for e in partitura if e.instrumento in ("voz", "voz_doblada")]

    def test_suenan_como_la_referencia(self):
        for tipo, (octavas, niveles) in REFERENCIA.items():
            with self.subTest(tipo=tipo):
                notas, azar = frase(octavas), np.random.default_rng(7)
                texto = elegir_silabas(notas, SILABAS, azar)
                pista = cantar(notas, texto, azar, tipo, *TIPOS[tipo], SAMPLERATE)
                potencia = np.abs(np.fft.rfft(pista)) ** 2
                f = np.fft.rfftfreq(len(pista), 1 / SAMPLERATE)
                for grave, agudo, nivel in zip(BANDAS, BANDAS[1:], niveles):
                    suma = potencia[(f >= grave) & (f < agudo)].sum() / potencia.sum()
                    self.assertAlmostEqual(10 * np.log10(suma), nivel, delta=0.3)
                for nota in notas:  # ya pasada la entrada, afinada salvo la deriva y el vibrato
                    tramo = pista[int((nota.inicio + 0.3) * SAMPLERATE):][:13230]
                    espectro = np.abs(np.fft.rfft(tramo * np.hanning(13230), 2 ** 19))
                    tonos = np.fft.rfftfreq(2 ** 19, 1 / SAMPLERATE)
                    cerca = abs(np.log2(np.maximum(tonos, 1) / nota.frecuencia)) < 1 / 12
                    tono = tonos[cerca][espectro[cerca].argmax()]
                    self.assertLess(abs(1200 * np.log2(tono / nota.frecuencia)), 25)

    def test_quien_canta(self):
        for estilo in estilos_incluidos():
            musica = cargar_estilo(estilo)[0]
            elegibles = {*musica.cantantes, *(voz for arreglo in musica.arreglos
                                              for voz in arreglo.cantantes or ())}
            self.assertEqual(elegibles, CANTANTES.get(estilo, set()))
        for estilo, voces in CANTANTES.items():
            salen = Counter()
            for semilla in range(30):
                cancion = self.letras(self.tocar(estilo, semilla)[0])
                if not cancion:  # hay formaciones sin voz
                    continue
                self.assertEqual(cancion, self.letras(self.tocar(estilo, semilla)[0]))
                corta = self.letras(self.tocar(estilo, semilla, False)[0])
                self.assertEqual({e.cantante for e in cancion}, {e.cantante for e in corta})
                self.assertEqual(len({e.cantante for e in cancion}), 1)
                salen[cancion[0].cantante] += 1
            self.assertEqual(set(salen), voces)
            self.assertGreater(min(salen.values()), 0 if len(voces) > 2 else 5)

    def test_en_jazz_funk_se_dobla_con_la_flauta(self):
        estilo, _ = cargar_estilo("jazz-funk")
        for semilla in range(20):
            letras = self.letras(self.tocar("jazz-funk", semilla)[0])
            arreglo = planificar(random.Random(semilla), estilo).arreglo.nombre
            for letra in letras:
                self.assertEqual(letra.cantante.endswith("_doble"), arreglo == "flauta")

    def test_sola_canta_lo_mismo(self):
        for estilo in MUESTRA:
            entera, orquesta = self.tocar(estilo, 42, False)
            sola, _ = self.tocar(estilo, 42, False, voces=("melodia",))
            pistas = [mezclar_estereo([e for e in partitura if e.instrumento == "voz"],
                                      orquesta.instrumentos) for partitura in (entera, sola)]
            self.assertEqual(self.letras(entera), self.letras(sola))
            np.testing.assert_array_equal(*pistas)

    def test_la_partitura_no_cambia(self):
        for estilo in MUESTRA:
            musica, orquesta = cargar_estilo(estilo)
            huellas = set()
            for elegibles in ([], musica.cantantes):
                rng = random.Random(3)
                plan = planificar(rng, replace(musica, cantantes=elegibles), None, True)
                partitura = componer_pieza(rng, plan, orquesta)
                self.assertEqual(any(self.letras(partitura)), bool(elegibles))
                huellas.add(huella_de_notas(partitura))
            self.assertEqual(len(huellas), 1)

    def test_las_frases_bajan_enteras(self):
        for semilla in range(20):
            eventos = [e for e in self.tocar("rock", semilla)[0] if e.instrumento == "voz"]
            notas = ordenar(eventos)
            for tipo, (_, techo) in REGISTROS.items():
                situadas = situar(notas, tipo)
                octavas = [round(np.log2(b.frecuencia / a.frecuencia))
                           for a, b in zip(notas, situadas)]
                self.assertLessEqual(max(n.frecuencia for n in situadas), techo)
                bajas, i = 0, 0
                frases = separar_frases(notas)
                for parte in frases:
                    self.assertEqual(len(set(octavas[i:i + len(parte)])), 1)
                    bajas += octavas[i] < max(octavas)
                    i += len(parte)
                self.assertLessEqual(bajas, len(frases) / 4)

    def test_casos_dificiles(self):
        """Una nota sola, muy breves, a la vez o solapadas: no debe fallar ni dar silencio."""
        casos = {"una": [(0, 0.001)], "acorde": [(0.5, 1), (0.5, 1), (0.51, 1)],
                 "solapadas": [(0, 2), (0.5, 2), (0.9, 0.1)], "breves": [(i / 20, 0.02)
                                                                        for i in range(30)]}
        for nombre, tiempos in casos.items():
            for doble in (False, True):
                with self.subTest(caso=nombre, doble=doble):
                    eventos = [Evento(a, d, 300 + 40 * i, 0.8, "v")
                               for i, (a, d) in enumerate(tiempos)]
                    pista = Canto("mujer", 0.03, 1, doble).interpretar(eventos, SAMPLERATE)
                    self.assertEqual(pista.shape[1], 2)
                    self.assertTrue(np.isfinite(pista).all() and np.abs(pista).max() > 0.01)

    def test_como_solista_en_otro_estilo(self):
        musica, orquesta = cargar_estilo("pop", "voz_soprano")
        rng = random.Random(1)
        partitura = componer_pieza(rng, planificar(rng, musica), orquesta)
        letras = {e.letra.cantante for e in partitura if e.letra}
        self.assertEqual(letras, {"voz_soprano"})


if __name__ == "__main__":
    unittest.main()
