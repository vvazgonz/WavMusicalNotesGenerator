"""La interfaz crea lo mismo que la línea de comandos y cuida las favoritas."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import numpy as np
from scipy.io import wavfile

from interfaz.estudio import formatos_disponibles
from interfaz.servidor import crear_servidor
from musica.archivos import cargar_estilo

from .referencias import componer

RAIZ = Path(__file__).parent.parent
CORTA = {"estilo": "cumbia", "modo": None, "intro": None, "duracion": "corta", "semilla": 5,
         "forma": None}


class Interfaz(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        self.favoritas = self.carpeta / "favoritas.json"
        self.servidor = crear_servidor(0, self.favoritas)
        self.addCleanup(self.servidor.server_close)
        Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, ruta, datos=None, **cabeceras):
        conexion = HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=60)
        self.addCleanup(conexion.close)
        cuerpo = None if datos is None else json.dumps(datos)
        if cuerpo:
            cabeceras = {"Content-Type": "application/json"} | cabeceras
        conexion.request("POST" if cuerpo else "GET", ruta, cuerpo, cabeceras)
        respuesta = conexion.getresponse()
        contenido = respuesta.read()
        if respuesta.headers.get_content_type() == "application/json":
            contenido = json.loads(contenido)
        return respuesta.status, contenido

    def test_pagina_y_estilos(self):
        for ruta in ("/", "/pagina.css", "/pagina.js"):
            self.assertEqual(self.pedir(ruta)[0], 200)
        estilos = {e["nombre"]: e for e in self.pedir("/estilos")[1]["estilos"]}
        self.assertEqual(estilos["blues-rock"]["modos"], ["mayor", "menor", "dorico"])
        self.assertIn("clave", estilos["salsa"]["intros"])
        for nombre, estilo in estilos.items():
            self.assertTrue(estilo["descripcion"], f"{nombre} no empieza con un comentario")

    def test_mismo_audio_que_la_linea_de_comandos(self):
        casos = [(CORTA, []), (CORTA | {"modo": "mayor", "duracion": 40, "intro": "bajo",
                                        "forma": 3},
                               ["--modo", "mayor", "--duracion", "0:40", "--intro", "bajo",
                                "--forma", "3"])]
        for eleccion, opciones in casos:
            with self.subTest(opciones=opciones):
                estado, pieza = self.pedir("/piezas", eleccion)
                self.assertEqual((estado, pieza["eleccion"]), (200, eleccion))
                _, audio = self.pedir(f"/piezas/{pieza['id']}.wav")
                ruta = self.carpeta / "a.wav"
                subprocess.run([sys.executable, "main.py", "--estilo", "cumbia", "--semilla", "5",
                                *opciones, "--salida", str(ruta)], cwd=RAIZ, check=True,
                               capture_output=True)
                self.assertTrue(np.array_equal(wavfile.read(io.BytesIO(audio))[1],
                                               wavfile.read(ruta)[1]))

    def test_formatos_y_semilla_al_azar(self):
        _, pieza = self.pedir("/piezas", CORTA | {"semilla": None})
        self.assertIsInstance(pieza["eleccion"]["semilla"], int)
        firmas = {"wav": b"RIFF", "ogg": b"OggS", "flac": b"fLaC", "mp3": None}
        for formato in formatos_disponibles():
            estado, contenido = self.pedir(f"/piezas/{pieza['id']}.{formato}")
            self.assertEqual(estado, 200)
            self.assertGreater(len(contenido), 10000)
            if firmas[formato]:
                self.assertTrue(contenido.startswith(firmas[formato]))
        self.assertEqual(self.pedir("/piezas/999.wav")[0], 404)

    def test_elecciones_no_validas(self):
        for cambio in ({"estilo": "nada"}, {"estilo": "../pop"}, {"estilo": ["pop"]},
                       {"modo": "dorico"}, {"duracion": 5}, {"duracion": "x"}, {"duracion": True},
                       {"semilla": -1}, {"semilla": "5"}, {"semilla": 2 ** 60},
                       {"duracion": "cancion", "intro": "nada"},
                       {"duracion": "cancion", "forma": 9}, {"duracion": 40, "forma": "1"}):
            with self.subTest(cambio=cambio):
                estado, datos = self.pedir("/piezas", CORTA | cambio)
                self.assertEqual(estado, 400)
                self.assertTrue(datos["error"])

    def test_favoritas(self):
        self.assertEqual(self.pedir("/favoritas"), (200, []))
        self.pedir("/favoritas", CORTA | {"tonalidad": "Si menor"})
        self.pedir("/favoritas", CORTA)  # repetida
        _, lista = self.pedir("/favoritas", CORTA | {"semilla": 6})
        self.assertEqual([f["semilla"] for f in lista], [6, 5])
        self.pedir("/favoritas/nombrar", {"id": lista[1]["id"], "nombre": " La buena "})
        _, lista = self.pedir("/favoritas/quitar", {"id": lista[0]["id"]})
        self.assertEqual([(f["nombre"], f["semilla"]) for f in lista], [("La buena", 5)])
        self.assertEqual(json.loads(self.favoritas.read_text(encoding="utf-8")), lista)

    def test_favorita_antigua_conserva_su_forma(self):
        antigua = {"id": 1, "nombre": "", "tonalidad": "", "fecha": "2026-12-01",
                   "estilo": "cumbia", "modo": None, "intro": None, "duracion": "cancion",
                   "semilla": 5}
        self.favoritas.write_text(json.dumps([antigua, antigua | {"id": 2, "duracion": "corta"}]),
                                  encoding="utf-8")
        _, lista = self.pedir("/favoritas")
        self.assertEqual([f["forma"] for f in lista], [1, None])
        # A esta semilla le toca otra; la favorita sigue sonando como cuando se guardó.
        self.assertNotEqual(componer("cumbia", 5, True)[0].numero_forma, 1)
        _, pieza = self.pedir("/piezas", lista[0])
        self.assertEqual(pieza["eleccion"]["forma"], 1)
        self.assertEqual([s["nombre"] for s in pieza["secciones"]],
                         cargar_estilo("cumbia")[0].formas[0])
        self.assertEqual(self.pedir("/favoritas", pieza["eleccion"])[1], lista)  # ya estaba

    def test_favorita_nueva_guarda_su_forma(self):
        cancion = CORTA | {"duracion": "cancion"}
        self.assertEqual(self.pedir("/favoritas", cancion)[0], 400)  # falta el número
        _, lista = self.pedir("/favoritas", cancion | {"forma": 2})
        self.assertEqual(lista[0]["forma"], 2)

    def test_favoritas_ilegibles_no_se_pierden(self):
        for contenido in ("[{", "{}", '[{"id": 1}]'):
            self.favoritas.write_text(contenido, encoding="utf-8")
            self.assertEqual(self.pedir("/favoritas")[0], 400)
            self.assertEqual(self.pedir("/favoritas", CORTA)[0], 400)
            self.assertEqual(self.favoritas.read_text(encoding="utf-8"), contenido)

    def test_solo_atiende_a_su_pagina(self):
        ajenas = ({"Host": "malo.example"}, {"Origin": "http://malo.example"}, {"Origin": "null"})
        for cabeceras in ajenas:
            with self.subTest(cabeceras=cabeceras):
                self.assertEqual(self.pedir("/favoritas", CORTA, **cabeceras)[0], 403)
        self.assertEqual(self.pedir("/favoritas", CORTA, **{"Content-Type": "text/plain"})[0], 400)
        self.assertFalse(self.favoritas.exists())
