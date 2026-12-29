"""Servidor local de la interfaz: solo atiende a este ordenador."""

import json
import re
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .editor import describir_estilo, guardar_estilo
from .estudio import SEMILLA_MAXIMA, Estudio, formatos_disponibles, leer_eleccion, listar_estilos
from .favoritas import Favoritas

CARPETA = Path(__file__).parent
FAVORITAS = CARPETA.parent / "favoritas.json"
ESTATICOS = {"/": ("pagina.html", "text/html"), "/pagina.css": ("pagina.css", "text/css"),
             "/pagina.js": ("pagina.js", "text/javascript"),
             "/editor.js": ("editor.js", "text/javascript"),
             "/ritmos.js": ("ritmos.js", "text/javascript"),
             "/armonia.js": ("armonia.js", "text/javascript")}
TIPOS = {"wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg", "flac": "audio/flac"}
CUERPO_MAXIMO = 100_000


class Peticion(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.atender(self.ver)

    def do_POST(self):
        self.atender(self.cambiar)

    def log_message(self, *_):
        pass

    # --- Respuestas ---

    def responder(self, contenido, tipo, estado=HTTPStatus.OK, **cabeceras):
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(contenido)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src data:; media-src blob:; "
                         "frame-ancestors 'none'")
        for nombre, valor in cabeceras.items():
            self.send_header(nombre.replace("_", "-"), valor)
        self.end_headers()
        self.wfile.write(contenido)

    def responder_json(self, datos, estado=HTTPStatus.OK):
        self.responder(json.dumps(datos, ensure_ascii=False).encode(), "application/json", estado)

    def fallar(self, mensaje, estado):
        self.close_connection = True  # puede quedar parte de la petición sin leer
        self.responder_json({"error": mensaje}, estado)

    def atender(self, accion):
        try:
            if not self.es_de_aqui():
                self.fallar("petición de otro sitio", HTTPStatus.FORBIDDEN)
            else:
                accion()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True  # se cerró la página a medias
        except ValueError as error:
            self.fallar(str(error), HTTPStatus.BAD_REQUEST)
        except Exception as error:
            traceback.print_exc()
            self.fallar(f"algo ha fallado: {error}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def es_de_aqui(self):
        """Evita que otra página abierta en el navegador use la interfaz."""
        propios = [f"{nombre}:{self.server.server_port}" for nombre in ("127.0.0.1", "localhost")]
        origen = self.headers.get("Origin")
        return (self.headers.get("Host") in propios
                and origen in (None, *(f"http://{propio}" for propio in propios)))

    # --- Rutas ---

    def ver(self):
        ruta = self.path.split("?")[0]
        if ruta in ESTATICOS:
            archivo, tipo = ESTATICOS[ruta]
            self.responder((CARPETA / archivo).read_bytes(), f"{tipo}; charset=utf-8")
        elif ruta == "/estilos":
            self.responder_json({"estilos": listar_estilos(), "formatos": formatos_disponibles(),
                                 "semilla_maxima": SEMILLA_MAXIMA})
        elif pedido := re.fullmatch(r"/estilos/([\w-]+)", unquote(ruta)):
            self.responder_json(describir_estilo(pedido[1]))
        elif ruta == "/favoritas":
            self.responder_json(self.server.favoritas.leer())
        elif pedida := re.fullmatch(r"/piezas/(\d{1,9})\.(wav|mp3|ogg|flac)", ruta):
            self.enviar_pieza(int(pedida[1]), pedida[2])
        else:
            self.fallar("no existe esa página", HTTPStatus.NOT_FOUND)

    def enviar_pieza(self, numero, formato):
        if formato not in formatos_disponibles():
            raise ValueError(f"para guardar en {formato} hace falta soundfile")
        exportada = self.server.estudio.exportar(numero, formato)
        if exportada is None:
            self.fallar("esa pieza ya no está en memoria; vuelve a crearla", HTTPStatus.NOT_FOUND)
            return
        nombre, contenido = exportada
        self.responder(contenido, TIPOS[formato],
                       Content_Disposition=f'attachment; filename="{nombre}"')

    def leer_cuerpo(self):
        largo = self.headers.get("Content-Length", "")
        if not largo.isdecimal() or int(largo) > CUERPO_MAXIMO:
            raise ValueError("petición sin datos o demasiado grande")
        if self.headers.get_content_type() != "application/json":
            raise ValueError("los datos deben ser JSON")
        datos = json.loads(self.rfile.read(int(largo)))
        if not isinstance(datos, dict):
            raise ValueError("los datos deben ser un objeto")
        return datos

    def cambiar(self):
        datos = self.leer_cuerpo()
        favoritas = self.server.favoritas
        if self.path == "/piezas":
            self.responder_json(self.server.estudio.crear(datos))
        elif self.path == "/estilos":
            nombre = guardar_estilo(datos.get("estilo"), datos.get("cambios"),
                                    datos.get("nombre"), datos.get("reemplazar") is True)
            self.responder_json({"nombre": nombre, "estilos": listar_estilos()})
        elif self.path == "/favoritas":
            eleccion = leer_eleccion(datos)
            if eleccion["semilla"] is None:
                raise ValueError("falta la semilla")
            if eleccion["forma"] is None and eleccion["duracion"] != "corta":
                raise ValueError("falta el número de forma")
            self.responder_json(favoritas.anadir(eleccion, datos.get("tonalidad", "")))
        elif self.path == "/favoritas/nombrar":
            self.responder_json(favoritas.nombrar(datos.get("id"), datos.get("nombre")))
        elif self.path == "/favoritas/quitar":
            self.responder_json(favoritas.quitar(datos.get("id")))
        else:
            self.fallar("no existe esa página", HTTPStatus.NOT_FOUND)


def crear_servidor(puerto, ruta_favoritas):
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), Peticion)
    servidor.daemon_threads = True
    servidor.estudio = Estudio()
    servidor.favoritas = Favoritas(ruta_favoritas)
    return servidor
