import argparse
import random
import re

from musica.archivos import cargar_estilo, estilos_disponibles
from musica.estilos import ESCALAS
from musica.listado import listar
from musica.melodia import componer_armonicos
from musica.mezcla import SAMPLERATE, a_int16, mezclar, mezclar_estereo
from musica.orquesta import SENOIDAL
from musica.pieza import VOCES, componer_pieza
from musica.plan import planificar
from musica.salida import comprobar_salida, guardar


def leer_duracion(texto):
    """Convierte "3:00", o los segundos, en segundos."""
    partes = re.fullmatch(r"(?:(\d+):(?=[0-5]\d$))?(\d+)", texto)
    duracion = int(partes[1] or 0) * 60 + int(partes[2]) if partes else 0
    if not 30 <= duracion <= 600:
        raise argparse.ArgumentTypeError("debe ser como 3:00, entre 0:30 y 10:00")
    return duracion


def main():
    parser = argparse.ArgumentParser(description="Genera música al azar.")
    parser.add_argument("--listar", action="store_true",
                        help="muestra los estilos y los instrumentos, y termina; con --estilo, "
                             "solo ese")
    parser.add_argument("--semilla", type=int, help="repite una pieza anterior")
    parser.add_argument("--estilo",
                        help=f"{', '.join(estilos_disponibles())}, o la ruta de un archivo .toml; "
                             "por defecto, pop")
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala, entre las del estilo, o la serie armónica del programa "
                             "original; por defecto, al azar")
    parser.add_argument("--voces", nargs="+", choices=VOCES,
                        help="voces que suenan; por defecto, todas")
    parser.add_argument("--solista", help="instrumento de la melodía")
    parser.add_argument("--coro", action=argparse.BooleanOptionalAction,
                        help="añade o quita el coro celestial; por defecto, según el estilo")
    parser.add_argument("--cancion", action="store_true",
                        help="convierte la pieza en una canción larga")
    parser.add_argument("--duracion", type=leer_duracion, metavar="M:SS",
                        help="duración aproximada de la canción; no hace falta añadir --cancion")
    parser.add_argument("--intro", help="intro de la canción, entre las del estilo; "
                                        "por defecto, al azar")
    parser.add_argument("--salida", default="melodia_generada.wav",
                        help="archivo de salida: .wav, .flac, .ogg o .mp3")
    args = parser.parse_args()
    if args.listar:
        print(listar(args.estilo))
        return
    try:
        comprobar_salida(args.salida)
    except ValueError as error:
        parser.error(str(error))
    if args.modo == "armonicos" and (args.estilo or args.voces or args.solista
                                     or args.coro or args.cancion or args.duracion):
        parser.error("--modo armonicos solo admite --semilla y --salida")

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        pista = mezclar(componer_armonicos(rng), {"senoidal": SENOIDAL})
    else:
        nombre = args.estilo or "pop"
        try:
            estilo, orquesta = cargar_estilo(nombre, args.solista, args.coro)
        except (OSError, ValueError) as error:  # incluye los errores de sintaxis TOML
            parser.error(f"no se pudo usar el estilo {nombre}: {error}")
        if args.modo not in (None, *estilo.progresiones):
            parser.error(f"ese estilo solo admite los modos: {', '.join(estilo.progresiones)}")
        if args.intro and not (args.cancion or args.duracion):
            parser.error("--intro necesita --cancion o --duracion")
        if args.intro and args.intro not in estilo.intros:
            parser.error(f"ese estilo tiene las intros: {', '.join(estilo.intros)}")
        plan = planificar(rng, estilo, args.modo, args.cancion, args.duracion, args.intro)
        voces = args.voces or list(VOCES)
        if args.coro:
            voces = voces + ["coro"]
        partitura = componer_pieza(rng, plan, orquesta, voces)
        if not partitura:
            parser.error("ninguna de las voces pedidas tiene instrumento en ese estilo")
        print(plan)
        pista = mezclar_estereo(partitura, orquesta.instrumentos)
    guardar(args.salida, SAMPLERATE, a_int16(pista))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
