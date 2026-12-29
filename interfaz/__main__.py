"""Abre la interfaz en el navegador: python -m interfaz"""

import argparse
import webbrowser

from .servidor import FAVORITAS, crear_servidor


def main():
    parser = argparse.ArgumentParser(prog="python -m interfaz",
                                     description="Interfaz gráfica del generador.")
    parser.add_argument("--puerto", type=int, default=8765,
                        help="por defecto, 8765; con 0 se elige uno libre")
    parser.add_argument("--sin-navegador", action="store_true",
                        help="no abre el navegador, solo muestra la dirección")
    args = parser.parse_args()
    try:
        servidor = crear_servidor(args.puerto, FAVORITAS)
    except (OSError, OverflowError) as error:
        parser.error(f"no se pudo usar el puerto {args.puerto} ({error}); prueba con --puerto 0")
    direccion = f"http://127.0.0.1:{servidor.server_port}/"
    print(f"Interfaz en {direccion} (Ctrl+C para cerrarla)", flush=True)
    if not args.sin_navegador:
        webbrowser.open(direccion)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nInterfaz cerrada")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
