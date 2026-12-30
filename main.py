import argparse
import random
import re

from musica.album import elegir_canciones, enlazar
from musica.archivos import cargar_estilo, estilos_disponibles
from musica.estilos import ESCALAS
from musica.listado import listar
from musica.melodia import componer_armonicos
from musica.mezcla import SAMPLERATE, a_int16, mezclar, mezclar_estereo
from musica.orquesta import SENOIDAL
from musica.pieza import VOCES_PEDIBLES, componer_pieza
from musica.plan import planificar
from musica.salida import comprobar_salida, guardar, guardar_por_partes
from musica.vueltas import avisar_duracion


def leer_duracion(texto):
    """Convierte "3:00", o los segundos, en segundos."""
    partes = re.fullmatch(r"(?:(\d+):(?=[0-5]\d$))?(\d+)", texto)
    duracion = int(partes[1] or 0) * 60 + int(partes[2]) if partes else 0
    if not 30 <= duracion <= 600:
        raise argparse.ArgumentTypeError("debe ser como 3:00, entre 0:30 y 10:00")
    return duracion


def leer_canciones(texto):
    if not texto.isdecimal() or not 2 <= int(texto) <= 20:
        raise argparse.ArgumentTypeError("debe ser un número de canciones, de 2 a 20")
    return int(texto)


def leer_forma(texto):
    if not texto.isdecimal() or not int(texto):
        raise argparse.ArgumentTypeError("debe ser el número de una forma, desde 1")
    return int(texto)


def leer_fundido(texto):
    if not re.fullmatch(r"\d+(\.\d+)?", texto) or float(texto) > 8:
        raise argparse.ArgumentTypeError("debe ser un número de segundos, de 0 a 8")
    return float(texto)


def crear_album(args, semilla, estilos, voces):
    canciones = elegir_canciones(semilla, args.album, estilos, args.modo, args.duracion)
    for cancion in canciones:
        if not cancion.componer(voces):
            raise ValueError("ninguna de las voces pedidas tiene instrumento en el estilo "
                             f"{cancion.nombre_estilo}")
    muestras = 0

    def partes():
        nonlocal muestras
        for numero, (cancion, audio) in enumerate(enlazar(canciones, voces, args.fundido), 1):
            minutos, segundos = divmod(muestras // SAMPLERATE, 60)
            print(f"{numero:2}. {minutos}:{segundos:02}  {cancion.nombre_estilo}, "
                  f"semilla {cancion.semilla}: {cancion.plan.tonalidad()}, "
                  f"forma {cancion.plan.numero_forma}, "
                  f"intro {cancion.plan.intro or 'ninguna'}"
                  + (f", arreglo {cancion.plan.arreglo.nombre}" if cancion.plan.arreglo else ""),
                  flush=True)
            muestras += len(audio)
            if aviso := avisar_duracion(cancion.plan, args.duracion, len(audio) / SAMPLERATE):
                print(f"    {aviso}", flush=True)
            yield audio

    guardar_por_partes(args.salida, SAMPLERATE, partes())
    minutos, segundos = divmod(muestras // SAMPLERATE, 60)
    print(f"Álbum de {minutos}:{segundos:02} guardado como {args.salida} (semilla: {semilla})")


def main():
    parser = argparse.ArgumentParser(description="Genera música al azar.")
    parser.add_argument("--listar", action="store_true",
                        help="muestra los estilos y los instrumentos, y termina; con --estilo, "
                             "solo ese")
    parser.add_argument("--semilla", type=int, help="repite una pieza anterior")
    parser.add_argument("--estilo", nargs="+",
                        help=f"{', '.join(estilos_disponibles())}, o la ruta de un archivo .toml; "
                             "por defecto, pop; un álbum puede alternar varios")
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala, entre las del estilo, o la serie armónica del programa "
                             "original; por defecto, al azar")
    parser.add_argument("--voces", nargs="+", choices=VOCES_PEDIBLES,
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
    parser.add_argument("--forma", type=leer_forma, metavar="N",
                        help="número de la forma de la canción, entre las del estilo "
                             "(--listar las muestra); por defecto, al azar")
    parser.add_argument("--album", type=leer_canciones, metavar="N",
                        help="enlaza N canciones distintas en un solo archivo; --duracion es "
                             "la de cada una")
    parser.add_argument("--fundido", type=leer_fundido, metavar="S",
                        help="segundos que se solapan las canciones del álbum; por defecto, 2")
    parser.add_argument("--salida",
                        help="archivo de salida: .wav, .flac, .ogg o .mp3; por defecto, "
                             "melodia_generada.wav, o album.wav con --album")
    args = parser.parse_args()
    if args.listar:
        print(listar(args.estilo))
        return
    args.salida = args.salida or ("album.wav" if args.album else "melodia_generada.wav")
    try:
        comprobar_salida(args.salida)
    except ValueError as error:
        parser.error(str(error))
    if args.modo == "armonicos" and (args.estilo or args.voces or args.solista
                                     or args.coro or args.cancion or args.duracion
                                     or args.album or args.forma):
        parser.error("--modo armonicos solo admite --semilla y --salida")

    if args.fundido is not None and not args.album:
        parser.error("--fundido necesita --album")
    if args.album and args.intro:
        parser.error("--intro no se puede usar con --album: cada canción sortea la suya")
    if args.album and args.forma:
        parser.error("--forma no se puede usar con --album: cada canción sortea la suya")
    nombres = args.estilo or ["pop"]
    if len(nombres) > 1 and not args.album:
        parser.error("solo se pueden indicar varios estilos con --album")
    args.fundido = 2 if args.fundido is None else args.fundido

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        pista = mezclar(componer_armonicos(rng), {"senoidal": SENOIDAL})
    else:
        estilos = []
        for nombre in nombres:
            try:
                estilo, orquesta = cargar_estilo(nombre, args.solista, args.coro)
            except (OSError, ValueError) as error:  # incluye los errores de sintaxis TOML
                parser.error(f"no se pudo usar el estilo {nombre}: {error}")
            if args.modo not in (None, *estilo.progresiones):
                parser.error(f"el estilo {nombre} solo admite los modos: "
                             f"{', '.join(estilo.progresiones)}")
            estilos.append((nombre, estilo, orquesta))
        voces = args.voces or list(VOCES_PEDIBLES)
        if args.coro:
            voces = voces + ["coro"]
        if args.album:
            try:
                crear_album(args, semilla, estilos, voces)
            except ValueError as error:
                parser.error(str(error))
            return
        if args.intro and not (args.cancion or args.duracion):
            parser.error("--intro necesita --cancion o --duracion")
        if args.intro and args.intro not in estilo.intros:
            parser.error(f"ese estilo tiene las intros: {', '.join(estilo.intros)}")
        if args.forma and not (args.cancion or args.duracion):
            parser.error("--forma necesita --cancion o --duracion")
        if args.forma and args.forma > len(estilo.formas):
            parser.error(f"no existe la forma {args.forma}: ese estilo tiene "
                         f"{len(estilo.formas)}")
        plan = planificar(rng, estilo, args.modo, args.cancion, args.duracion, args.intro,
                          args.forma)
        partitura = componer_pieza(rng, plan, orquesta, voces)
        if not partitura:
            parser.error("ninguna de las voces pedidas tiene instrumento en ese estilo")
        print(plan)
        pista = mezclar_estereo(partitura, orquesta.instrumentos)
        if aviso := avisar_duracion(plan, args.duracion, len(pista) / SAMPLERATE):
            print(aviso)
    guardar(args.salida, SAMPLERATE, a_int16(pista))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
