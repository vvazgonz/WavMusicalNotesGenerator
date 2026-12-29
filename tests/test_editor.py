"""El editor de la interfaz prueba y guarda variaciones sin tocar los estilos incluidos."""

import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from interfaz import editor
from interfaz.estudio import crear_pieza, listar_estilos
from musica import archivos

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
                        {"percusion": {"nueva": ["conga"]}}):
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
