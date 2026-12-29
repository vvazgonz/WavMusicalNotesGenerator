"""Escalas, forma y vocabulario musical de cada estilo."""

from dataclasses import dataclass, replace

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
FORMA = "AABA"
APROXIMACION = "aproximación"  # en el bajo: nota vecina de la fundamental siguiente


@dataclass(frozen=True)
class Estilo:
    """Vocabulario del que sortea cada pieza. Los tiempos van en pulsos."""
    instrumentos: str  # archivo por defecto, en la carpeta instrumentos
    progresiones: dict  # modo -> progresiones; un grado de la escala por compás (0 es la tónica)
    tempo: tuple
    tonos: tuple  # grados sobre la fundamental que la melodía trata como del acorde
    voces_acorde: tuple  # los que toca el acompañamiento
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
    arpegio: tuple = ()  # (pulso, nota del acorde contando desde la más grave)
    caja_debil: float = 0.7  # fuerza de los golpes de caja fuera del pulso
    swing: float = 0.5  # punto de la corchea en que cae la segunda semicorchea; 0.5 es recto


CORCHEAS = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]

ESTILOS = {
    "pop": Estilo(
        instrumentos="pop.toml",
        progresiones={
            "mayor": [[0, 4, 5, 3], [0, 5, 3, 4], [0, 3, 1, 4], [5, 3, 0, 4]],
            "menor": [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 4], [0, 5, 3, 4]],
        },
        tempo=(84, 126),
        tonos=(0, 2, 4),
        voces_acorde=(0, 2, 4),
        celulas=[[1, 1], [0.5, 0.5, 1], [1, 0.5, 0.5], [1.5, 0.5], [0.5, 0.5, 0.5, 0.5], [2]],
        pesos_celulas=[4, 3, 3, 2, 2, 1],
        prob_silencio=0.12,
        acordes=[[(0, 4)], [(0, 2), (2, 2)], [(0, 1.5), (1.5, 2.5)], [(1, 1), (3, 1)]],
        bajo=[
            [(0, 2, 0), (2, 2, 4)],
            [(0, 1.5, 0), (1.5, 0.5, 0), (2, 1, 4), (3, 1, 0)],
            [(0, 1, 0), (1, 1, 0), (2, 1, 4), (3, 1, 7)],
        ],
        bombo=[[0, 2], [0, 2, 2.5], [0, 1.5, 2]],
        caja=[[1, 3]],
        platillo=[CORCHEAS, [0, 1, 2, 3]],
    ),
    # Inspirado en el jazz-funk francés de los 70, como el de Cortex.
    "jazz-funk": Estilo(
        instrumentos="jazz_funk.toml",
        progresiones={
            "dorico": [[0, 3, 0, 3], [0, 1, 2, 1], [0, 6, 3, 0], [2, 1, 0, 3]],
            "eolico": [[0, 5, 0, 5], [0, 3, 6, 2], [5, 4, 0, 0], [0, 5, 3, 4]],
        },
        tempo=(86, 104),
        tonos=(0, 2, 4, 6),
        voces_acorde=(2, 4, 6, 8),  # tercera, quinta, séptima y novena; la fundamental va al bajo
        celulas=[[0.75, 0.25, 1], [0.75, 0.75, 0.5], [0.5, 0.5, 1], [0.5, 0.5, 0.5, 0.5],
                 [0.25, 0.25, 0.5, 1], [1.5, 0.5], [2]],
        pesos_celulas=[3, 4, 3, 2, 2, 3, 2],
        prob_silencio=0.18,
        acordes=[
            [(0, 1.5), (1.75, 0.75), (2.75, 1.25)],
            [(0, 0.5), (0.75, 1.75), (2.5, 1.5)],
            [(0, 0.75), (1.5, 0.75), (2.25, 1.75)],
            [(0, 2.5), (2.5, 1.5)],
        ],
        bajo=[
            [(0, 0.75, 0), (0.75, 0.5, 0), (1.5, 0.5, 7), (2.5, 0.5, 4), (3, 0.5, 6),
             (3.5, 0.5, APROXIMACION)],
            [(0, 1, 0), (1.5, 0.25, 0), (1.75, 0.75, 7), (2.5, 0.5, 6), (3, 0.5, 4),
             (3.5, 0.5, APROXIMACION)],
            [(0, 0.5, 0), (0.75, 0.75, 4), (1.75, 0.75, 6), (2.75, 0.75, 0),
             (3.5, 0.5, APROXIMACION)],
        ],
        bombo=[[0, 0.75, 2.5], [0, 1.75, 2.5], [0, 2.25, 2.5]],
        caja=[[1, 1.75, 2.25, 3], [1, 3, 3.75], [1, 2.25, 3, 3.75]],
        platillo=[CORCHEAS, [i / 4 for i in range(16)]],
        caja_debil=0.3,
        swing=0.56,
    ),
    "electro-jazz": Estilo(
        instrumentos="electro_jazz.toml",
        progresiones={
            "dorico": [[0, 3, 0, 3], [0, 1, 2, 1], [0, 0, 3, 3], [0, 6, 3, 0]],
            "eolico": [[0, 5, 0, 5], [0, 0, 5, 6], [0, 3, 6, 2], [5, 6, 0, 0]],
        },
        tempo=(112, 124),
        tonos=(0, 2, 4, 6),
        voces_acorde=(2, 4, 6, 8),
        celulas=[[0.75, 0.75, 0.5], [0.5, 0.5, 1], [0.5, 0.5, 0.5, 0.5], [1.5, 0.5],
                 [0.75, 1.25], [2]],
        pesos_celulas=[4, 3, 2, 3, 3, 2],
        prob_silencio=0.22,
        acordes=[
            [(0, 0.5), (0.75, 0.5), (1.5, 0.75), (3.5, 0.5)],
            [(0.5, 0.5), (1.5, 0.5), (2.5, 0.5), (3.5, 0.5)],
            [(0, 1.5), (1.75, 0.5), (2.5, 1.5)],
        ],
        bajo=[
            [(0, 0.5, 0), (0.75, 0.25, 0), (1.5, 0.5, 7), (2.5, 0.5, 4), (3.25, 0.25, 6),
             (3.5, 0.5, APROXIMACION)],
            [(0.5, 0.5, 0), (1.5, 0.5, 0), (2.5, 0.5, 7), (3.5, 0.5, APROXIMACION)],
            [(0, 0.75, 0), (1.5, 0.25, 6), (1.75, 0.5, 7), (2.75, 0.5, 0),
             (3.5, 0.5, APROXIMACION)],
        ],
        bombo=[[0, 1, 2, 3], [0, 1, 2, 3, 3.75], [0, 0.75, 2, 2.75]],
        caja=[[1, 3]],
        platillo=[[0.5, 1.5, 2.5, 3.5], [i / 4 for i in range(16)]],
        arpegio=(
            [(i / 4, nota) for i, nota in enumerate([0, 2, 1, 3] * 4)],
            [(0, 0), (0.75, 1), (1.5, 2), (2.25, 3), (3, 2), (3.5, 1)],
            [(0.25, 3), (0.5, 2), (1.25, 1), (1.5, 0), (2.25, 3), (2.5, 2), (3.25, 1), (3.5, 0)],
        ),
        swing=0.54,
    ),
}


def unir(unos, otros):
    """Junta dos listas de patrones sin repetir los que comparten."""
    return unos + [patron for patron in otros if patron not in unos]


def mezclar_estilos(funk, electro):
    """El fraseo y la caja del funk con los sintetizadores y el bombo de la electrónica."""
    return replace(
        funk,
        instrumentos="electro_funk.toml",
        progresiones={modo: unir(funk.progresiones[modo], electro.progresiones[modo])
                      for modo in funk.progresiones},
        tempo=(100, 114),
        acordes=unir(funk.acordes, electro.acordes),
        bajo=unir(funk.bajo, electro.bajo),
        bombo=unir(funk.bombo, electro.bombo),
        platillo=unir(funk.platillo, electro.platillo),
        arpegio=electro.arpegio,
    )


ESTILOS["electro-funk"] = mezclar_estilos(ESTILOS["jazz-funk"], ESTILOS["electro-jazz"])
# La misma música con la primera versión de los instrumentos, con saxofón.
ESTILOS["mezcla1"] = replace(ESTILOS["electro-funk"], instrumentos="mezcla1.toml")
