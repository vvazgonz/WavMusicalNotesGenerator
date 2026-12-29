"""Resumen de los estilos y los instrumentos disponibles."""

from .archivos import BIBLIOTECA, cargar_estilo, estilos_disponibles, leer_toml


def describir_estilo(nombre):
    try:
        estilo, orquesta = cargar_estilo(nombre)
    except (OSError, ValueError) as error:
        return f"  {nombre}\n    no se puede usar: {error}"
    comunes = leer_toml(BIBLIOTECA)["instrumentos"]
    propios = [instrumento for instrumento in orquesta.instrumentos if instrumento not in comunes]
    voces = [f"{voz}={'+'.join(nombres)}" for voz, nombres in orquesta.voces.items()]
    lineas = [f"modos: {', '.join(estilo.progresiones)}",
              f"tempo: {estilo.tempo[0]} a {estilo.tempo[1]}",
              f"voces: {', '.join(voces)}",
              f"intros: {', '.join(estilo.intros)}",
              *(f"forma {numero}: {'-'.join(forma)}"
                for numero, forma in enumerate(estilo.formas, 1))]
    if propios:
        lineas.append(f"instrumentos propios: {', '.join(propios)}")
    return "\n    ".join([f"  {nombre}", *lineas])


def listar(estilos=None):
    """Todos los estilos incluidos, o solo los indicados, y los instrumentos comunes."""
    nombres = estilos or estilos_disponibles()
    instrumentos = ", ".join(leer_toml(BIBLIOTECA)["instrumentos"])
    return "\n".join(["Estilos (--estilo):", *map(describir_estilo, nombres), "",
                      "Instrumentos para cualquier estilo (--solista):", f"  {instrumentos}"])
