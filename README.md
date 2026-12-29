# MusicalNoteGenerator

Me desperté un día con ganas de crear un generador de notas musicales, ya que quería explorar la aleatoriedad de sucesos, las señales características de cada nota musical, y toda la teoría matemática detrás de los sonidos.

## Uso

Requiere Python 3.11 o posterior con `numpy` y `scipy`.

```sh
python main.py                              # pieza nueva; muestra su semilla
python main.py --semilla 42 --salida a.wav  # repite siempre la misma pieza
python main.py --modo menor                 # fija la escala: mayor o menor
python main.py --voces bajo bateria         # solo algunas voces: melodia, acordes, bajo, bateria, coro, arpegio
python main.py --solista piano              # melodía con otro instrumento de la lista
python main.py --instrumentos mio.toml      # usa tu propia lista de instrumentos
python main.py --estilo jazz-funk           # voz, saxofón, Rhodes, bajo eléctrico, batería sincopada y coro
python main.py --estilo electro-jazz        # saxofón y Rhodes sobre sintetizadores y bombo a negras
python main.py --estilo electro-funk        # mezcla de los dos anteriores
python main.py --estilo mezcla1             # como electro-funk, con la voz delante y saxofón
python main.py --coro                       # coro celestial en cualquier estilo (--no-coro lo quita)
python main.py --modo armonicos             # idea original: armónicos de una fundamental
```

Cada pieza sortea tonalidad, tempo y progresiones de acordes, y sigue la forma A-A-B-A: un motivo de un compás se presenta, se repite con otro final, contrasta en B con su contorno invertido y regresa adornado. La melodía usa notas del acorde en los tiempos fuertes, prefiere los pasos cortos y termina en la tónica. La acompañan acordes, bajo y batería, que siguen las mismas progresiones y el mismo tempo.

Todo el sonido se sintetiza en el propio programa: armónicos con resonancias y soplo para el saxofón de la melodía (o FM para el piano eléctrico), suma de armónicos para los acordes, Karplus-Strong para el bajo y ruido y barridos para la batería. La mezcla es estéreo, con reverberación y pequeñas imprecisiones que imitan a un intérprete.

## Instrumentos

Cada estilo tiene su lista en la carpeta `instrumentos/` (`pop.toml`, `jazz_funk.toml`, `electro_jazz.toml`, `electro_funk.toml` y `mezcla1.toml`): qué instrumento toca cada voz y cómo suena cada uno. Puedes editarla, añadir instrumentos o quitarlos; una voz sin instrumento se queda en silencio. Cambiar instrumentos no altera las notas de una semilla, salvo la octava si el instrumento tiene un límite agudo.

## Código

- `main.py`: opciones de la línea de comandos.
- `musica/estilos.py`: escalas, progresiones y patrones de cada estilo.
- `musica/plan.py`: tonalidad, tempo y acordes de la pieza.
- `musica/melodia.py` y `musica/acompanamiento.py`: composición de cada voz.
- `musica/pieza.py`: reparto entre instrumentos y humanización.
- `musica/partitura.py`: el evento, la nota que comparten composición y sonido.
- `musica/ondas.py`: síntesis de cada timbre.
- `musica/orquesta.py`: lectura de los archivos de instrumentos.
- `musica/mezcla.py`: efectos, estéreo y salida.
