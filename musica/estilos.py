"""Escalas, forma y lo que define la música de un estilo."""

from dataclasses import dataclass, field

# Semitonos de cada grado respecto a la tónica.
ESCALAS = {
    "mayor": [0, 2, 4, 5, 7, 9, 11],
    "menor": [0, 2, 3, 5, 7, 8, 10],
    "dorico": [0, 2, 3, 5, 7, 9, 10],
    "eolico": [0, 2, 3, 5, 7, 8, 10],  # como la menor, pero con acordes de séptima
}

ROMANOS = {
    "mayor": ["I", "ii", "iii", "IV", "V", "vi", "vii°"],
    "menor": ["i", "ii°", "III", "iv", "v", "VI", "VII"],
    "dorico": ["i7", "ii7", "IIImaj7", "IV7", "v7", "viø7", "VIImaj7"],
    "eolico": ["i7", "iiø7", "IIImaj7", "iv7", "v7", "VImaj7", "VII7"],
}
PULSOS_POR_COMPAS = 4
COMPASES_POR_SECCION = 4
FORMA = ["A", "A", "B", "A"]  # la de una pieza corta
FRASES = 3  # secciones de una vuelta de blues, de doce compases
VUELTAS = ("A", "solo")  # las partes de una canción que son vueltas enteras

# Secciones de una canción y, en las que no suenan todas, qué voces las tocan.
SECCIONES = ["intro", "A", "B", "solo", "puente", "final"]
CAPAS = {
    "puente": ["melodia", "acordes", "bajo", "coro"],
    "final": ["melodia", "acordes", "bajo", "platillo", "arpegio", "coro"],
}
# Cada canción sortea una intro: en qué compás entra cada voz. "tenidos" es cuántos compases
# suenan los acordes sin ritmo.
INTROS = {
    "capas": {"acordes": 1, "platillo": 2, "bajo": 3, "melodia": 3},
    "motivo": {"melodia": 1, "acordes": 1, "tenidos": 4, "bajo": 3, "platillo": 3},
}
# Fuerza de cada sección de una canción; el clímax es la última A.
DINAMICA = {"intro": 0.65, "A": 0.75, "B": 0.9, "solo": 0.85, "puente": 0.4, "final": 0.55,
            "climax": 1}
FORMA_CANCION = ["intro", "A", "A", "B", "A", "solo", "solo", "puente", "A", "B", "A", "final"]
APROXIMACION = "aproximacion"  # en el bajo: nota vecina de la fundamental siguiente


@dataclass(frozen=True)
class Percusion:
    """Una pieza de percusión que añade el estilo."""
    patrones: list  # (pulso, fuerza)
    frecuencia: float  # Hz


@dataclass(frozen=True)
class Arreglo:
    """Una manera de tocar las canciones del estilo; lo que no indica queda como en él."""
    nombre: str
    voces: dict  # voz -> instrumentos
    patrones: dict  # pieza -> el de las A y el de la B y el puente
    fuertes: list  # secciones que usan voces_fuertes y el patrón de la B
    voces_fuertes: dict
    callan: list  # voces que no suenan en la primera A
    novedades: list  # entre las que se sortea lo que añade la última A
    segunda: dict  # patrón e instrumentos de la segunda guitarra
    tempo: list = None  # el suyo, si no es el del estilo
    cantantes: list = None  # los suyos, si no son los del estilo


@dataclass(frozen=True)
class Estilo:
    """Vocabulario del que sortea cada pieza. Los tiempos van en pulsos."""
    # modo -> progresiones, de cuatro compases o de doce; un grado de la escala por compás, desde 0
    progresiones: dict
    tempo: list  # mínimo y máximo, en pulsos por minuto
    tonos: list  # grados sobre la fundamental que la melodía trata como del acorde
    voces_acorde: list  # los que toca el acompañamiento
    # Cada célula dura dos pulsos: empieza en tiempo fuerte y dos llenan un compás.
    celulas: list
    pesos_celulas: list
    prob_silencio: float
    # Cada voz elige un patrón para las secciones A y otro para la B.
    acordes: list  # (pulso, duración)
    bajo: list  # (pulso, duración, grados sobre la fundamental: 4 es la quinta)
    bombo: list
    caja: list
    platillo: list
    arpegio: list  # (pulso, nota del acorde contando desde la más grave)
    arpegio_inicial: bool = False  # si el arpegio suena también en la primera A
    cantantes: list = field(default_factory=list)  # voces entre las que elige la semilla
    caracter: bool = True  # si la semilla cambia el color de cada instrumento
    blues: bool = False  # séptimas de dominante, notas de blues y frases con aire
    caja_debil: float = 0.7  # fuerza de los golpes de caja fuera del pulso
    formas: list = field(default_factory=lambda: [FORMA_CANCION])  # cada canción sortea una
    subida: int = 0  # semitonos que sube la canción en su última A
    transiciones: bool = False  # si prepara los cambios de sección de una canción
    arreglos: list = field(default_factory=list)  # cada canción sortea uno, si los hay
    formaciones: bool = False  # si los arreglos solo dicen quién toca: valen en la pieza corta
    intros: dict = field(default_factory=lambda: INTROS)
    capas: dict = field(default_factory=lambda: CAPAS)
    dinamica: dict = field(default_factory=lambda: DINAMICA)
    percusion: dict = field(default_factory=dict)  # nombre -> Percusion
    swing: float = 0.5  # punto de la corchea en que cae la segunda semicorchea; 0.5 es recto

    @property
    def doce(self):
        """Si la música va en vueltas de doce compases."""
        return len(next(iter(self.progresiones.values()))[0]) == FRASES * COMPASES_POR_SECCION
