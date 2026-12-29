import argparse
import random
from pathlib import Path

from scipy.io.wavfile import write

from musica.estilos import ESCALAS, ESTILOS
from musica.melodia import componer_armonicos
from musica.mezcla import SAMPLERATE, a_int16, mezclar, mezclar_estereo
from musica.orquesta import SENOIDAL, cargar_orquesta
from musica.pieza import VOCES, componer_pieza
from musica.plan import planificar

CARPETA_INSTRUMENTOS = Path(__file__).parent / "instrumentos"


def main():
    parser = argparse.ArgumentParser(description="Genera música al azar en WAV.")
    parser.add_argument("--semilla", type=int, help="repite una pieza anterior")
    parser.add_argument("--estilo", choices=ESTILOS, help="por defecto, pop")
    parser.add_argument("--modo", choices=[*ESCALAS, "armonicos"],
                        help="escala, entre las del estilo, o la serie armónica del programa "
                             "original; por defecto, al azar")
    parser.add_argument("--voces", nargs="+", choices=VOCES,
                        help="voces que suenan; por defecto, todas")
    parser.add_argument("--solista", help="instrumento de la melodía, de los que hay en el archivo")
    parser.add_argument("--coro", action=argparse.BooleanOptionalAction,
                        help="añade o quita el coro celestial; por defecto, según el estilo")
    parser.add_argument("--instrumentos", metavar="ARCHIVO",
                        help="archivo de instrumentos; por defecto, el del estilo")
    parser.add_argument("--salida", default="melodia_generada.wav", help="archivo WAV de salida")
    args = parser.parse_args()
    if args.modo == "armonicos" and (args.estilo or args.voces or args.solista
                                     or args.coro or args.instrumentos):
        parser.error("--modo armonicos no admite --estilo, --voces, --solista, --coro "
                     "ni --instrumentos")
    estilo = ESTILOS[args.estilo or "pop"]
    if args.modo not in (None, "armonicos", *estilo.progresiones):
        parser.error(f"ese estilo solo admite los modos: {', '.join(estilo.progresiones)}")

    semilla = args.semilla if args.semilla is not None else random.randrange(2**32)
    rng = random.Random(semilla)
    if args.modo == "armonicos":
        pista = mezclar(componer_armonicos(rng), {"senoidal": SENOIDAL})
    else:
        ruta = args.instrumentos or CARPETA_INSTRUMENTOS / estilo.instrumentos
        try:
            orquesta = cargar_orquesta(ruta, args.solista, args.coro)
        except (OSError, ValueError) as error:  # incluye los errores de sintaxis TOML
            parser.error(f"no se pudo usar {ruta}: {error}")
        plan = planificar(rng, args.modo, estilo)
        voces = args.voces or list(VOCES)
        if args.coro:
            voces = voces + ["coro"]
        partitura = componer_pieza(rng, plan, orquesta, voces)
        if not partitura:
            parser.error(f"ninguna de las voces pedidas tiene instrumento en {ruta}")
        print(plan)
        pista = mezclar_estereo(partitura, orquesta.instrumentos)
    write(args.salida, SAMPLERATE, a_int16(pista))
    print(f"Archivo guardado como {args.salida} (semilla: {semilla})")


if __name__ == "__main__":
    main()
