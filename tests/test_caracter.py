"""El carácter de los instrumentos: cambia el color según la semilla, no las notas ni el volumen."""

import random
import unittest
from collections import Counter
from dataclasses import replace

import numpy as np

from musica.archivos import CARPETA_ESTILOS, cargar_estilo, completar, montar_estilo
from musica.caracter import CARACTERES, posibles_de
from musica.mezcla import SAMPLERATE, mezclar_estereo
from musica.pieza import componer_pieza
from musica.plan import planificar


def tocar(estilo, orquesta, semilla, cancion=False, **voces):
    rng = random.Random(semilla)
    return componer_pieza(rng, planificar(rng, estilo, None, cancion), orquesta, **voces)


def caracteres(partitura):
    return {e.instrumento: e.caracter for e in partitura}


class Caracter(unittest.TestCase):
    def test_no_cambia_la_partitura(self):
        for nombre in ("rock", "salsa", "electro-jazz"):
            estilo, orquesta = cargar_estilo(nombre)
            for semilla in range(5):
                con = tocar(estilo, orquesta, semilla, True)
                sin = tocar(replace(estilo, caracter=False), orquesta, semilla, True)
                self.assertEqual(con, sin)
                self.assertFalse(any(caracteres(sin).values()))

    def test_salen_todos(self):
        salen = Counter()
        estilo, orquesta = cargar_estilo("rock")
        for semilla in range(60):
            salen[caracteres(tocar(estilo, orquesta, semilla))["guitarra_solista"]] += 1
        self.assertEqual(set(salen), {"", *CARACTERES})
        self.assertGreater(min(salen.values()), 5)

    def test_la_corta_suelta_y_entera_coinciden(self):
        estilo, orquesta = cargar_estilo("jazz-funk")
        for semilla in range(10):
            corta, entera, sola = (caracteres(partitura) for partitura in (
                tocar(estilo, orquesta, semilla), tocar(estilo, orquesta, semilla, True),
                tocar(estilo, orquesta, semilla, voces=("melodia",))))
            for otra in (entera, sola):
                for nombre in corta.keys() & otra.keys():
                    self.assertEqual(corta[nombre], otra[nombre])

    def test_las_guitarras_cambian_juntas(self):
        estilo, orquesta = cargar_estilo("metal")
        for semilla in range(20):
            suyos = caracteres(tocar(estilo, orquesta, semilla))
            self.assertEqual(len({suyos[n] for n in suyos if n.startswith("guitarra")}), 1)

    def test_solo_los_que_admite(self):
        for nombre in ("rock", "blues", "bossa-nova", "electro-funk"):
            estilo, orquesta = cargar_estilo(nombre)
            for semilla in range(20):
                for instrumento, suyo in caracteres(tocar(estilo, orquesta, semilla, True)).items():
                    if suyo:
                        self.assertIn(suyo, posibles_de(orquesta.instrumentos[instrumento]))
                    if instrumento == "coro_a_cuatro" or (nombre, instrumento) == (
                            "electro-funk", "voz"):
                        self.assertEqual(suyo, "")

    def test_se_nota_sin_agudos_chillones(self):
        for nombre, elegidos in {"metal": ("guitarra_izquierda", "guitarra_solista"),
                                 "blues": ("saxofon", "rhodes", "bajo_electrico"),
                                 "salsa": ("trompeta", "cencerro")}.items():
            estilo, orquesta = cargar_estilo(nombre)
            partitura = next(p for p in (tocar(estilo, orquesta, s) for s in range(30))
                             if set(elegidos) <= {e.instrumento for e in p})
            for instrumento in elegidos:
                notas = [e for e in partitura if e.instrumento == instrumento]

                def medir(caracter):
                    pista = mezclar_estereo([replace(e, caracter=caracter) for e in notas],
                                            orquesta.instrumentos)
                    potencia = (np.abs(np.fft.rfft(pista, axis=0)) ** 2).sum(axis=1)
                    f = np.fft.rfftfreq(len(pista), 1 / SAMPLERATE)
                    return 10 * np.log10([potencia.sum(), potencia[f > 4000].sum(),
                                          potencia[(f > 1000) & (f < 4000)].sum()])

                # Subir unos agudos que quedan muy por debajo del resto no hace que chille.
                siempre = medir("")
                for caracter in posibles_de(orquesta.instrumentos[instrumento]):
                    with self.subTest(instrumento=instrumento, caracter=caracter):
                        ahora = medir(caracter)
                        cambio = ahora - siempre
                        self.assertAlmostEqual(cambio[0], 0, delta=0.3)
                        self.assertTrue(cambio[1] < 1 or ahora[1] < ahora[0] - 50)
                        self.assertLess(abs(cambio[2]), 8)
                        if caracter == "suave":
                            self.assertLess(cambio[1], -2)
                        if caracter == "brillante":
                            self.assertGreater(cambio[2], 0.5)

    def test_se_puede_quitar(self):
        def propio(**tablas):
            return montar_estilo(completar({"base": "surf"} | tablas, CARPETA_ESTILOS))

        estilo, orquesta = propio(musica={"caracter": False})
        self.assertFalse(any(caracteres(tocar(estilo, orquesta, 42)).values()))
        estilo, orquesta = propio(instrumentos={"guitarra_surf": {"caracter": []}})
        for semilla in range(10):
            self.assertEqual(caracteres(tocar(estilo, orquesta, semilla))["guitarra_surf"], "")


if __name__ == "__main__":
    unittest.main()
