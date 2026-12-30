"""El coro a cuatro voces de rock y blues-rock: qué canta, dónde y que no mueve lo demás."""

import math
import random
import unittest
from dataclasses import replace

import numpy as np

from musica.archivos import cargar_estilo, estilos_incluidos
from musica.coro import AMPLITUD, canta_en, es_a_cuatro
from musica.mezcla import SAMPLERATE, mezclar_estereo
from musica.pieza import componer_pieza
from musica.plan import planificar
from musica.voces import (
    APARTE, CUERDAS, REALCE, curva_de_destacar, devolver_esperas, quitar_esperas,
)

CORO = "coro_a_cuatro"
ESTILOS = ("rock", "blues-rock")


def tocar(nombre, semilla, cancion=True, sin_coro=False, **voces):
    estilo, orquesta = cargar_estilo(nombre)
    if sin_coro:
        orquesta = replace(orquesta, voces={v: n for v, n in orquesta.voces.items()
                                            if v != "coro"})
    rng = random.Random(semilla)
    plan = planificar(rng, estilo, None, cancion)
    return plan, componer_pieza(rng, plan, orquesta, **voces), orquesta


class CoroACuatro(unittest.TestCase):
    def canciones(self):
        for nombre in ESTILOS:
            for semilla in range(12):
                plan, partitura, _ = tocar(nombre, semilla)
                coro = [e for e in partitura if e.instrumento == CORO]
                if coro:
                    with self.subTest(estilo=nombre, semilla=semilla):
                        yield plan, coro

    def test_solo_en_rock_y_blues_rock(self):
        con = [n for n in estilos_incluidos() if es_a_cuatro(cargar_estilo(n)[1])]
        self.assertEqual(sorted(con), sorted(ESTILOS))

    def test_el_trio_y_las_piezas_cortas_no_llevan(self):
        trios = 0
        for semilla in range(20):
            plan, partitura, _ = tocar("blues-rock", semilla)
            lleva = any(e.instrumento == CORO for e in partitura)
            self.assertEqual(lleva, plan.arreglo.nombre != "trio")
            trios += not lleva
        self.assertTrue(trios)
        for nombre in ESTILOS:
            self.assertFalse(any(e.instrumento == CORO for e in tocar(nombre, 1, False)[1]))

    def test_solo_en_la_b_el_climax_y_el_final(self):
        for plan, coro in self.canciones():
            secciones = {plan.seccion_de(e) for e in coro}
            self.assertEqual(secciones, {s for s in range(len(plan.forma) + 1)
                                         if canta_en(plan, s)})
            for seccion in secciones:
                if plan.nombre_seccion(seccion) == "A":
                    self.assertGreaterEqual(seccion, plan.ultima_a())
                else:
                    self.assertIn(plan.nombre_seccion(seccion), ("B", "final", ""))

    def test_reparto_y_registro(self):
        for plan, coro in self.canciones():
            compases = {}
            for e in coro:
                compases.setdefault(plan.compas_de(e), {})[e.voz] = e
            for compas, notas in compases.items():
                self.assertEqual(set(notas), set(CUERDAS))
                sube = 2 ** (plan.subida / 12) if compas // 4 >= plan.ultima_a() else 1
                acorde, grados = plan.acordes[compas], {}
                for cuerda, nota in notas.items():
                    f = nota.frecuencia / sube
                    grave = CUERDAS[cuerda][0]
                    self.assertTrue(0.99 * grave <= f <= 1.01 * AMPLITUD * grave)
                    grados[cuerda] = [g for g in (0, 2, 4) if abs((12 * math.log2(
                        f / plan.frecuencia(acorde + g, compas)) + 0.1) % 12 - 0.1) < 0.01]
                self.assertEqual((grados["bajo"], grados["mujer"]), ([0], [2]))
                self.assertEqual(sorted(grados["soprano"] + grados["hombre"]), [0, 4])
                alturas = [notas[c].frecuencia for c in ("soprano", "mujer", "hombre", "bajo")]
                self.assertEqual(alturas, sorted(alturas, reverse=True))

    def test_se_mueve_poco(self):
        saltos = []
        for plan, coro in self.canciones():
            for cuerda in ("soprano", "hombre"):
                notas = [e.frecuencia for e in coro if e.voz == cuerda]
                saltos += [abs(12 * math.log2(b / a)) for a, b in zip(notas, notas[1:])]
        self.assertLess(np.mean(saltos), 2.5)

    def test_no_mueve_lo_demas(self):
        """Las demás notas son las de siempre, salvo el coro celestial al que sustituye."""
        for nombre in ESTILOS:
            for semilla in range(8):
                con, sin = (tocar(nombre, semilla, sin_coro=s)[1] for s in (False, True))
                self.assertEqual([e for e in con if e.instrumento != CORO],
                                 [e for e in sin if e.instrumento != "coro"])

    def test_solo_o_acompanado_canta_lo_mismo(self):
        _, entera, orquesta = tocar("rock", 6)
        _, suelto, _ = tocar("rock", 6, voces=("coro",))
        entera = [e for e in entera if e.instrumento == CORO][:16]
        suelto = [e for e in suelto if e.instrumento == CORO][:16]
        self.assertEqual([e.letra for e in entera], [e.letra for e in suelto])
        pistas = [mezclar_estereo(p, orquesta.instrumentos) for p in (entera, suelto)]
        np.testing.assert_array_equal(*pistas)

    def test_en_la_b_destaca_y_las_guitarras_se_apartan(self):
        plan, partitura, orquesta = tocar("rock", 6)
        coro = [e for e in partitura if e.instrumento == CORO]
        self.assertEqual({plan.nombre_seccion(plan.seccion_de(e)) for e in coro
                          if e.letra.destaca}, {"B"})
        muestras = int(100 * SAMPLERATE)
        for decibelios in (REALCE, APARTE):
            curva = 20 * np.log10(curva_de_destacar(coro, muestras, decibelios, SAMPLERATE))
            for e in coro:
                medio = curva[int((e.inicio + e.duracion / 2) * SAMPLERATE)]
                self.assertAlmostEqual(medio, decibelios * e.letra.destaca, delta=0.1)
            self.assertLess(np.abs(np.diff(curva)).max(), 0.01)  # sin saltos de volumen

    def test_saltar_los_silencios_no_mueve_nada(self):
        _, partitura, _ = tocar("rock", 42)
        coro = [e for e in partitura if e.instrumento == CORO]
        juntos, tramos = quitar_esperas(coro)
        self.assertGreater(len(tramos), 1)
        fs = 1000
        marcas = np.zeros((int((juntos[-1].inicio + 5) * fs), 1))
        for e in juntos:
            marcas[round(e.inicio * fs)] = 1
        lejos = np.flatnonzero(devolver_esperas(marcas, tramos, fs)[:, 0]) / fs
        esperadas = sorted({e.inicio for e in coro})
        self.assertEqual(len(lejos), len(esperadas))
        np.testing.assert_allclose(lejos, esperadas, atol=0.003)


if __name__ == "__main__":
    unittest.main()
