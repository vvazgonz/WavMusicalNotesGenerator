"""Guardado del audio: WAV siempre; FLAC, OGG y MP3 si está instalado soundfile."""

import importlib.util
import wave
from pathlib import Path

from scipy.io.wavfile import write

COMPRIMIDOS = [".flac", ".ogg", ".mp3"]


def comprobar_salida(ruta):
    """Avisa antes de componer nada si no se podrá guardar en ese formato."""
    formato = Path(ruta).suffix.lower()
    if formato not in (".wav", *COMPRIMIDOS):
        raise ValueError(f"la salida debe terminar en .wav, {', '.join(COMPRIMIDOS)}")
    if formato in COMPRIMIDOS and importlib.util.find_spec("soundfile") is None:
        raise ValueError(f"para guardar en {formato} hace falta soundfile: pip install soundfile")
    if not Path(ruta).resolve().parent.is_dir():
        raise ValueError(f"no existe la carpeta de {ruta}")


def escribir(archivo, pista):
    """Añade audio de 16 bits a un archivo comprimido."""
    if archivo.format == "MP3":
        # soundfile estropea el MP3 estéreo si recibe 16 bits; en 32, el sonido es el mismo.
        pista = pista.astype("int32") << 16
    # Por bloques: algunas versiones fallan al comprimir pistas largas de una vez.
    for inicio in range(0, len(pista), 65536):
        archivo.write(pista[inicio:inicio + 65536])


def guardar(ruta, samplerate, pista):
    if Path(ruta).suffix.lower() == ".wav":
        write(ruta, samplerate, pista)
        return
    import soundfile

    canales = 1 if pista.ndim == 1 else pista.shape[1]
    with soundfile.SoundFile(ruta, "w", samplerate, canales) as archivo:
        escribir(archivo, pista)


def guardar_por_partes(ruta, samplerate, partes):
    """Guarda en estéreo cada parte según llega, para no tener todo el audio en memoria."""
    if Path(ruta).suffix.lower() == ".wav":
        with wave.open(str(ruta), "wb") as archivo:
            archivo.setparams((2, 2, samplerate, 0, "NONE", ""))
            for parte in partes:
                archivo.writeframes(parte.astype("<i2").tobytes())
        return
    import soundfile

    with soundfile.SoundFile(ruta, "w", samplerate, 2) as archivo:
        for parte in partes:
            escribir(archivo, parte)
