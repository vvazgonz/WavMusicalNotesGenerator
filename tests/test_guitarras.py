"""La cuerda, el altavoz, el ligado y la octava de las guitarras eléctricas de rock."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from interfaz import editor
from musica.archivos import cargar_estilo, resolver
from musica.mezcla import SAMPLERATE, amplificar_con_altavoz, mezclar
from musica.partitura import Evento, interpretar
from musica.timbres import Cuerda

HEREDEROS = ["balada-rock", "rock-and-roll", "rock-progresivo", "surf"]
# Llevan las guitarras nuevas, con más distorsión que en rock.
FORZADOS = ["grunge", "hard-rock", "metal", "punk"]
NUEVOS = {"altavoz", "ligada", "octavas"}


def nivel(pista, desde, hasta):
    tramo = pista[int(desde * SAMPLERATE):int(hasta * SAMPLERATE)]
    return 20 * np.log10(np.sqrt(np.mean(tramo ** 2)) + 1e-9)


def tono(pista):
    """La frecuencia más fuerte."""
    espectro = np.abs(np.fft.rfft(pista, 4 * SAMPLERATE))
    return np.argmax(espectro) / 4


class Guitarras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.estilo, cls.orquesta = cargar_estilo("rock")
        cls.instrumentos = cls.orquesta.instrumentos

    def tocar(self, nombre, *notas, **cambios):
        """Cada nota es (inicio, duración, frecuencia)."""
        instrumento = replace(self.instrumentos[nombre], **cambios)
        return mezclar([Evento(*nota, 0.8, nombre) for nota in notas], {nombre: instrumento})

    def test_la_cuerda_repite_y_no_depende_de_las_demas(self):
        una, otra = (0, 0.4, 110), (1, 0.4, 146.8)
        sola = self.tocar("guitarra_izquierda", otra)
        juntas = self.tocar("guitarra_izquierda", una, otra)
        np.testing.assert_array_equal(juntas, self.tocar("guitarra_izquierda", una, otra))
        np.testing.assert_array_equal(sola[SAMPLERATE:], juntas[SAMPLERATE:])
        # La misma nota en otro momento no es una copia exacta, como en una guitarra.
        dos = self.tocar("guitarra_izquierda", una, (1, 0.4, 110))
        self.assertGreater(np.abs(dos[:15000] - dos[SAMPLERATE:SAMPLERATE + 15000]).max(), 0.001)

    def test_la_envolvente_no_se_aplica_dos_veces(self):
        """La cuerda trae su ataque y su caída: los del instrumento no cuentan."""
        nota = (0, 1, 110)
        adsr = self.instrumentos["guitarra_izquierda"].adsr
        lenta = replace(adsr, ataque=0.5, decaimiento=0.2, sostenido=0.1)
        normal = self.tocar("guitarra_izquierda", nota)
        np.testing.assert_array_equal(normal, self.tocar("guitarra_izquierda", nota, adsr=lenta))
        self.assertAlmostEqual(len(normal) / SAMPLERATE, 1.05, places=3)

    def test_la_pua_muteada_se_apaga_antes(self):
        caidas = []
        for nombre in ("guitarra_izquierda", "guitarra_muteada_izquierda"):
            pista = self.tocar(nombre, (0, 0.5, 110))
            caidas.append(nivel(pista, 0, 0.05) - nivel(pista, 0.3, 0.35))
        self.assertGreater(caidas[1], caidas[0] + 10)

    def test_el_altavoz_corta_los_agudos(self):
        ruido = np.random.default_rng(0).uniform(-0.1, 0.1, SAMPLERATE)
        espectro = np.abs(np.fft.rfft(amplificar_con_altavoz(ruido, 0.4, 3000, SAMPLERATE)))
        self.assertGreater(np.mean(espectro[1000:2500]), 30 * np.mean(espectro[8000:12000]))

    def test_octavas_solo_al_sonar(self):
        notas = [Evento(0, 0.5, 440, 1, "guitarra_solista")]
        tocadas = interpretar(notas, self.instrumentos)
        self.assertEqual((notas[0].frecuencia, tocadas[0].frecuencia), (440, 220))
        pista = self.tocar("guitarra_solista", (0, 1, 440))
        self.assertLess(abs(tono(pista) / 220 - round(tono(pista) / 220)), 0.02)
        self.assertLess(nivel(pista, 0.1, 0.9), 0)

    def test_ligada(self):
        def duraciones(*notas, **cambios):
            instrumento = replace(self.instrumentos["guitarra_solista"], **cambios)
            eventos = [Evento(*nota, instrumento="g") for nota in notas]
            return [round(e.duracion, 3) for e in interpretar(eventos, {"g": instrumento})]

        seguidas = [(0, 0.45, 440), (0.5, 0.45, 494), (1.2, 0.4, 440)]
        self.assertEqual(duraciones(*seguidas), [0.5, 0.45, 0.4])  # el hueco largo se respeta
        self.assertEqual(duraciones(*seguidas, ligada=False, octavas=0), [0.45, 0.45, 0.4])
        acorde = [(0, 0.45, 220), (0.01, 0.45, 330), (0.5, 0.45, 220), (0.51, 0.45, 330)]
        self.assertEqual(duraciones(*acorde), [0.45] * 4)

    def test_sin_los_ajustes_nuevos_no_se_toca_nada(self):
        notas = [Evento(0, 0.5, 440, 1, "guitarra_antigua_solista")]
        self.assertIs(interpretar(notas, self.instrumentos), notas)

    def test_los_herederos_conservan_su_guitarra(self):
        for nombre in HEREDEROS:
            datos = resolver(nombre)
            usados = {i for voz in datos["voces"].values()
                      for i in (voz if isinstance(voz, list) else [voz]) if i}
            for instrumento in usados:
                with self.subTest(estilo=nombre, instrumento=instrumento):
                    ajustes = datos["instrumentos"][instrumento]
                    self.assertFalse(NUEVOS & {*ajustes})
                    self.assertNotIn("cuerda", datos["timbres"].get(ajustes["onda"], {}))

    def test_los_estilos_forzados_llevan_las_nuevas(self):
        for estilo in FORZADOS:
            propios = cargar_estilo(estilo)[1].instrumentos
            for nombre in ("guitarra_izquierda", "guitarra_derecha", "guitarra_solista"):
                with self.subTest(estilo=estilo, instrumento=nombre):
                    propia, la_de_rock = propios[nombre], self.instrumentos[nombre]
                    self.assertIsInstance(propia.onda, Cuerda)
                    self.assertGreater(propia.distorsion, la_de_rock.distorsion)
                    self.assertTrue(propia.altavoz)

    def test_blues_rock_lleva_las_nuevas_poco_forzadas(self):
        propios = cargar_estilo("blues-rock")[1].instrumentos
        for nombre in ("guitarra_izquierda", "guitarra_solista", "guitarra_respuesta"):
            with self.subTest(instrumento=nombre):
                la_de_rock = self.instrumentos.get(nombre, self.instrumentos["guitarra_solista"])
                self.assertIsInstance(propios[nombre].onda, Cuerda)
                self.assertLess(propios[nombre].distorsion, la_de_rock.distorsion)
                self.assertEqual(propios[nombre].octavas, 0)

    def test_la_guitarra_limpia_de_grunge(self):
        limpia = cargar_estilo("grunge")[1].instrumentos["guitarra_limpia"]
        self.assertIsInstance(limpia.onda, Cuerda)
        self.assertEqual(limpia.distorsion, 0)

    def test_el_editor_conserva_los_ajustes(self):
        cambios = {"instrumentos": {"guitarra_solista": {"volumen": 0.2, "distorsion": 0}}}
        _, orquesta = editor.cargar_modificado("rock", cambios)
        solista = orquesta.instrumentos["guitarra_solista"]
        self.assertEqual((solista.volumen, solista.distorsion), (0.2, 0))
        self.assertEqual((solista.altavoz, solista.octavas, solista.ligada), (3800, -1, True))

    def test_cuerda_en_un_estilo_propio(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "mio.toml"
            ruta.write_text('base = "pop"\n[timbres.mia]\ncuerda = {}\n[instrumentos.piano]\n'
                            'onda = "mia"\n', encoding="utf-8")
            piano = cargar_estilo(str(ruta))[1].instrumentos["piano"]
        pista = mezclar([Evento(0, 0.01, 220, 1, "piano"), Evento(1, 0.5, 8000, 1, "piano")],
                        {"piano": piano})
        self.assertTrue(np.isfinite(pista).all())


if __name__ == "__main__":
    unittest.main()
