"""Lista de piezas favoritas, guardada en un archivo JSON."""

import json
import os
from datetime import date
from threading import Lock

CAMPOS = ["estilo", "modo", "intro", "duracion", "semilla", "forma"]
NOMBRE_MAXIMO = 80


def con_forma(favorita):
    """Las antiguas no apuntaban la forma: cada estilo tenía solo la que ahora es la 1."""
    return {"forma": None if favorita["duracion"] == "corta" else 1} | favorita


class Favoritas:
    def __init__(self, ruta):
        self.ruta = ruta
        self.cerrojo = Lock()

    def leer(self):
        if not self.ruta.exists():
            return []
        try:
            lista = json.loads(self.ruta.read_text(encoding="utf-8"))
        except ValueError as error:
            lista = error
        # Si el archivo está mal no se sobrescribe: puede arreglarse a mano.
        if not isinstance(lista, list) or not all(
                isinstance(f, dict) and {"id", *CAMPOS} <= {"forma", *f} for f in lista):
            raise ValueError(f"no se puede leer {self.ruta}; corrígelo o cámbialo de sitio")
        return [con_forma(favorita) for favorita in lista]

    def escribir(self, lista):
        provisional = self.ruta.with_suffix(".tmp")
        provisional.write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
        os.replace(provisional, self.ruta)

    def anadir(self, eleccion, tonalidad=""):
        """La pone la primera; si ya estaba, no la repite."""
        with self.cerrojo:
            lista = self.leer()
            if not any(all(f[c] == eleccion[c] for c in CAMPOS) for f in lista):
                numero = max((f["id"] for f in lista), default=0) + 1
                nueva = {"id": numero, "nombre": "", "tonalidad": str(tonalidad)[:NOMBRE_MAXIMO],
                         "fecha": date.today().isoformat()}
                lista.insert(0, nueva | {campo: eleccion[campo] for campo in CAMPOS})
                self.escribir(lista)
            return lista

    def nombrar(self, numero, nombre):
        if not isinstance(nombre, str) or len(nombre) > NOMBRE_MAXIMO:
            raise ValueError(f"el nombre debe ser un texto de hasta {NOMBRE_MAXIMO} letras")
        with self.cerrojo:
            lista = [f | {"nombre": nombre.strip()} if f["id"] == numero else f
                     for f in self.leer()]
            self.escribir(lista)
            return lista

    def quitar(self, numero):
        with self.cerrojo:
            lista = [f for f in self.leer() if f["id"] != numero]
            self.escribir(lista)
            return lista
