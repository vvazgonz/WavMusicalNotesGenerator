"""Un TOML mal escrito debe dar un mensaje claro, nunca una traza."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from musica.archivos import cargar_estilo

RAIZ = Path(__file__).parent.parent
ARREGLO = '[cancion]\narreglos = ["x"]\n[arreglos.x]\n'
CONGA = '[percusion.x]\ninstrumento = "conga"\n'
# Contenido, y algo que debe decir el mensaje.
CASOS = [
    ('[musica', ""),
    ('nada = 3', "no se reconoce 'nada'"),
    ('musica = 3', "debe ser una tabla"),
    ('[musica]\ntiempo = 3', "no admite: tiempo"),
    ('[musica]\ntempo = [120, 100]', "'tempo'"),
    ('[musica]\nswing = "a"', "'swing'"),
    ('[musica]\ncelulas = [[1]]', "'celulas'"),
    ('[progresiones]\nmayor = ["I IV"]', "'mayor'"),
    ('[progresiones]\nmayor = ["I X V I"]', "números romanos"),
    ('[progresiones]\nmayor = ["I I I I IV IV I I V IV I V"]', "'progresiones'"),
    ('[patrones]\nbajo = 3', "'bajo'"),
    ('[patrones]\nbombo = [[8]]', "'bombo'"),
    ('[cancion]\nforma = ["B"]', "'forma'"),
    ('[cancion]\nforma = []', "'forma'"),
    ('[cancion]\nforma = "A"', "'forma'"),
    ('[cancion]\nforma = [["A"], ["B"]]', "'forma 2'"),
    ('[cancion]\nforma = [["A"], []]', "'forma 2'"),
    ('[cancion]\nforma = ["A", ["A"]]', "'forma 1'"),
    ('[cancion]\nforma = [["A"], ["A", "estribillo"]]', "'forma 2'"),
    ('[cancion]\nforma = [["intro", "A"], ["A"]]', "todas tengan intro, o ninguna"),
    ('[cancion]\ntransiciones = 1', "'transiciones'"),
    ('[cancion]\nformaciones = 1', "'formaciones'"),
    ('[musica]\narpegio_inicial = 1', "'arpegio_inicial'"),
    ('[musica]\nblues = "sí"', "'blues'"),
    ('[instrumentos.piano]\nestira_cada = 0.5', "'estira_cada de piano'"),
    ('[timbres.x]\ncuerda = { vibrato_hz = 50 }', "'vibrato_hz de x'"),
    ('[cancion]\narreglos = ["x"]', "'arreglos'"),
    (ARREGLO + 'nada = 1', "no admite: nada"),
    (ARREGLO + 'voces = {melodia = "nada"}', "no existe el instrumento 'nada'"),
    (ARREGLO + 'voces = {gaita = "piano"}', "'voces de x'"),
    (ARREGLO + 'patrones = {caja = [[1]]}', "'caja en arreglo x'"),
    (ARREGLO + 'patrones = {acordes = [[[0, 1, 0]], [[0, 1]]]}', "'acordes en arreglo x'"),
    (ARREGLO + 'patrones = 3', "'arreglo x'"),
    (ARREGLO + 'patrones = {gong = [[1], [1]]}', "'gong en arreglo x'"),
    (ARREGLO + 'patrones = {arpegio = [[[0, 9]], [[0, 1]]]}', "'arpegio en arreglo x'"),
    (ARREGLO + 'tempo = [90]', "'tempo de x'"),
    (ARREGLO + 'tempo = 90', "'tempo de x'"),
    (ARREGLO + 'cantantes = ["piano"]', "'cantantes de x'"),
    (ARREGLO + 'cantantes = 3', "'cantantes de x'"),
    (ARREGLO + 'novedades = ["gaita"]', "'novedades de x'"),
    (ARREGLO + 'novedades = ["segunda"]', "'segunda de x'"),
    (ARREGLO + 'novedades = ["octava"]', "guitarra_octava"),
    ('[cancion.intros.x]\nbajo = 2', "compás 1"),
    ('[cancion.capas]\nA = ["gaita"]', "gaita|voces"),
    ('[voces]\nmelodia = "nada"', "no existe el instrumento 'nada'"),
    ('[voces]\nmelodia = []', "al menos uno"),
    ('[voces]\nmelodia = ["piano", "piano"]', "repetidos"),
    ('[voces]\nmelodia = [["piano"]]', "no existe el instrumento"),
    ('[voces]\ntrompeta = "piano"', "no admite: trompeta"),
    ('[instrumentos.x]\nbase = "nada"', "no existe"),
    ('[instrumentos.x]\nonda = "fm"', "le falta"),
    ('[instrumentos.piano]\npaneo = 3', "'paneo'"),
    ('[instrumentos.piano]\ndistorsion = 2', "'distorsion'"),
    ('[timbres.x]\napagado = 1', "'x' debe ser un timbre"),
    ('[timbres.x]\narmonicos = [0]', "distinto de 0"),
    ('[timbres.x]\ncuerda = 3', "'cuerda de x'"),
    ('[timbres.x]\ncuerda = {tension = 1}', "hay: pua, pastilla"),
    ('[timbres.x]\ncuerda = {pastilla = 2}', "'pastilla de x'"),
    ('[timbres.x]\ncuerda = {apagado = "a"}', "'apagado de x'"),
    ('[timbres.x]\ncuerda = {}\nsoplo = 1', "no admite: soplo"),
    ('[timbres.x]\ncanto = 3', "'canto de x'"),
    ('[timbres.x]\ncanto = {tipo = "tenor"}', "soprano, mujer, hombre, bajo"),
    ('[timbres.x]\ncanto = {tipo = "mujer", aire = 5}', "'aire de x'"),
    ('[musica]\ncantantes = ["piano"]', "'cantantes'"),
    ('[musica]\ncantantes = 3', "'cantantes'"),
    ('[musica]\ncaracter = "roto"', "'caracter'"),
    ('[instrumentos.piano]\ncaracter = ["chillon"]', "'caracter de piano'"),
    ('[instrumentos.piano]\ncaracter = "roto"', "'caracter de piano'"),
    ('[instrumentos.piano]\naltavoz = 90', "'altavoz' de 'piano'"),
    ('[instrumentos.piano]\nligada = 1', "'ligada de piano'"),
    ('[instrumentos.piano]\noctavas = 0.5', "'octavas de piano'"),
    ('[instrumentos.piano]\noctavas = 9', "'octavas' de 'piano'"),
    ('[timbres.x]\nmuestra = "../x.wav"', "carpeta del estilo"),
    ('[percusion]\nx = 3', "debe ser una tabla"),
    ('[percusion.x]\npatrones = [[0]]', "le falta: instrumento"),
    ('[percusion.caja]\ninstrumento = "conga"\npatrones = [[0]]', "ya se usa"),
    (CONGA + 'patrones = [[8]]', "'patrones de x'"),
    (CONGA + 'patrones = [[[0, 2]]]', "'patrones de x'"),
    (CONGA + 'patrones = [[0]]\nfrecuencia = "a"', "'frecuencia de x'"),
]


class Errores(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "mal.toml"

    def test_mensajes_claros(self):
        for texto, mensaje in CASOS:
            with self.subTest(texto=texto):
                self.ruta.write_text(f'base = "pop"\n{texto}\n', encoding="utf-8")
                with self.assertRaisesRegex(ValueError, mensaje):
                    cargar_estilo(str(self.ruta))

    def test_herencia_circular(self):
        self.ruta.write_text(f"base = '{self.ruta}'\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "se hereda a sí mismo"):
            cargar_estilo(str(self.ruta))

    def test_el_programa_no_muestra_trazas(self):
        self.ruta.write_text('base = "pop"\n[voces]\nmelodia = "nada"\n', encoding="utf-8")
        for opciones in (["--estilo", str(self.ruta)], ["--estilo", "nada"],
                         ["--salida", "a.txt"], ["--fundido", "2"], ["--intro", "bajo"],
                         ["--forma", "1"], ["--forma", "0", "--cancion"],
                         ["--forma", "9", "--cancion"], ["--forma", "1", "--album", "2"],
                         ["--forma", "1", "--modo", "armonicos"]):
            with self.subTest(opciones=opciones):
                salida = self.ruta.with_name("a.wav")
                orden = [sys.executable, "main.py", "--salida", str(salida), *opciones]
                resultado = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True)
                self.assertEqual(resultado.returncode, 2)
                self.assertIn("error:", resultado.stderr)
                self.assertNotIn("Traceback", resultado.stderr)
                self.assertFalse(salida.exists())
