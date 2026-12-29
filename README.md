# MusicalNoteGenerator

Me desperté un día con ganas de crear un generador de notas musicales, ya que quería explorar la aleatoriedad de sucesos, las señales características de cada nota musical, y toda la teoría matemática detrás de los sonidos.

## Uso

Requiere Python 3 con `numpy` y `scipy`.

```sh
python main.py                              # pieza nueva; muestra su semilla
python main.py --semilla 42 --salida a.wav  # repite siempre la misma pieza
python main.py --modo menor                 # fija la escala: mayor o menor
python main.py --voces bajo bateria         # solo algunas voces: melodia, acordes, bajo, bateria
python main.py --modo armonicos             # idea original: armónicos de una fundamental
```

Cada pieza sortea tonalidad, tempo y progresión de acordes. La melodía usa notas del acorde en los tiempos fuertes, prefiere los pasos cortos y termina en la tónica. La acompañan acordes, bajo y batería, que siguen la misma progresión y el mismo tempo.
