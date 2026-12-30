"""Los ritmos de los estilos latinos y del reggae: los elige la semilla y no mueven la melodía."""

import random
import unittest
from collections import Counter
from dataclasses import replace

from musica.acompanamiento import partir_patron
from musica.archivos import CARPETA_ESTILOS, cargar_estilo, completar, montar_estilo
from musica.melodia import componer_melodia
from musica.pieza import componer_pieza
from musica.plan import planificar

RITMOS = {
    "salsa": ["son", "cascara", "guaguanco", "bomba"],
    "cumbia": ["clasica", "sonidera", "chicha", "porro"],
    "cumbia-percusion": ["clasica", "sonidera", "chicha", "porro"],
    "bossa-nova": ["bossa", "clave", "samba", "cancion"],
    "reggae": ["one_drop", "steppers", "rockers", "dub"],
}


def tocar(estilo, orquesta, semilla, cancion=True):
    rng = random.Random(semilla)
    plan = planificar(rng, estilo, None, cancion)
    return plan, componer_pieza(rng, plan, orquesta)


def sin_ritmos(estilo):
    return replace(estilo, arreglos=[], formaciones=False)


class Ritmos(unittest.TestCase):
    def cada_estilo(self):
        for nombre, ritmos in RITMOS.items():
            with self.subTest(estilo=nombre):
                yield ritmos, *cargar_estilo(nombre)

    def test_salen_todos_y_la_corta_lleva_el_de_su_cancion(self):
        for ritmos, estilo, _ in self.cada_estilo():
            salen = Counter()
            for semilla in range(200):
                corta, cancion = (planificar(random.Random(semilla), estilo, None, larga)
                                  for larga in (False, True))
                self.assertEqual((corta.arreglo, corta.tempo), (cancion.arreglo, cancion.tempo))
                salen[cancion.arreglo.nombre] += 1
            self.assertEqual(set(salen), set(ritmos))
            self.assertGreater(min(salen.values()), 20)

    def test_el_primero_es_el_de_siempre(self):
        for ritmos, estilo, orquesta in self.cada_estilo():
            iguales = 0
            for semilla in range(30):
                for cancion in (False, True):
                    plan, partitura = tocar(estilo, orquesta, semilla, cancion)
                    if plan.arreglo.nombre != ritmos[0]:
                        continue
                    antes, original = tocar(sin_ritmos(estilo), orquesta, semilla, cancion)
                    self.assertEqual((plan.tempo, partitura), (antes.tempo, original))
                    iguales += 1
            self.assertTrue(iguales)

    def test_no_mueven_tonalidad_forma_ni_melodia(self):
        for _, estilo, _ in self.cada_estilo():
            for semilla in range(20):
                planes, melodias = [], []
                for este in (estilo, sin_ritmos(estilo)):
                    rng = random.Random(semilla)
                    plan = planificar(rng, este, None, True)
                    planes.append((plan.tonica, plan.modo, plan.acordes, plan.forma, plan.intro))
                    melodias.append([(round(e.inicio * plan.tempo / 60, 4), e.frecuencia)
                                     for e in componer_melodia(rng, plan)])
                self.assertEqual(*planes)
                self.assertEqual(*melodias)

    def test_cada_uno_con_su_tempo(self):
        for _, estilo, _ in self.cada_estilo():
            for semilla in range(100):
                plan = planificar(random.Random(semilla), estilo)
                lento, rapido = plan.arreglo.tempo or estilo.tempo
                self.assertTrue(lento <= plan.tempo <= rapido)

    def test_se_distinguen(self):
        """Dos ritmos de un estilo no comparten batería, percusión ni bajo."""
        for ritmos, estilo, _ in self.cada_estilo():
            ritmicas = {nombre: (estilo.bombo, estilo.bajo) if nombre == ritmos[0]
                        else (a.patrones["bombo"], a.patrones["bajo"])
                        for nombre, a in zip(ritmos, estilo.arreglos, strict=True)}
            self.assertEqual(len({repr(r) for r in ritmicas.values()}), len(ritmos))

    def test_bossa_nova_cambia_tambien_de_instrumentos(self):
        estilo, orquesta = cargar_estilo("bossa-nova")
        temas = {"bossa": "flauta_travesera", "clave": "voz", "samba": "piano_de_cola",
                 "cancion": "saxofon_suave"}
        for semilla in range(20):
            plan, partitura = tocar(estilo, orquesta, semilla, False)
            en_la_a = {e.instrumento for e in partitura if plan.seccion_de(e) == 0}
            tema = temas[plan.arreglo.nombre]
            self.assertIn(tema, en_la_a)
            self.assertFalse(en_la_a & (set(temas.values()) - {tema}))

    def test_ningun_golpe_repetido(self):
        for _, estilo, _ in self.cada_estilo():
            for arreglo in estilo.arreglos:
                for pieza, pareja in arreglo.patrones.items():
                    for patron in pareja:
                        for compas in partir_patron(patron):
                            pulsos = [g[0] if isinstance(g, (list, tuple)) else g for g in compas]
                            self.assertEqual(pulsos, sorted(set(pulsos)), (arreglo.nombre, pieza))

    def test_la_duracion_pedida_cuenta_con_el_tempo(self):
        for _, estilo, _ in self.cada_estilo():
            for semilla in range(20):
                plan = planificar(random.Random(semilla), estilo, duracion=180)
                segundos = len(plan.acordes) * 4 * 60 / plan.tempo
                self.assertAlmostEqual(segundos, 180, delta=0.51 * 16 * 60 / plan.tempo)


class Heredar(unittest.TestCase):
    def propio(self, **tablas):
        return montar_estilo(completar({"base": "cumbia-percusion"} | tablas, CARPETA_ESTILOS))[0]

    def test_el_propio_manda(self):
        """El patrón o el tempo que cambia un estilo derivado suena en todos los ritmos."""
        estilo = self.propio(patrones={"bombo": [[0, 2]]}, musica={"tempo": [70, 75]},
                             percusion={"guira": {"patrones": [[0]]}})
        for arreglo in estilo.arreglos:
            self.assertIsNone(arreglo.tempo)
            self.assertFalse({"bombo", "guira"} & set(arreglo.patrones))
        self.assertIn("conga_grave", estilo.arreglos[1].patrones)

    def test_ampliar_un_ritmo_conserva_lo_demas(self):
        estilo = self.propio(arreglos={"chicha": {"patrones": {"bombo": [[0], [0]]}}})
        chicha = next(a for a in estilo.arreglos if a.nombre == "chicha")
        self.assertEqual(chicha.patrones["bombo"], [[0], [0]])
        self.assertEqual(chicha.tempo, [100, 112])
        self.assertIn("guira", chicha.patrones)


if __name__ == "__main__":
    unittest.main()
