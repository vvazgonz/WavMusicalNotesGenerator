"""Lectura de los estilos: archivos TOML que heredan unos de otros."""

import re
import tomllib
from dataclasses import fields
from pathlib import Path

from .acompanamiento import BATERIA
from .arreglos import NOVEDADES
from .comprobar import es_lista, es_numero, exigir
from .estilos import (
    APROXIMACION, Arreglo, CAPAS, COMPASES_POR_SECCION, DINAMICA, ESCALAS, Estilo,
    FRASES, PULSOS_POR_COMPAS, Percusion, SECCIONES, VUELTAS,
)
from .ondas import ONDAS
from .orquesta import Orquesta, leer_instrumento
from .pieza import VOCES, VOCES_ASIGNABLES, VOCES_PEDIBLES
from .timbres import FUENTES, leer_timbre

PULSOS_POR_PATRON = 2 * PULSOS_POR_COMPAS  # un patrón dura uno o dos compases
CARPETA = Path(__file__).parent.parent
BIBLIOTECA = CARPETA / "instrumentos" / "biblioteca.toml"
CARPETA_ESTILOS = CARPETA / "estilos"
CARPETA_PROPIOS = CARPETA_ESTILOS / "propios"  # los que guarda la interfaz

PATRONES = ["acordes", "bajo", "bombo", "caja", "platillo", "arpegio"]
CANCION = ["forma", "subida", "transiciones", "arreglos", "formaciones", "intros", "capas",
           "dinamica"]
AJUSTES = [campo.name for campo in fields(Estilo)
           if campo.name not in ("progresiones", "percusion", "formas", *PATRONES, *CANCION)]
TABLAS = {"musica": AJUSTES, "progresiones": list(ESCALAS), "patrones": PATRONES,
          "percusion": None, "cancion": CANCION, "arreglos": None,
          "voces": VOCES_ASIGNABLES, "timbres": None, "instrumentos": None}
NUMERALES = ["i", "ii", "iii", "iv", "v", "vi", "vii"]


# --- Herencia --------------------------------------------------------------

def estilos_incluidos():
    return sorted(ruta.stem for ruta in CARPETA_ESTILOS.glob("*.toml"))


def estilos_propios():
    """Los que ha guardado el usuario; uno incluido con el mismo nombre tiene preferencia."""
    return sorted({ruta.stem for ruta in CARPETA_PROPIOS.glob("*.toml")} - {*estilos_incluidos()})


def estilos_disponibles():
    return estilos_incluidos() + estilos_propios()


def ruta_de(estilo):
    """Acepta el nombre de un estilo incluido o la ruta de un archivo .toml."""
    if estilo.endswith(".toml"):
        return Path(estilo)
    if estilo not in estilos_disponibles():
        raise ValueError(f"no existe el estilo '{estilo}'; hay: {', '.join(estilos_disponibles())}")
    carpeta = CARPETA_ESTILOS if estilo in estilos_incluidos() else CARPETA_PROPIOS
    return carpeta / f"{estilo}.toml"


def leer_toml(ruta, sueltas=()):
    with open(ruta, "rb") as archivo:
        datos = tomllib.load(archivo)
    for nombre, valor in datos.items():
        if nombre not in (*TABLAS, *sueltas):
            raise ValueError(f"no se reconoce '{nombre}'; hay: {', '.join((*sueltas, *TABLAS))}")
        if nombre != "base" and not isinstance(valor, dict):
            raise ValueError(f"'{nombre}' debe ser una tabla: [{nombre}]")
        permitidos = TABLAS.get(nombre)
        if permitidos and (sobran := [campo for campo in valor if campo not in permitidos]):
            raise ValueError(f"[{nombre}] no admite: {', '.join(sobran)}; "
                             f"hay: {', '.join(permitidos)}")
    return datos


def heredar(tabla, heredados, propios):
    """Completa cada elemento con su base o, si no la indica, con el heredado de igual nombre."""
    elementos = dict(heredados)
    for nombre, datos in propios.items():
        exigir(isinstance(datos, dict), nombre, f"una tabla: [{tabla}.{nombre}]")
        base = datos.get("base", nombre)
        if "base" in datos and base not in list(elementos):
            raise ValueError(f"'{nombre}' se basa en {base!r}, que no existe; "
                             f"hay: {', '.join(elementos)}")
        cambios = {campo: valor for campo, valor in datos.items() if campo != "base"}
        elementos[nombre] = elementos.get(base, {}) | cambios
    return elementos


def situar_timbres(timbres, carpeta):
    """Anota dónde buscar las muestras, y descarta lo heredado si cambia el tipo de timbre."""
    situados = {}
    for nombre, datos in timbres.items():
        exigir(isinstance(datos, dict), nombre, f"una tabla: [timbres.{nombre}]")
        exigir("carpeta" not in datos, nombre, "un timbre sin 'carpeta'; indícala en 'muestra'")
        situados[nombre] = datos | ({"carpeta": str(carpeta)} if "muestra" in datos else {})
    return situados


def heredar_timbres(heredados, propios):
    timbres = heredar("timbres", heredados, propios)
    for nombre, datos in propios.items():
        propias = [fuente for fuente in FUENTES if fuente in datos]
        if propias and "base" not in datos:
            timbres[nombre] = datos
        elif propias:
            sobran = [fuente for fuente in FUENTES if fuente not in propias]
            timbres[nombre] = {c: v for c, v in timbres[nombre].items() if c not in sobran}
    return timbres


def unir(unos, otros):
    """Junta dos tablas de listas sin repetir los elementos que comparten."""
    unidas = dict(unos)
    for clave, lista in otros.items():
        propia = unos.get(clave, [])
        unidas[clave] = propia + [elemento for elemento in lista if elemento not in propia]
    return unidas


def sumar_patrones(datos, mezcla, cadena):
    """Añade a las listas elegidas los elementos del otro estilo que aún no tienen."""
    if set(mezcla) != {"con", "sumar"} or not isinstance(mezcla["sumar"], list):
        raise ValueError("[mezcla] necesita 'con', un estilo, y 'sumar', una lista")
    sumables = ["progresiones", *PATRONES]
    for clave in mezcla["sumar"]:
        if clave not in sumables:
            raise ValueError(f"no se puede sumar {clave!r}; hay: {', '.join(sumables)}")
    otro = resolver(mezcla["con"], cadena)
    if "progresiones" in mezcla["sumar"]:
        datos["progresiones"] = unir(datos["progresiones"], otro["progresiones"])
    elegidos = {clave: lista for clave, lista in otro["patrones"].items()
                if clave in mezcla["sumar"]}
    datos["patrones"] = unir(datos["patrones"], elegidos)


def resolver(estilo, cadena=()):
    """Datos completos de un estilo, con todo lo que hereda."""
    if not isinstance(estilo, str):
        raise ValueError(f"{estilo!r} no es el nombre de un estilo")
    ruta = ruta_de(estilo)
    if ruta.resolve() in cadena:
        raise ValueError(f"'{estilo}' se hereda a sí mismo")
    cadena = (*cadena, ruta.resolve())
    return completar(leer_toml(ruta, sueltas=("base", "mezcla")), ruta.parent, cadena)


def completar(propios, carpeta, cadena=()):
    """Añade a los datos de un estilo todo lo que hereda; las muestras están en su carpeta."""
    if "base" in propios:
        datos = resolver(propios["base"], cadena)
    else:
        datos = {tabla: {} for tabla in TABLAS} | leer_toml(BIBLIOTECA)
        datos["timbres"] = situar_timbres(datos["timbres"], BIBLIOTECA.parent)
    if "mezcla" in propios:
        sumar_patrones(datos, propios["mezcla"], cadena)
    for tabla in ("capas", "dinamica"):
        if isinstance(propia := propios.get("cancion", {}).get(tabla), dict):
            propios["cancion"][tabla] = datos["cancion"].get(tabla, {}) | propia
    for tabla in ("musica", "progresiones", "patrones", "cancion", "voces"):
        datos[tabla] = datos[tabla] | propios.get(tabla, {})
    # Lo que el estilo define por su cuenta manda sobre los arreglos que hereda.
    con_patrones = [pieza for pieza, valores in propios.get("percusion", {}).items()
                    if isinstance(valores, dict) and "patrones" in valores]
    heredados = quitar_de_arreglos(datos["arreglos"], propios.get("voces", {}),
                                   [*propios.get("patrones", {}), *con_patrones])
    ajenos = {"tempo", "cantantes"} & set(propios.get("musica", {}))
    heredados = {nombre: {campo: valor for campo, valor in arreglo.items() if campo not in ajenos}
                 if isinstance(arreglo, dict) else arreglo
                 for nombre, arreglo in heredados.items()}
    datos["arreglos"] = heredados | {
        nombre: completar_arreglo(heredados.get(nombre), arreglo)
        for nombre, arreglo in propios.get("arreglos", {}).items()}
    datos["percusion"] = heredar("percusion", datos["percusion"], propios.get("percusion", {}))
    timbres = situar_timbres(propios.get("timbres", {}), carpeta)
    datos["timbres"] = heredar_timbres(datos["timbres"], timbres)
    datos["instrumentos"] = heredar("instrumentos", datos["instrumentos"],
                                    propios.get("instrumentos", {}))
    return datos


def completar_arreglo(heredado, propio):
    """Lo que un estilo cambia de un arreglo que hereda, con lo demás como estaba."""
    if not isinstance(heredado, dict) or not isinstance(propio, dict):
        return propio
    tablas = {tabla: heredado[tabla] | propio[tabla] for tabla in ("voces", "patrones")
              if isinstance(heredado.get(tabla), dict) and isinstance(propio.get(tabla), dict)}
    return heredado | propio | tablas


def quitar_de_arreglos(arreglos, voces, patrones):
    """Los arreglos sin esas voces ni esos patrones."""
    fuera = {"voces": voces, "voces_fuertes": voces, "patrones": patrones}
    return {nombre: arreglo | {
        tabla: {clave: valor for clave, valor in arreglo[tabla].items() if clave not in sobran}
        for tabla, sobran in fuera.items() if isinstance(arreglo.get(tabla), dict)}
        if isinstance(arreglo, dict) else arreglo for nombre, arreglo in arreglos.items()}


# --- Comprobación ----------------------------------------------------------

def es_grado(valor, maximo=14):
    return type(valor) is int and 1 <= valor <= maximo


def es_pulso(valor):
    return es_numero(valor, 0, PULSOS_POR_PATRON) and valor < PULSOS_POR_PATRON


def es_duracion(valor):
    return es_numero(valor, 0.05, PULSOS_POR_COMPAS)


def leer_progresion(modo, texto):
    """Convierte "i7 IV7" en grados; mayúsculas y añadidos son solo para quien lee."""
    grados = []
    for acorde in texto.split() if isinstance(texto, str) else []:
        numeral = re.match("[ivIV]*", acorde).group().lower()
        exigir(numeral in NUMERALES, f"{acorde} en {modo}",
               "un acorde en números romanos, como IV7")
        grados.append(NUMERALES.index(numeral))
    exigir(len(grados) in (COMPASES_POR_SECCION, FRASES * COMPASES_POR_SECCION), modo,
           f"una lista de textos con {COMPASES_POR_SECCION} acordes, como \"i7 IV7 i7 IV7\", "
           "o con los doce de una vuelta de blues")
    return grados


def leer_progresiones(datos):
    exigir(datos, "progresiones", "una tabla con al menos un modo")
    progresiones = {}
    for modo, textos in datos.items():
        exigir(isinstance(textos, list), modo, "una lista de progresiones")
        progresiones[modo] = [leer_progresion(modo, texto) for texto in textos]
        # La sección B necesita una progresión distinta de la A.
        de_doce = [len(p) > COMPASES_POR_SECCION for p in progresiones[modo]]
        exigir(progresiones[modo] and (all(de_doce) or any(
            p != progresiones[modo][0] for p in progresiones[modo])), modo,
               "una lista con al menos dos progresiones distintas, o una de doce acordes")
    exigir(len({len(p) for lista in progresiones.values() for p in lista}) == 1, "progresiones",
           "una tabla en la que todas tengan cuatro acordes, o todas doce")
    return progresiones


def leer_patrones(datos, notas_acorde):
    """Comprueba los patrones y pasa los grados, que se escriben desde 1, a contar desde 0."""
    def es_golpe_acorde(golpe):
        return (isinstance(golpe, list) and len(golpe) == 2
                and es_pulso(golpe[0]) and es_duracion(golpe[1]))

    def es_nota_bajo(nota):
        return (isinstance(nota, list) and len(nota) == 3 and es_golpe_acorde(nota[:2])
                and (nota[2] == APROXIMACION or es_grado(nota[2])))

    def es_nota_arpegio(nota):
        return (isinstance(nota, list) and len(nota) == 2
                and es_pulso(nota[0]) and es_grado(nota[1], notas_acorde))

    formas = {
        "acordes": (es_golpe_acorde, "[pulso, duración]"),
        "bajo": (es_nota_bajo, f"[pulso, duración, grado o \"{APROXIMACION}\"]"),
        "arpegio": (es_nota_arpegio, f"[pulso, nota de 1 a {notas_acorde}]"),
    }
    patrones = {"arpegio": []} | datos
    for clave in PATRONES:
        comprobar, forma = formas.get(clave, (es_pulso, "pulsos"))
        exigir(es_lista(patrones.get(clave), lambda patron: es_lista(patron, comprobar, 0),
                        minimo=0 if clave == "arpegio" else 1),
               clave, f"una lista de patrones, y cada patrón una lista de {forma}, "
                      f"con pulsos de 0 a menos de {PULSOS_POR_PATRON}")
    patrones["bajo"] = [[(p, d, g if g == APROXIMACION else g - 1) for p, d, g in patron]
                        for patron in patrones["bajo"]]
    patrones["arpegio"] = [[(p, nota - 1) for p, nota in patron] for patron in patrones["arpegio"]]
    return patrones


def leer_golpe(golpe):
    """Un pulso, o [pulso, fuerza]; sin fuerza, se acentúan los golpes a tiempo."""
    if isinstance(golpe, list):
        return tuple(golpe)
    return golpe, 0.7 if golpe % 1 else 1.0


def leer_percusion(datos):
    reservados = [*VOCES, *VOCES_ASIGNABLES, "tenidos"]
    campos = ["instrumento", "patrones", "frecuencia"]
    percusion = {}
    for nombre, pieza in datos.items():
        exigir(nombre not in reservados, nombre,
               "una percusión con otro nombre, porque ese ya se usa")
        if sobran := [campo for campo in pieza if campo not in campos]:
            raise ValueError(f"[percusion.{nombre}] no admite: {', '.join(sobran)}; "
                             f"hay: {', '.join(campos)}")
        if faltan := [campo for campo in campos[:2] if campo not in pieza]:
            raise ValueError(f"a [percusion.{nombre}] le falta: {', '.join(faltan)}")
        exigir(es_lista(pieza["patrones"], lambda patron: es_lista(patron, es_golpe, 0)),
               f"patrones de {nombre}",
               "una lista de patrones, y cada patrón una lista de pulsos o de [pulso, fuerza], "
               f"con pulsos de 0 a menos de {PULSOS_POR_PATRON} y fuerza de 0.05 a 1")
        frecuencia = pieza.get("frecuencia", 200)
        exigir(es_numero(frecuencia, 20, 10000), f"frecuencia de {nombre}",
               "un número de 20 a 10000")
        patrones = [[leer_golpe(golpe) for golpe in patron] for patron in pieza["patrones"]]
        percusion[nombre] = Percusion(patrones, frecuencia)
    return percusion


def leer_intros(intros, voces):
    exigir(isinstance(intros, dict) and intros, "intros", "una tabla con al menos una intro")
    for nombre, entradas in intros.items():
        exigir(isinstance(entradas, dict), nombre, f"una tabla: [cancion.intros.{nombre}]")
        for clave, compas in entradas.items():
            exigir(clave in voces or clave == "tenidos", clave,
                   f"una voz o 'tenidos'; hay: {', '.join(voces)}")
            exigir(type(compas) is int and 1 <= compas <= 32, f"{clave} en {nombre}",
                   "un número de compás, desde 1")
        exigir(1 in [compas for clave, compas in entradas.items() if clave != "tenidos"], nombre,
               "una intro en la que alguna voz entre en el compás 1")


def leer_formas(forma):
    """Las formas de la canción, siempre en lista; el estilo puede escribir una sola."""
    varias = isinstance(forma, list) and any(isinstance(parte, list) for parte in forma)
    formas = forma if varias else [forma]
    for numero, secciones in enumerate(formas, 1):
        exigir(es_lista(secciones, lambda nombre: nombre in SECCIONES) and "A" in secciones
               and len(secciones) <= 100, f"forma {numero}" if varias else "forma",
               f"una lista de secciones con al menos una A; hay: {', '.join(SECCIONES)}")
    exigir(len({"intro" in secciones for secciones in formas}) == 1, "forma",
           "una lista de formas en la que todas tengan intro, o ninguna")
    return formas


def leer_cancion(datos, percusion):
    """Comprueba las formas de la canción y completa las capas que no indica."""
    cancion = dict(datos)
    if "forma" in cancion:
        cancion["formas"] = leer_formas(cancion.pop("forma"))
    subida = cancion.get("subida", 0)
    exigir(type(subida) is int and 0 <= subida <= 6, "subida", "un número entero de 0 a 6")
    for clave in ("transiciones", "formaciones"):
        exigir(type(cancion.get(clave, False)) is bool, clave, "true o false")
    capas = cancion.get("capas", {})
    exigir(isinstance(capas, dict), "capas", "una tabla: [cancion.capas]")
    voces = [*VOCES_PEDIBLES, *BATERIA, "remate", *percusion]
    if "intros" in cancion:
        leer_intros(cancion["intros"], voces)
    exigir("intro" not in capas, "intro", "una de [cancion.intros], no de [cancion.capas]")
    for nombre, elegidas in capas.items():
        exigir(nombre in SECCIONES, nombre, f"una sección: {', '.join(SECCIONES)}")
        exigir(es_lista(elegidas, lambda voz: voz in voces, 0), nombre,
               f"una lista de voces; hay: {', '.join(voces)}")
    dinamica = cancion.get("dinamica", {})
    exigir(isinstance(dinamica, dict), "dinamica", "una tabla: [cancion.dinamica]")
    for nombre, fuerza in dinamica.items():
        exigir(nombre in DINAMICA, nombre, f"una sección o el clímax: {', '.join(DINAMICA)}")
        exigir(es_numero(fuerza, 0.05, 1), nombre, "una fuerza de 0.05 a 1")
    return cancion | {"capas": CAPAS | capas, "dinamica": DINAMICA | dinamica}


def es_golpe(golpe):
    """De percusión: un pulso, o un pulso y su fuerza."""
    return es_pulso(golpe) or (isinstance(golpe, list) and len(golpe) == 2
                               and es_pulso(golpe[0]) and es_numero(golpe[1], 0.05, 1))


def leer_patrones_de_arreglo(datos, donde, percusion=(), notas_acorde=0):
    """Cada pieza lleva dos: el de las A y el de la B. Los acordes pueden dar notas sueltas."""
    exigir(isinstance(datos, dict), donde, "una tabla de patrones")
    comprobadores = {
        "acordes": lambda g: (isinstance(g, list) and len(g) in (2, 3) and es_pulso(g[0])
                              and es_duracion(g[1]) and (len(g) == 2 or es_grado(g[2]))),
        "bajo": lambda g: (isinstance(g, list) and len(g) == 3 and es_pulso(g[0])
                           and es_duracion(g[1]) and (g[2] == APROXIMACION or es_grado(g[2]))),
        "arpegio": lambda g: (isinstance(g, list) and len(g) == 2 and es_pulso(g[0])
                              and es_grado(g[1], notas_acorde)),
    } | {pieza: es_golpe for pieza in percusion}
    piezas = [*PATRONES, *percusion]
    patrones = {}
    for pieza, pareja in datos.items():
        exigir(pieza in piezas, f"{pieza} en {donde}", f"una pieza: {', '.join(piezas)}")
        exigir(es_lista(pareja, lambda patron: es_lista(
                   patron, comprobadores.get(pieza, es_pulso), 0)) and len(pareja) == 2,
               f"{pieza} en {donde}", "una lista con dos patrones, el de las A y el de la B")
        if pieza in percusion:
            patrones[pieza] = [[leer_golpe(golpe) for golpe in patron] for patron in pareja]
        elif pieza == "arpegio":
            patrones[pieza] = [[(pulso, nota - 1) for pulso, nota in patron] for patron in pareja]
        else:
            patrones[pieza] = [[contar_desde_cero(g) for g in patron] for patron in pareja]
    return patrones


def contar_desde_cero(golpe):
    if isinstance(golpe, list) and len(golpe) == 3 and golpe[2] != APROXIMACION:
        return [*golpe[:2], golpe[2] - 1]
    return golpe


def leer_arreglo(nombre, datos, instrumentos, percusion, notas_acorde):
    campos = ["voces", "patrones", "fuertes", "voces_fuertes", "callan", "novedades", "segunda",
              "tempo", "cantantes"]
    exigir(isinstance(datos, dict), nombre, f"una tabla: [arreglos.{nombre}]")
    if sobran := [campo for campo in datos if campo not in campos]:
        raise ValueError(f"[arreglos.{nombre}] no admite: {', '.join(sobran)}; "
                         f"hay: {', '.join(campos)}")
    voces, voces_fuertes = (datos.get(campo, {}) for campo in ("voces", "voces_fuertes"))
    for campo, tabla in (("voces", voces), ("voces_fuertes", voces_fuertes)):
        permitidas = VOCES_ASIGNABLES if campo == "voces" else ["acordes", "bajo"]
        exigir(isinstance(tabla, dict) and all(voz in permitidas for voz in tabla),
               f"{campo} de {nombre}", f"una tabla con voces: {', '.join(permitidas)}")
    listas = {"fuertes": SECCIONES, "callan": VOCES_ASIGNABLES, "novedades": list(NOVEDADES)}
    for campo, validos in listas.items():
        exigir(es_lista(datos.get(campo, []), lambda valor: valor in validos, 0),
               f"{campo} de {nombre}", f"una lista; hay: {', '.join(validos)}")
    if "octava" in datos.get("novedades", []):
        exigir("guitarra_octava" in instrumentos, f"novedades de {nombre}",
               "una lista sin 'octava', porque falta el instrumento guitarra_octava")
    segunda = datos.get("segunda", {})
    if segunda or "segunda" in datos.get("novedades", []):
        exigir(isinstance(segunda, dict) and set(segunda) == {"instrumentos", "patron"},
               f"segunda de {nombre}", "una tabla con 'instrumentos' y 'patron'")
        # El patrón se comprueba como los de los acordes, que van de dos en dos.
        patron = leer_patrones_de_arreglo({"acordes": [segunda["patron"]] * 2},
                                          f"segunda de {nombre}")["acordes"][0]
        segunda = {"patron": patron, "instrumentos": leer_voces(
            {"segunda": segunda["instrumentos"]}, instrumentos).get("segunda", [])}
    callan = {voz: [] for voz, valor in voces.items() if valor == ""}
    return Arreglo(nombre, callan | leer_voces(voces, instrumentos),
                   leer_patrones_de_arreglo(datos.get("patrones", {}), f"arreglo {nombre}",
                                            percusion, notas_acorde),
                   datos.get("fuertes", []), leer_voces(voces_fuertes, instrumentos),
                   datos.get("callan", []), datos.get("novedades", []), segunda,
                   leer_tempo(datos["tempo"], f"tempo de {nombre}") if "tempo" in datos else None,
                   datos.get("cantantes"))


def leer_arreglos(datos):
    """Los que indica [cancion], de los que define [arreglos]."""
    elegidos = datos["cancion"].get("arreglos", [])
    exigir(es_lista(elegidos, lambda nombre: nombre in list(datos["arreglos"]), 0), "arreglos",
           f"una lista de [arreglos]; hay: {', '.join(datos['arreglos']) or 'ninguno'}")
    for nombre in elegidos:
        if isinstance(arreglo := datos["arreglos"][nombre], dict) and "cantantes" in arreglo:
            exigir_cantantes(arreglo["cantantes"], f"cantantes de {nombre}", datos)
    return [leer_arreglo(nombre, datos["arreglos"][nombre], datos["instrumentos"],
                         list(datos["percusion"]), len(datos["musica"]["voces_acorde"]))
            for nombre in elegidos]


def exigir_cantantes(nombres, donde, datos):
    def canta(nombre):
        onda = isinstance(nombre, str) and datos["instrumentos"].get(nombre, {}).get("onda")
        return "canto" in datos["timbres"].get(onda, {})

    exigir(es_lista(nombres, canta, 0), donde,
           "una lista de instrumentos con timbre de canto, como voz_mujer")


def leer_tempo(tempo, donde):
    exigir(es_lista(tempo, lambda t: type(t) is int and 30 <= t <= 300) and len(tempo) == 2
           and tempo[0] <= tempo[1], donde, "[mínimo, máximo], enteros de 30 a 300")
    return tempo


def leer_musica(datos):
    musica = datos["musica"]
    obligatorios = [campo for campo in AJUSTES
                    if campo not in ("swing", "caja_debil", "arpegio_inicial", "caracter", "blues",
                                     "cantantes")]
    if faltan := [campo for campo in obligatorios if campo not in musica]:
        raise ValueError(f"a [musica] le falta: {', '.join(faltan)}. "
                         "Puedes heredarlo con base = \"pop\"")
    leer_tempo(musica["tempo"], "tempo")
    exigir(es_numero(musica.get("swing", 0.5), 0.5, 0.75), "swing", "un número de 0.5 a 0.75")
    exigir(es_numero(musica.get("caja_debil", 0), 0, 1), "caja_debil", "un número de 0 a 1")
    for clave in ("arpegio_inicial", "blues", "caracter"):
        exigir(type(musica.get(clave, False)) is bool, clave, "true o false")
    exigir_cantantes(musica.get("cantantes", []), "cantantes", datos)
    exigir(es_numero(musica["prob_silencio"], 0, 0.8), "prob_silencio", "un número de 0 a 0.8")
    for clave in ("tonos", "voces_acorde"):
        exigir(es_lista(musica[clave], es_grado) and sorted(set(musica[clave])) == musica[clave],
               clave, "una lista creciente de grados, como [1, 3, 5]")
    exigir(max(musica["tonos"]) <= 7, "tonos", "una lista de grados de 1 a 7")

    celulas = musica["celulas"]
    exigir(es_lista(celulas, lambda c: es_lista(c, es_duracion) and abs(sum(c) - 2) < 1e-6),
           "celulas", "una lista de ritmos que sumen 2 pulsos cada uno")
    # El motivo necesita tres notas en un compás, es decir, en dos células.
    exigir(any(len(celula) > 1 for celula in celulas), "celulas",
           "una lista con algún ritmo de varias notas")
    pesos = musica["pesos_celulas"]
    exigir(es_lista(pesos, lambda p: es_numero(p, 0.01, 1000)) and len(pesos) == len(celulas),
           "pesos_celulas", "una lista de números mayores que 0, uno por cada ritmo de 'celulas'")

    percusion = leer_percusion(datos["percusion"])
    estilo = Estilo(
        percusion=percusion,
        progresiones=leer_progresiones(datos["progresiones"]),
        **leer_patrones(datos["patrones"], len(musica["voces_acorde"])),
        **leer_cancion(datos["cancion"], percusion) | {"arreglos": leer_arreglos(datos)},
        **musica | {clave: [grado - 1 for grado in musica[clave]]
                    for clave in ("tonos", "voces_acorde")},
    )
    if estilo.doce:
        exigir(all(nombre in ("intro", *VUELTAS, "final") for forma in estilo.formas
                   for nombre in forma), "forma",
               "una lista de intro, A, solo y final, porque las progresiones son de doce compases")
    return estilo


def leer_voces(datos, instrumentos):
    """Los instrumentos de cada voz, siempre en lista; las voces que callan se quitan."""
    voces = {}
    for voz, valor in datos.items():
        if valor == "":
            continue
        nombres = valor if isinstance(valor, list) else [valor]
        exigir(nombres, voz, "un instrumento o una lista con al menos uno; para callarla, \"\"")
        for nombre in nombres:
            if nombre not in list(instrumentos):
                raise ValueError(f"no existe el instrumento {nombre!r} para la voz '{voz}'; "
                                 f"hay: {', '.join(instrumentos)}")
        exigir(len(set(nombres)) == len(nombres), voz, "una lista sin instrumentos repetidos")
        voces[voz] = nombres
    return voces


def leer_orquesta(datos, solista, coro):
    timbres = datos["timbres"]
    if repetidos := [nombre for nombre in timbres if nombre in ONDAS]:
        raise ValueError(f"ya existe una onda llamada {repetidos[0]}; cambia el nombre del timbre")
    ondas = ONDAS | {nombre: leer_timbre(nombre, valores) for nombre, valores in timbres.items()}
    instrumentos = {nombre: leer_instrumento(nombre, valores, ondas)
                    for nombre, valores in datos["instrumentos"].items()}
    percusion = {nombre: pieza["instrumento"] for nombre, pieza in datos["percusion"].items()}
    voces = datos["voces"] | percusion
    if solista:
        voces |= {"melodia": solista, "contraste": "", "solo": ""}
    if coro:
        voces["coro"] = voces.get("coro") or "coro"
    elif coro is False:
        voces["coro"] = ""
    return Orquesta(instrumentos, leer_voces(voces, instrumentos))


def cargar_estilo(estilo, solista=None, coro=None):
    """Devuelve la música y la orquesta de un estilo.

    El solista sustituye al de la melodía; coro lo activa o lo quita, o None deja lo del estilo.
    """
    return montar_estilo(resolver(estilo), solista, coro)


def montar_estilo(datos, solista=None, coro=None):
    if solista:
        datos = datos | {"arreglos": quitar_de_arreglos(
            datos["arreglos"], ["melodia", "contraste", "solo"], [])}
    return leer_musica(datos), leer_orquesta(datos, solista, coro)
