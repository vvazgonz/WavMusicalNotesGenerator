"""El editor de la interfaz prueba y guarda variaciones sin tocar los estilos incluidos."""

import random
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from interfaz import editor
from interfaz.estudio import crear_pieza, listar_estilos
from musica import archivos
from musica.pieza import componer_pieza
from musica.plan import planificar

CAMBIOS = {
    "musica": {"tempo": [90, 95], "subida": 1},
    "voces": {"melodia": ["flauta", "piano_2"], "contraste": []},
    "instrumentos": {"flauta": {"volumen": 0.3}, "piano_2": {"base": "piano", "paneo": -0.5}},
}
ELECCION = {"modo": None, "intro": None, "duracion": "corta", "semilla": 42}


class Editor(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        cambio = patch.object(archivos, "CARPETA_PROPIOS", self.carpeta)
        cambio.start()
        self.addCleanup(cambio.stop)

    def leer(self, nombre):
        return tomllib.loads((self.carpeta / f"{nombre}.toml").read_text(encoding="utf-8"))

    def test_describe_todos_los_estilos(self):
        for nombre in archivos.estilos_incluidos():
            with self.subTest(estilo=nombre):
                datos = editor.describir_estilo(nombre)
                self.assertFalse(datos["propio"])
                usados = [i for voces in (datos["voces"], datos["percusion"])
                          for lista in voces.values() for i in lista]
                self.assertLessEqual(set(usados), set(datos["instrumentos"]))

    def test_guardar_solo_lo_que_cambia(self):
        editor.guardar_estilo("pop", CAMBIOS, "pop-mod")
        self.assertEqual(self.leer("pop-mod"), {
            "base": "pop", "musica": {"tempo": [90, 95]}, "cancion": {"subida": 1},
            "instrumentos": CAMBIOS["instrumentos"],
            "voces": {"melodia": ["flauta", "piano_2"], "contraste": ""}})
        listado = {e["nombre"]: e for e in listar_estilos()}
        self.assertTrue(listado["pop-mod"]["propio"])
        self.assertIn("Variación de pop", listado["pop-mod"]["descripcion"])

    def test_probar_suena_como_guardado(self):
        prueba = crear_pieza(ELECCION | {"estilo": "pop"}, CAMBIOS)
        self.assertFalse(list(self.carpeta.iterdir()))
        editor.guardar_estilo("pop", CAMBIOS, "pop-mod")
        guardada = crear_pieza(ELECCION | {"estilo": "pop-mod"})
        self.assertTrue((prueba.pista == guardada.pista).all())

    def test_ritmos(self):
        clave = [[[0, 1], [0.75, 0.5]], []]
        cambios = {"ritmos": {"bombo": [[0, 1, 4.25]], "clave": clave},
                   "percusion": {"clave": ["clave"]}, "frecuencias": {"clave": 2400}}
        editor.guardar_estilo("rock", cambios, "rock-mod")
        self.assertEqual(self.leer("rock-mod"), {
            "base": "rock", "patrones": {"bombo": [[0, 1, 4.25]]},
            "percusion": {"clave": {"instrumento": "clave", "patrones": clave,
                                    "frecuencia": 2400}},
            # El rock no tiene claves: su instrumento y su timbre se traen de la salsa.
            "instrumentos": {"clave": archivos.resolver("salsa")["instrumentos"]["clave"]},
            "timbres": {"clave": archivos.resolver("salsa")["timbres"]["clave"]}})
        self.assertEqual(editor.describir_estilo("rock-mod")["ritmos"]["clave"], clave)
        # Los ritmos de una pieza ya guardada se cambian sin repetir lo demás.
        editor.guardar_estilo("rock-mod", {"ritmos": {"clave": [[1]]}}, "otro")
        self.assertEqual(self.leer("otro")["percusion"]["clave"],
                         {"instrumento": "clave", "patrones": [[1]], "frecuencia": 2400})

    def test_armonia(self):
        cambios = {"ritmos": {"bajo": [[[0, 0.75, 1], [3, 1, "aproximacion"]]],
                              "acordes": [[[0, 4]]], "arpegio": [[[0, 1], [0.5, 2]]]},
                   "progresiones": {"mayor": ["I IV V V", "vi IV I V"],
                                    "dorico": ["i7 IV7 i7 IV7", "i7 VIImaj7 IV7 i7"]}}
        editor.guardar_estilo("rock", cambios, "rock-mod")
        self.assertEqual(self.leer("rock-mod"), {
            "base": "rock", "patrones": cambios["ritmos"],
            "progresiones": cambios["progresiones"]})
        descrito = editor.describir_estilo("rock-mod")
        self.assertEqual(descrito["ritmos"]["bajo"], cambios["ritmos"]["bajo"])
        self.assertEqual(list(descrito["progresiones"]), ["mayor", "menor", "dorico"])
        pieza = crear_pieza(ELECCION | {"estilo": "rock-mod", "modo": "dorico"}).datos
        self.assertEqual(pieza["modo"], "dorico")
        self.assertCountEqual(pieza["acordes"].values(), [[0, 3, 0, 3], [0, 6, 3, 0]])
        self.assertLessEqual({"acordes", "bajo", "arpegio"}, set(pieza["ritmos"]))

    def test_cambiar_ritmos_no_cambia_las_notas(self):
        def componer(cambios):
            estilo, orquesta = editor.cargar_modificado("rock", cambios)
            rng = random.Random(42)
            plan = planificar(rng, estilo)
            partitura = componer_pieza(rng, plan, orquesta, ("melodia", "acordes", "bajo"))
            return plan.ritmos, partitura, [(e.instrumento, e.frecuencia) for e in partitura]

        ritmos, partitura, notas = componer({})
        iguales, misma, _ = componer({"ritmos": {"bombo": [[0], [1], [2]], "caja": [[]]}})
        self.assertEqual((ritmos, partitura), (iguales, misma))
        # Si cambia cuántos ritmos hay, solo varían los milisegundos de soltura.
        nuevos, _, parecidas = componer({"ritmos": {"bombo": [[0]], "caja": [[1], [3], [2]]}})
        self.assertEqual(notas, parecidas)
        self.assertEqual(set(ritmos), {"acordes", "bajo", "bombo", "caja", "platillo"})
        self.assertEqual(nuevos["bombo"], [0, 0])
        self.assertEqual(len(set(nuevos["caja"])), 2)

    def test_toda_percusion_conocida_se_puede_anadir(self):
        for pieza, valores in editor.percusiones_conocidas()["percusion"].items():
            cambios = {"ritmos": {pieza: [[0]]}, "percusion": {pieza: [valores["instrumento"]]},
                       "frecuencias": {pieza: valores["frecuencia"]}}
            with self.subTest(pieza=pieza):
                _, orquesta = editor.cargar_modificado("pop", cambios)
                self.assertEqual(orquesta.voces[pieza], [valores["instrumento"]])

    def test_modificar_uno_propio(self):
        editor.guardar_estilo("rock", {"instrumentos": {"voz": {"volumen": 0.1}}}, "rock-mod")
        nuevo = {"instrumentos": {"voz": {"paneo": 0.5}}}
        editor.guardar_estilo("rock-mod", nuevo, "rock-mod", reemplazar=True)
        editor.guardar_estilo("rock-mod", {"musica": {"swing": 0.6}}, "otro")
        voz = {"volumen": 0.1, "paneo": 0.5}
        self.assertEqual(self.leer("rock-mod"), {"base": "rock", "instrumentos": {"voz": voz}})
        self.assertEqual(self.leer("otro"), {"base": "rock", "instrumentos": {"voz": voz},
                                             "musica": {"swing": 0.6}})

    def test_no_pisa_otros_estilos(self):
        original = (archivos.CARPETA_ESTILOS / "rock.toml").read_bytes()
        a_mano = self.carpeta / "mano.toml"
        a_mano.write_text('# Escrito a mano\nbase = "pop"\n', encoding="utf-8")
        editor.guardar_estilo("pop", CAMBIOS, "pop-mod")
        for nombre, reemplazar in (("rock", True), ("mano", True), ("pop-mod", False)):
            with self.subTest(nombre=nombre), self.assertRaises(ValueError):
                editor.guardar_estilo("rock", CAMBIOS, nombre, reemplazar)
        self.assertEqual((archivos.CARPETA_ESTILOS / "rock.toml").read_bytes(), original)
        self.assertIn("a mano", a_mano.read_text(encoding="utf-8"))

    def test_no_guarda_nada_mal(self):
        for nombre in ("", "../rock", "a/b", "Rock", "a b", "x" * 41, None, ".x"):
            with self.subTest(nombre=nombre), self.assertRaises(ValueError):
                editor.guardar_estilo("rock", {}, nombre)
        for cambios in (None, [], {"voces": 3}, {"voces": {"gaita": ["piano"]}},
                        {"voces": {"melodia": ["nada"]}}, {"voces": {"melodia": "piano"}},
                        {"musica": {"tempo": [100, 90]}}, {"musica": {"tonos": [1]}},
                        {"instrumentos": {"voz": {"volumen": float("inf")}}},
                        {"instrumentos": {"voz": {"volumen": float("nan")}}},
                        {"instrumentos": {"voz": {"muestra": "x.wav"}}},
                        {"instrumentos": {"voz": {"onda": "nada"}}},
                        {"instrumentos": {"a]\nb": {}}},
                        {"percusion": {"nueva": ["conga"]}}, {"ritmos": []},
                        {"ritmos": {"bombo": []}}, {"ritmos": {"bombo": [[8]]}},
                        {"ritmos": {"bombo": 3}}, {"ritmos": {"nueva": [[0]]}},
                        {"ritmos": {"bajo": [[0]]}}, {"ritmos": {"caja": [["1"]]}},
                        {"progresiones": {"mayor": ["I IV V I"]}},
                        {"progresiones": {"mayor": ["I IV V", "I I I I"]}},
                        {"progresiones": {"lidio": ["I IV V I", "I I I I"]}},
                        {"progresiones": {"mayor": 3}}, {"progresiones": {"mayor": [1, 2]}},
                        {"ritmos": {"acordes": [[[0, 5]]]}}, {"ritmos": {"arpegio": [[[0, 3]]]}},
                        {"ritmos": {"a.b": [[0]]}}, {"frecuencias": {"nueva": 200}},
                        {"percusion": {"nueva": ["conga"]}, "ritmos": {"nueva": [[[0, 2]]]}}):
            with self.subTest(cambios=cambios), self.assertRaises(ValueError):
                editor.guardar_estilo("rock", cambios, "mal")
        self.assertFalse(list(self.carpeta.iterdir()))

    def test_toml_escrito_se_lee_igual(self):
        for nombre in archivos.estilos_incluidos():
            texto = (archivos.CARPETA_ESTILOS / f"{nombre}.toml").read_text(encoding="utf-8")
            datos = tomllib.loads(texto)
            with self.subTest(estilo=nombre):
                self.assertEqual(tomllib.loads(editor.escribir_toml(datos)), datos)
        raros = {"a b": 'comillas " y \\ y \n y \x7f', "t": {"x.y": {"z": [{"q": True}]}}}
        self.assertEqual(tomllib.loads(editor.escribir_toml(raros)), raros)
