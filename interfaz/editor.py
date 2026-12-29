"""Cambios sobre un estilo: probarlos sin guardar, o guardarlos como un estilo propio."""

import copy
import json
import math
import os
import re
from functools import cache
from threading import Lock

from musica import archivos
from musica.comprobar import es_lista, es_numero, exigir
from musica.estilos import ESCALAS, ROMANOS
from musica.ondas import ONDAS
from musica.pieza import VOCES_ASIGNABLES

FIRMA = "hecha con la interfaz"  # en la primera línea de los que se pueden reemplazar
NOMBRE = r"[a-z0-9]+(-[a-z0-9]+)*"
NOMBRE_MAXIMO = 40
# Ajustes de un instrumento: mínimo y máximo que se aceptan.
LIMITES = {"volumen": (0, 3), "paneo": (-1, 1), "distorsion": (0, 1), "reverberacion": (0, 1),
           "catedral": (0, 1), "tremolo": (0, 1), "bombeo": (0, 1), "ataque": (0, 5),
           "decaimiento": (0, 5), "sostenido": (0, 1), "relajacion": (0, 10),
           "soltura": (0, 0.2), "nota_mas_aguda": (20, 20000)}
MUSICA = ["tempo", "swing", "prob_silencio"]
guardando = Lock()


# --- Lo que muestra el editor ----------------------------------------------

def en_lista(valor):
    return valor if isinstance(valor, list) else [valor] if valor else []


@cache
def percusiones_conocidas():
    """Las piezas de los estilos incluidos, con su instrumento y su timbre."""
    conocidas = {"percusion": {}, "instrumentos": {}, "timbres": {}}
    for nombre in archivos.estilos_incluidos():
        datos = archivos.resolver(nombre)
        for pieza, valores in datos["percusion"].items():
            instrumento = next(iter(en_lista(valores["instrumento"])), None)
            onda = datos["instrumentos"].get(instrumento, {}).get("onda")
            timbre = datos["timbres"].get(onda, {})
            if instrumento is None or "muestra" in timbre:  # la muestra no está en esta carpeta
                continue
            conocidas["percusion"].setdefault(pieza, {
                "instrumento": instrumento, "frecuencia": valores.get("frecuencia", 200)})
            conocidas["instrumentos"].setdefault(instrumento, datos["instrumentos"][instrumento])
            if timbre:
                conocidas["timbres"].setdefault(onda, timbre)
    return conocidas


def traer_percusion(datos, nombre):
    """Añade los instrumentos y timbres de otros estilos que usen las piezas nuevas."""
    estilo, conocidas = archivos.resolver(nombre), percusiones_conocidas()

    def traer(tabla, nombres):
        faltan = {n: conocidas[tabla][n] for n in nombres
                  if n in conocidas[tabla] and n not in estilo[tabla]}
        if faltan:
            datos[tabla] = juntar(faltan, datos.get(tabla, {}))

    traer("instrumentos", [instrumento for pieza in datos.get("percusion", {}).values()
                           for instrumento in en_lista(pieza.get("instrumento"))])
    traer("timbres", [ajustes.get("onda") for ajustes in datos.get("instrumentos", {}).values()])
    return datos


def visibles(instrumento):
    return {campo: instrumento[campo] for campo in ("onda", *LIMITES) if campo in instrumento}


def describir_estilo(nombre):
    """Lo que se puede cambiar de un estilo, con todo lo que hereda."""
    datos = archivos.resolver(nombre)
    estilo, _ = archivos.montar_estilo(copy.deepcopy(datos))
    voces = {voz: en_lista(datos["voces"].get(voz)) for voz in VOCES_ASIGNABLES}
    return {
        "nombre": nombre,
        "propio": se_puede_reemplazar(nombre),
        "voces": voces,
        "percusion": {pieza: en_lista(valores["instrumento"])
                      for pieza, valores in datos["percusion"].items()},
        "ritmos": {pieza: datos["patrones"].get(pieza, []) for pieza in archivos.PATRONES}
                  | {pieza: valores["patrones"] for pieza, valores in datos["percusion"].items()},
        "progresiones": datos["progresiones"],
        "romanos": ROMANOS,
        "notas_acorde": len(estilo.voces_acorde),
        "frecuencias": {},  # solo de las piezas que se añadan
        "percusiones": percusiones_conocidas()["percusion"],
        "prestados": {instrumento: visibles(valores) for instrumento, valores
                      in percusiones_conocidas()["instrumentos"].items()},
        "instrumentos": {instrumento: visibles(valores)
                         for instrumento, valores in datos["instrumentos"].items()},
        "musica": {"tempo": list(estilo.tempo), "swing": estilo.swing,
                   "prob_silencio": estilo.prob_silencio, "subida": estilo.subida},
        "ondas": sorted({*ONDAS, *datos["timbres"]}),
    }


# --- Cambios ---------------------------------------------------------------

def tabla(datos, clave):
    valor = datos.get(clave, {})
    exigir(isinstance(valor, dict), clave, "una tabla")
    return valor


def leer_instrumentos(voz, nombres):
    exigir(es_lista(nombres, lambda nombre: isinstance(nombre, str), 0), voz,
           "una lista de instrumentos")
    return nombres[0] if len(nombres) == 1 else nombres or ""


def exigir_nombre(nombre):
    exigir(re.fullmatch(r"\w{1,40}", nombre, re.ASCII), nombre, "un nombre de letras y números")


def leer_ajustes(nombre, ajustes):
    exigir_nombre(nombre)
    exigir(isinstance(ajustes, dict), nombre, "una tabla de ajustes")
    for campo, valor in ajustes.items():
        if campo in ("onda", "base"):
            exigir(isinstance(valor, str), f"{campo} de {nombre}", "un nombre")
        else:
            exigir(campo in LIMITES, campo, f"un ajuste; hay: {', '.join(LIMITES)}")
            minimo, maximo = LIMITES[campo]
            exigir(es_numero(valor, minimo, maximo), f"{campo} de {nombre}",
                   f"un número de {minimo} a {maximo}")
    return ajustes


def leer_percusion(cambios):
    """Junta los instrumentos, ritmos y frecuencias, que la página envía por separado."""
    percusion = {}
    for clave, campo in (("percusion", "instrumento"), ("ritmos", "patrones"),
                         ("frecuencias", "frecuencia")):
        for pieza, valor in tabla(cambios, clave).items():
            if clave == "ritmos" and pieza in archivos.PATRONES:
                continue
            exigir_nombre(pieza)
            valor = leer_instrumentos(pieza, valor) if clave == "percusion" else valor
            percusion.setdefault(pieza, {})[campo] = valor
    return percusion


def leer_cambios(cambios):
    """Pasa lo que envía la página a la forma de un estilo TOML; el resto lo valida archivos."""
    exigir(isinstance(cambios, dict), "cambios", "una tabla")
    musica = dict(tabla(cambios, "musica"))
    subida = musica.pop("subida", None)
    if sobran := [campo for campo in musica if campo not in MUSICA]:
        raise ValueError(f"no se puede cambiar: {', '.join(sobran)}")
    propios = {
        "musica": musica,
        "cancion": {} if subida is None else {"subida": subida},
        "patrones": {pieza: patrones for pieza, patrones in tabla(cambios, "ritmos").items()
                     if pieza in archivos.PATRONES},
        "progresiones": tabla(cambios, "progresiones"),
        "percusion": leer_percusion(cambios),
        "instrumentos": {nombre: leer_ajustes(nombre, ajustes)
                         for nombre, ajustes in tabla(cambios, "instrumentos").items()},
        "voces": {voz: leer_instrumentos(voz, nombres)
                  for voz, nombres in tabla(cambios, "voces").items()},
    }
    if ajenas := [voz for voz in propios["voces"] if voz not in VOCES_ASIGNABLES]:
        raise ValueError(f"no existe la voz {', '.join(ajenas)}")
    if ajenos := [modo for modo in propios["progresiones"] if modo not in ESCALAS]:
        raise ValueError(f"no existe el modo {', '.join(ajenos)}; hay: {', '.join(ESCALAS)}")
    return {nombre: valores for nombre, valores in propios.items() if valores}


def juntar(unos, otros):
    """Los segundos mandan; las tablas que comparten se juntan."""
    juntos = dict(unos)
    for clave, valor in otros.items():
        ambos = isinstance(juntos.get(clave), dict) and isinstance(valor, dict)
        juntos[clave] = juntar(juntos[clave], valor) if ambos else valor
    return juntos


def modificar(nombre, cambios):
    """Datos del estilo cambiado: un propio se amplía, y uno incluido sirve de base."""
    if nombre not in archivos.estilos_disponibles():
        raise ValueError(f"no existe el estilo {nombre!r}")
    partida = {"base": nombre}
    if nombre in archivos.estilos_propios():
        partida = archivos.leer_toml(archivos.ruta_de(nombre), sueltas=("base", "mezcla"))
    return traer_percusion(juntar(partida, leer_cambios(cambios)), nombre)


def montar(datos):
    return archivos.montar_estilo(archivos.completar(copy.deepcopy(datos),
                                                     archivos.CARPETA_PROPIOS))


def cargar_modificado(nombre, cambios):
    return montar(modificar(nombre, cambios))


# --- Guardado --------------------------------------------------------------

def valor_toml(valor):
    if isinstance(valor, dict):
        return "{ " + ", ".join(f"{clave_toml(c)} = {valor_toml(v)}"
                                for c, v in valor.items()) + " }"
    if isinstance(valor, list):
        return "[" + ", ".join(map(valor_toml, valor)) + "]"
    if isinstance(valor, str):  # TOML escapa los textos como JSON, salvo el carácter 127
        return json.dumps(valor, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, float) and not math.isfinite(valor):
        raise ValueError("los números deben ser finitos")
    return repr(valor)


def clave_toml(clave):
    return clave if re.fullmatch(r"[\w-]+", clave, re.ASCII) else valor_toml(clave)


def escribir_toml(datos, camino=()):
    """Los valores de cada tabla y, después, las tablas que contiene."""
    valores = {clave: valor for clave, valor in datos.items() if not isinstance(valor, dict)}
    texto = ""
    if valores:
        if camino:
            texto += f"\n[{'.'.join(map(clave_toml, camino))}]\n"
        texto += "".join(f"{clave_toml(c)} = {valor_toml(v)}\n" for c, v in valores.items())
    for clave, valor in datos.items():
        if isinstance(valor, dict):
            texto += escribir_toml(valor, (*camino, clave))
    return texto


def se_puede_reemplazar(nombre):
    """Solo los guardados desde aquí: uno escrito a mano perdería sus comentarios."""
    if nombre not in archivos.estilos_propios():
        return False
    with open(archivos.ruta_de(nombre), encoding="utf-8") as archivo:
        return FIRMA in archivo.readline()


def guardar_estilo(origen, cambios, nombre, reemplazar=False):
    exigir(isinstance(nombre, str) and re.fullmatch(NOMBRE, nombre)
           and len(nombre) <= NOMBRE_MAXIMO, "nombre",
           f"un texto de hasta {NOMBRE_MAXIMO} letras sin acentos, números y guiones")
    with guardando:
        if nombre in archivos.estilos_incluidos():
            raise ValueError(f"'{nombre}' es un estilo del programa; elige otro nombre")
        if nombre in archivos.estilos_propios() and not (reemplazar
                                                          and se_puede_reemplazar(nombre)):
            raise ValueError(f"ya tienes un estilo llamado '{nombre}'; elige otro nombre")
        datos = modificar(origen, cambios)
        montar(datos)  # si algo está mal, falla antes de escribir
        texto = (f"# Variación de {datos.get('base', origen)}, {FIRMA}.\n\n"
                 + escribir_toml(datos).lstrip("\n"))
        archivos.CARPETA_PROPIOS.mkdir(exist_ok=True)
        ruta = archivos.CARPETA_PROPIOS / f"{nombre}.toml"
        provisional = ruta.with_suffix(".tmp")
        provisional.write_text(texto, encoding="utf-8")
        os.replace(provisional, ruta)
    return nombre
