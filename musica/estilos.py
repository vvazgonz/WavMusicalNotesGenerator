"""Escalas, forma y lo que define la música de un estilo."""

from dataclasses import dataclass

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
APROXIMACION = "aproximacion"  # en el bajo: nota vecina de la fundamental siguiente


@dataclass(frozen=True)
class Estilo:
    """Vocabulario del que sortea cada pieza. Los tiempos van en pulsos."""
    progresiones: dict  # modo -> progresiones; un grado de la escala por compás (0 es la tónica)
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
    caja_debil: float = 0.7  # fuerza de los golpes de caja fuera del pulso
    swing: float = 0.5  # punto de la corchea en que cae la segunda semicorchea; 0.5 es recto
