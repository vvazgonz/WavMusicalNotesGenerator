"""Las vueltas de doce compases de blues-rock."""

import random
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path

from interfaz.estudio import crear_pieza, secciones_de
from musica.acompanamiento import componer_bateria, componer_remates
from musica.archivos import cargar_estilo, estilos_incluidos
from musica.melodia import componer_melodia
from musica.pieza import componer_pieza
from musica.plan import planificar
from musica.transiciones import elegir_recursos
from musica.vueltas import LARGA, avisar_duracion

NORMAL = {"mayor": [0, 0, 0, 0, 3, 3, 0, 0, 4, 3, 0, 4],
          "menor": [0, 0, 0, 0, 3, 3, 0, 0, 5, 4, 0, 4],
          "dorico": [0, 0, 0, 0, 3, 3, 0, 0, 4, 3, 0, 4]}
BANDA = {"guitarra_izquierda", "guitarra_derecha", "organo", "piano_bar", "bajo_electrico", "bombo",
         "caja", "platillo", "plato"}


class Vueltas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("blues-rock")

    def planear(self, semilla, modo=None, cancion=True, duracion=None, forma=None, estilo=None):
        rng = random.Random(semilla)
        return rng, planificar(rng, estilo or self.estilo, modo, cancion, duracion, None, forma)

    def segundos(self, plan):
        return len(plan.acordes) * 240 / plan.tempo

    def test_solo_en_los_estilos_de_blues(self):
        self.assertEqual([n for n in estilos_incluidos() if cargar_estilo(n)[0].doce],
                         ["blues", "blues-rock"])

    def test_acordes(self):
        for modo, normal in NORMAL.items():
            rapidos = Counter()
            for semilla in range(40):
                _, plan = self.planear(semilla, modo)
                rapido = [0, 3, *normal[2:]]
                self.assertIn(plan.progresion, [normal, rapido])
                rapidos[plan.progresion == rapido] += 1
                vueltas = [plan.acordes[4 * inicio:4 * fin] for nombre, inicio, fin
                           in plan.partes() if nombre in ("A", "solo")]
                self.assertEqual(vueltas[-1], plan.progresion[:-1] + [0])
                self.assertTrue(all(vuelta == plan.progresion for vuelta in vueltas[:-1]))
            self.assertEqual(set(rapidos), {False} if modo == "menor" else {False, True})

    def test_forma_y_duracion(self):
        for semilla in range(100):
            _, plan = self.planear(semilla)
            self.assertIn(len(plan.papeles), (3, 4))
            self.assertLessEqual(self.segundos(plan), LARGA)
            self.assertEqual((plan.forma[0], plan.forma[-1]), ("intro", "final"))
            self.assertNotIn("intro", plan.forma[1:])
            self.assertEqual(plan.papeles[-1], "intensa")
            self.assertLessEqual({"golpes", "retirada"}, set(plan.papeles))

    def test_duracion_pedida(self):
        for semilla in range(10):
            una = 12 * 240 / self.planear(semilla)[1].tempo
            for pedida in (30, 60, 100, 180, 300, 600):
                _, plan = self.planear(semilla, duracion=pedida)
                self.assertEqual(plan.numero_forma, self.planear(semilla)[1].numero_forma)
                self.assertEqual(sum(n in ("A", "solo") for n in plan.forma) % 3, 0)
                self.assertEqual(len(plan.acordes), 4 * len(plan.forma) + 1)
                if len(plan.papeles) > 1:
                    self.assertLessEqual(abs(self.segundos(plan) - pedida), una / 2 + 0.01)
        self.assertEqual(len(self.planear(5, duracion=30)[1].papeles), 1)

    def test_aviso_de_duracion(self):
        corta = self.planear(5, duracion=30)[1]
        self.assertEqual(avisar_duracion(corta, 30, 80.4),
                         "En 0:30 no cabe una vuelta de doce compases: dura 1:20.")
        larga = self.planear(5, duracion=180)[1]
        self.assertIn("no se cortan: dura 2:50 en vez de 3:00", avisar_duracion(larga, 180, 170))
        self.assertEqual(avisar_duracion(larga, 180, 183), "")
        self.assertEqual(avisar_duracion(larga, None, 183), "")

    def test_la_pieza_corta_es_el_tema_de_su_cancion(self):
        def tema(semilla, cancion):
            rng, plan = self.planear(semilla, cancion=cancion)
            desde = 16 * plan.forma.index("A")
            pulsos = [(e.inicio * plan.tempo / 60 - desde, e.frecuencia)
                      for e in componer_melodia(rng, plan)]
            return [(round(p, 4), round(f, 4)) for p, f in pulsos if -0.01 < p < 46]

        for semilla in range(10):
            corta, cancion = tema(semilla, False), tema(semilla, True)
            self.assertEqual(corta, cancion)

    def test_aab(self):
        """La segunda frase conserva el ritmo de la primera y la tercera es otra."""
        distintas = 0
        for semilla in range(10):
            rng, plan = self.planear(semilla, cancion=False)
            pulsos = [e.inicio * plan.tempo / 60 for e in componer_melodia(rng, plan)]
            # Las de blues añaden apoyos donde lo pide cada acorde: se miran los tiempos fuertes.
            frases = [{round(p - 16 * i, 2) for p in pulsos if 16 * i <= p < 16 * i + 8}
                      for i in range(3)]
            self.assertGreaterEqual(len(frases[0] & frases[1]) / len(frases[0] | frases[1]), 0.6)
            distintas += frases[0] != frases[2]
        self.assertGreater(distintas, 7)

    def test_papeles_de_la_banda(self):
        for semilla in range(8):
            rng, plan = self.planear(semilla)
            partitura = componer_pieza(rng, plan, self.orquesta)
            vueltas = [parte for parte in plan.partes() if parte[0] in ("A", "solo")]
            fuerza = []
            for papel, (_, inicio, fin) in zip(plan.papeles, vueltas):
                tocan = [(e, e.inicio * plan.tempo / 60 - 16 * inicio) for e in partitura
                         if e.instrumento in BANDA
                         and 16 * inicio <= e.inicio * plan.tempo / 60 + 0.1 < 16 * fin]
                fuerza.append(sum(e.intensidad ** 2 for e, _ in tocan))
                if papel == "golpes":
                    golpes = [(e, p) for e, p in tocan if p < 15.8]
                    self.assertTrue(golpes)
                    self.assertTrue(all(abs(p - 4 * round(p / 4)) < 0.15 for _, p in golpes))
                    self.assertTrue(all(e.duracion * plan.tempo / 60 < 0.5 for e, _ in golpes))
                if papel == "retirada":
                    quedan = {e.instrumento for e, p in tocan if p < 46.8}
                    self.assertEqual(quedan, {"bajo_electrico", "platillo"})
                    self.assertIn("caja", {e.instrumento for e, p in tocan if p > 46.8})
            self.assertEqual(max(fuerza), fuerza[-1])
            self.assertLess(fuerza[plan.papeles.index("retirada")], fuerza[-1] / 4)

    def test_redobles_y_platos(self):
        """Hay redoble al acabar cada parte, y nunca entre las frases de una vuelta."""
        for semilla in range(6):
            _, plan = self.planear(semilla)
            empiezan = {inicio for _, inicio, _ in plan.partes()} | {len(plan.forma)}
            cajas = Counter(plan.seccion_de(e) + 1 for e in componer_bateria(random.Random(1), plan)
                            if e.voz == "caja" and plan.es_anacrusa(e))
            for seccion in range(1, len(plan.forma) + 1):
                self.assertEqual(cajas[seccion], 3 if seccion in empiezan else 1)
            platos = {plan.compas_de(e) // 4 for e in componer_remates(plan)}
            self.assertLessEqual(empiezan - {0}, platos)
            for seccion in platos - empiezan:
                self.assertIn(plan.papel_de(seccion), ("golpes", "intensa"))

    def test_transiciones(self):
        """Si se activan, preparan los cambios de vuelta y nunca los de frase."""
        estilo = replace(self.estilo, transiciones=True)
        for semilla in range(8):
            rng, plan = self.planear(semilla, estilo=estilo)
            empiezan = {inicio for _, inicio, _ in plan.partes()} - {0}
            self.assertEqual(set(elegir_recursos(plan)), empiezan)
            con = Counter(componer_pieza(rng, plan, self.orquesta))
            sin = Counter(componer_pieza(*self.planear(semilla), self.orquesta))
            self.assertTrue(con - sin)
            for e in con - sin:
                pulso = e.inicio * plan.tempo / 60
                self.assertTrue(any(-8.2 < pulso - 16 * s < 0.2 for s in empiezan))

    def test_la_interfaz_dibuja_vueltas_enteras(self):
        _, plan = self.planear(28)
        secciones = secciones_de(plan)
        self.assertEqual([s["nombre"] for s in secciones],
                         self.estilo.formas[plan.numero_forma - 1])
        compas = 240 / plan.tempo
        self.assertEqual([round((s["fin"] - s["inicio"]) / compas) for s in secciones],
                         [4, *[12] * len(plan.papeles), 4])
        for antes, despues in zip(secciones, secciones[1:]):
            self.assertAlmostEqual(antes["fin"], despues["inicio"])
        datos = crear_pieza({"estilo": "blues-rock", "modo": None, "intro": None, "semilla": 5,
                             "duracion": 30, "forma": None}).datos
        self.assertEqual([s["nombre"] for s in datos["secciones"]], ["intro", "A", "final"])
        self.assertIn("no cabe una vuelta", datos["aviso"])
        self.assertEqual(datos["contraste"], "")
        self.assertIn(datos["acordes"]["A"], [NORMAL[datos["modo"]],
                                              [0, 3, *NORMAL[datos["modo"]][2:]]])

    def test_doce_compases_sin_blues(self):
        """Otro estilo puede usarlas, pero sus formas solo pueden llevar partes que duren eso."""
        progresion = '[progresiones]\nmayor = ["I I I I IV IV I I V IV I V"]\n'
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "nuevo.toml"
            ruta.write_text('base = "blues-rock"\n[musica]\nblues = false\n[progresiones]\n'
                            'menor = ["i i i i iv iv i i v iv i v"]\n', encoding="utf-8")
            estilo, orquesta = cargar_estilo(str(ruta))
            for semilla in range(5):
                self.assertTrue(componer_pieza(*self.planear(semilla, estilo=estilo), orquesta))
            ruta.write_text(f'base = "blues-rock"\n{progresion}[cancion]\n'
                            'forma = ["intro", "A", "B", "A"]\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "doce compases"):
                cargar_estilo(str(ruta))


if __name__ == "__main__":
    unittest.main()
