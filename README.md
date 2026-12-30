# Semilla sonora

Generador de música en Python: compone, sintetiza y mezcla canciones completas en tu ordenador, sin IA ni grabaciones de otros.

![La interfaz: a la izquierda se eligen estilo, duración y semilla; a la derecha, la onda de una canción de rock coloreada por partes, los formatos para guardarla y las favoritas.](docs/interfaz.png)

Me desperté un día con ganas de crear un generador de notas musicales, ya que quería explorar la aleatoriedad de sucesos, las señales características de cada nota musical, y toda la teoría matemática detrás de los sonidos.

- **Cada semilla es una canción:** el mismo número, con las mismas opciones, da siempre la misma pieza.
- **22 estilos:** pop, rock y sus subgéneros, blues, jazz-funk, salsa, cumbia, bossa-nova, reggae, ambiental y más.
- **Un editor en el navegador** para escuchar piezas, guardar tus favoritas y crear estilos propios, sin programar.
- **Piezas cortas, canciones o álbumes,** en WAV, FLAC, OGG o MP3.

## Uso

Requiere Python 3.11 o posterior. Para descargarlo e instalar lo necesario en un entorno propio:

```sh
git clone https://github.com/vvazgonz/semilla-sonora
cd semilla-sonora
python -m venv .venv
source .venv/bin/activate          # en fish, activate.fish; en Windows, .venv\Scripts\activate
pip install -r requirements.txt
```

`soundfile` solo hace falta para guardar en FLAC, OGG o MP3.

### Interfaz

```sh
python -m interfaz
```

Se abre en el navegador y permite elegir estilo, modo, intro, duración y semilla, escuchar la pieza, guardarla en WAV, MP3, OGG o FLAC y apuntar las favoritas. Solo funciona en tu ordenador, mientras el programa siga abierto en la terminal; se cierra con Ctrl+C.

Con «Modificar este estilo» se cambian los instrumentos de cada voz, sus volúmenes y efectos, el tempo y otros ajustes. «Probar» los aplica sin guardar nada, y con la misma semilla se oye solo la diferencia. Los ritmos de batería, percusión, acordes, bajo y arpegio se editan en rejillas de semicorcheas, de uno o dos compases, sin cambiar la melodía de la semilla; también se pueden añadir piezas como congas o clave. Las progresiones de acordes se eligen compás a compás, y con ellas sí cambia la melodía. Al guardar se crea un estilo nuevo en `estilos/propios/`, por ejemplo `rock-mod.toml`, que también funciona en la línea de comandos: `--estilo rock-mod`. Los estilos del programa no se modifican. Para borrar uno tuyo, borra su archivo.

Las favoritas se guardan en `favoritas.json`, que no se sube a git. Haz una copia si no quieres perderlas.

### Línea de comandos

```sh
python main.py --listar                     # estilos, voces, intros e instrumentos
python main.py                              # pieza nueva; muestra su semilla
python main.py --semilla 42 --salida a.wav  # repite siempre la misma pieza
python main.py --modo menor                 # fija la escala: mayor o menor
python main.py --voces bajo bateria         # solo algunas voces: melodia, respuesta, acordes, bajo, bateria, coro, arpegio
python main.py --solista piano              # melodía con otro instrumento de la lista
python main.py --estilo mio.toml            # usa tu propio estilo
python main.py --cancion --semilla 42       # canción larga con el tema de esa semilla
python main.py --duracion 3:00              # canción de unos tres minutos
python main.py --cancion --salida tema.ogg  # comprimida; también .flac (sin pérdida) y .mp3
python main.py --estilo jazz-funk           # voz, saxofón, trompeta, flauta o Rhodes, bajo eléctrico, batería sincopada y coro
python main.py --estilo electro-jazz        # saxofón y Rhodes sobre sintetizadores y bombo a negras
python main.py --estilo electro-funk        # mezcla de los dos anteriores
python main.py --estilo mezcla1             # como electro-funk, con la voz delante y saxofón
python main.py --estilo cumbia              # acordeón, marimba y guitarra a ritmo de cumbia
python main.py --estilo cumbia-percusion    # la misma con güira y congas
python main.py --estilo salsa               # metales, montuno de piano, clave y congas
python main.py --estilo bossa-nova          # guitarra de nailon y contrabajo, con flauta, voz, piano o saxofón
python main.py --estilo reggae              # melódica, acordes a contratiempo y bajo delante
python main.py --estilo blues               # blues lento, con cinco formaciones: de armónica, guitarra, piano, acústica o saxofón
python main.py --estilo ambiental           # campana, cuerdas y coro, sin batería
python main.py --estilo rock                # y rock-and-roll, surf, blues-rock, hard-rock, punk, metal, grunge, balada-rock y rock-progresivo
python main.py --coro                       # coro celestial en cualquier estilo (--no-coro lo quita)
python main.py --modo armonicos             # idea original: armónicos de una fundamental
```

Cada pieza sortea tonalidad, tempo y progresiones de acordes, y sigue la forma A-A-B-A: un motivo de un compás se presenta, se repite con otro final, contrasta en B con su contorno invertido y regresa adornado. `blues` y `blues-rock` usan, en su lugar, una [vuelta de doce compases](#blues-de-doce-compases). La melodía usa notas del acorde en los tiempos fuertes, prefiere los pasos cortos y termina en la tónica. La acompañan acordes, bajo y batería, que siguen las mismas progresiones y el mismo tempo.

Todo el sonido se sintetiza en el propio programa: armónicos con resonancias y soplo para el saxofón de la melodía (o FM para el piano eléctrico), suma de armónicos para los acordes, Karplus-Strong para el bajo, cuerdas pulsadas con amplificador para las guitarras de rock, y ruido y barridos para la batería. La mezcla es estéreo, con reverberación y pequeñas imprecisiones que imitan a un intérprete.

## Canciones

Con `--cancion`, la pieza corta de una semilla se convierte en el tema de una canción con intro, solos, puente y final. Las repeticiones varían, y cada sección tiene sus propias voces. `--duracion` repite o recorta las secciones centrales para acercarse al tiempo pedido.

Cada estilo define una o varias formas, y la semilla elige una:

```toml
[cancion]
forma = [
  ["intro", "A", "A", "B", "solo", "puente", "A", "final"],
  ["intro", "B", "A", "B", "solo", "A", "final"],
]
subida = 2                # semitonos que sube en la última A

[cancion.intros.bajo]     # cada canción sortea una de las intros del estilo
bajo = 1                  # compás en que entra cada voz
platillo = 2
acordes = 3

[cancion.capas]           # voces de cada sección; sin indicarlo, la A, la B y el solo llevan todas
puente = ["melodia", "acordes", "coro"]

[cancion.dinamica]        # fuerza de cada sección; "climax" es la última A
puente = 0.3
climax = 1
```

Si solo hay una forma, basta con su lista: `forma = ["intro", "A", "B", "A"]`. Todas deben tener al menos una A, y o todas llevan intro o ninguna. Las de un estilo sustituyen a las heredadas. Añadir, quitar o reordenar formas cambia la que toca a cada semilla.

El programa muestra el número de la forma que ha tocado, `--forma 2` elige una concreta y `--listar` las enseña todas. La forma 1 de cada estilo que ya estaba en la 1.0.0, menos `blues-rock`, es la que tenían allí todas sus canciones.

También muestra qué intro ha tocado, y `--intro bajo` elige una concreta. Si un estilo define sus intros, sustituyen a las heredadas. El instrumento de los solos se elige con `solo` en `[voces]`.

### Blues de doce compases

`blues` y `blues-rock` van en vueltas de doce compases: tres frases de cuatro, en las que la segunda repite la primera y la tercera contesta. Cada `A` y cada `solo` de su `forma` es una vuelta entera, y su pieza corta es una sola. Una canción tiene tres vueltas, o a veces cuatro en `blues-rock`, y dura unos tres minutos: en una la banda se retira, en otra da golpes secos y calla durante los cuatro primeros compases, y la última es la más intensa.

`--duracion` añade o quita vueltas enteras, así que la canción puede durar algo más o menos de lo pedido; el programa avisa si la diferencia pasa de cinco segundos.

Otro estilo puede hacer lo mismo si todas sus progresiones tienen doce acordes. Entonces su forma solo puede llevar `intro`, `A`, `solo` y `final`:

```toml
[progresiones]
mayor = ["I7 I7 I7 I7 IV7 IV7 I7 I7 V7 IV7 I7 V7"]
```

### Formaciones

En `blues`, `blues-rock` y `jazz-funk`, la semilla elige también quién toca, y no cambia lo que se compone. La pieza corta y la canción de una semilla llevan la misma formación, y el programa la muestra como su arreglo. En `blues`:

| Formación | Tema | Solos | Contesta | Acompañan |
|---|---|---|---|---|
| `armonica` | voz | armónica | guitarra | piano y contrabajo |
| `guitarra` | voz | guitarra | guitarra | órgano y bajo eléctrico |
| `piano` | voz | piano de bar, en octavas | guitarra | piano de bar y contrabajo |
| `acustica` | voz | guitarra acústica | armónica | guitarra acústica, contrabajo y escobillas |
| `saxofon` | saxofón | guitarra | piano | Rhodes y bajo eléctrico |

En `blues-rock`:

| Formación | Tema | Solos | Contesta | Acordes |
|---|---|---|---|---|
| `guitarra` | voz | guitarra | guitarra | guitarra y órgano |
| `organo` | voz | órgano | guitarra | dos guitarras |
| `piano` | voz | piano de bar, en octavas | guitarra | guitarra y piano de bar |
| `trio` | guitarra | guitarra | guitarra | guitarra, con un riff de boogie |

Y en `jazz-funk`:

| Formación | Tema | En la B | Solos | Acordes |
|---|---|---|---|---|
| `saxofon` | voz | saxofón | saxofón | Rhodes |
| `trompeta` | trompeta | trompeta y saxofón | trompeta | clavinete |
| `flauta` | flauta | flauta y voz | flauta | Rhodes |
| `rhodes` | voz | Rhodes | Rhodes | guitarra |

Para quedarse con una, basta un estilo propio con `base = "blues"` y, en `[cancion]`, `arreglos = ["piano"]`. Para dar formaciones a otro estilo, se escriben como los arreglos y se añade `formaciones = true` en `[cancion]`.

### Ritmos

En estos estilos, la semilla elige entre cuatro ritmos. Cada uno cambia a la vez la batería, la percusión, el bajo y los acordes, y tiene su propio tempo; la melodía es la misma, y también los instrumentos, salvo en `bossa-nova`: allí lleva el tema una flauta en `bossa`, la voz en `clave`, un piano en `samba` y un saxofón en `cancion`. También valen en la pieza corta, y el programa muestra el ritmo como su arreglo.

| Estilo | Ritmos | Tempo |
|---|---|---|
| `salsa` | `son`, `cascara`, `guaguanco` y `bomba` | de 84 a 108 |
| `cumbia` y `cumbia-percusion` | `clasica`, `sonidera`, `chicha` y `porro` | de 78 a 112 |
| `bossa-nova` | `bossa`, `clave`, `samba` y `cancion` | de 52 a 86 |
| `reggae` | `one_drop`, `steppers`, `rockers` y `dub` | de 62 a 88 |

Para quedarse con uno, basta un estilo propio con `base = "salsa"` y, en `[cancion]`, `arreglos = ["bomba"]`. Se escriben como los arreglos, en `[arreglos.nombre]`, con `tempo` y, en `patrones`, el ritmo de las A y el de la B de cada pieza.

### Carácter

En todos los estilos, la semilla decide también si cada familia de instrumentos suena como siempre, más suave, más brillante o más rota, es decir, con más distorsión. Las guitarras de una pieza cambian juntas, y la batería también. No cambian las notas ni el volumen. Para que un estilo propio suene siempre igual, basta `caracter = false` en `[musica]`; en un instrumento, `caracter = ["suave"]` deja solo ese cambio, y `caracter = []`, ninguno.

### Arreglos y transiciones

`blues`, `blues-rock` y `jazz-funk` usan los arreglos para sus formaciones, y los estilos del apartado anterior, para sus ritmos; lo que sigue es de `rock`. En sus canciones, la semilla elige también un arreglo, es decir, otra manera de tocar lo mismo: `clasico`, `himno`, `tenso` o `abierto`. Cambian los instrumentos y los ritmos, pero no la tonalidad, el tempo, los acordes ni el tema. Además, la primera A suena con menos instrumentos, las siguientes completas y la última añade algo nuevo. El programa muestra qué arreglo ha tocado.

```toml
[cancion]
transiciones = true              # redobles, silencios y notas de paso entre secciones
arreglos = ["clasico", "tenso"]  # los que se sortean, de los definidos en [arreglos]
```

`estilos/rock.toml` muestra cómo se escribe un arreglo. Lo que un estilo derivado ponga en `[voces]` o `[patrones]` manda sobre los arreglos que hereda.

### Semillas de versiones anteriores

Las semillas suenan igual en todas las versiones que empiezan por el mismo número. De la 2.0.0 a la 3.0.0, cada una conserva su tonalidad, su forma y su melodía, pero cambia cómo se toca:

| Estilos | Qué cambia, además del [carácter](#carácter) |
|---|---|
| `ambiental`, `electro-funk`, `electro-jazz`, `pop`, `rock-and-roll`, `rock-progresivo` y `surf` | nada más |
| `balada-rock`, `grunge`, `hard-rock`, `metal`, `mezcla1` y `punk` | la voz |
| `rock` | la voz y, en las canciones, el coro |
| `cumbia`, `cumbia-percusion` y `salsa` | el [ritmo](#ritmos) y el tempo |
| `reggae` | la voz, el ritmo y el tempo |
| `blues` y `jazz-funk` | la voz y la [formación](#formaciones) |
| `blues-rock` | la voz, la formación y, en las canciones, el coro |
| `bossa-nova` | la voz, los instrumentos, el ritmo y el tempo |

En los estilos con ritmos o formaciones, algunas semillas conservan los de antes, menos en `bossa-nova`. Las favoritas siguen funcionando, con el sonido nuevo. Un álbum puede elegir otras canciones si lleva estilos con ritmos, porque busca tempos parecidos.

Para recuperar el sonido antiguo, usa la versión 2.0.0. Puedes tenerla en otra carpeta sin tocar esta:

```sh
git worktree add ../semilla-sonora-2.0.0 v2.0.0
cd ../semilla-sonora-2.0.0
python main.py --estilo rock --cancion --semilla 42
```

Si no usas git, descárgala desde [su página](https://github.com/vvazgonz/semilla-sonora/releases/tag/v2.0.0). Para las semillas de la 1.0.0, haz lo mismo con [esa versión](https://github.com/vvazgonz/semilla-sonora/releases/tag/v1.0.0); lo que cambió entre las dos está en [el README de la 2.0.0](https://github.com/vvazgonz/semilla-sonora/blob/v2.0.0/README.md#semillas-de-la-versión-100).

## Álbumes

`--album` enlaza varias canciones distintas en un solo archivo:

```sh
python main.py --album 6 --estilo jazz-funk electro-funk --salida album.ogg
```

Los estilos se alternan. Cada canción se elige entre varias para que su tonalidad y su tempo sigan bien a los de la anterior, y entra mientras esta se apaga; `--fundido` cambia los segundos que se solapan. `--duracion` es la de cada canción.

El programa muestra en qué minuto empieza cada una, su semilla y su forma. Con ella puedes generarla suelta: `--semilla N --estilo jazz-funk --cancion`, junto con las mismas opciones que usaras en el álbum.

## Crear un estilo

Cada estilo es un archivo de `estilos/`: música e instrumentos juntos, y se comparte pasando ese único archivo. No hace falta programar ni escribirlo entero, porque hereda de otro todo lo que no cambia:

```toml
# noche.toml
base = "jazz-funk"

[musica]
tempo = [70, 80]

[progresiones]
dorico = ["i7 IV7 i7 IV7", "i7 v7 IV7 i7"]

[voces]
melodia = "piano"
contraste = ""            # calla: el piano sigue en la sección B
acordes = "rhodes_suave"

[instrumentos.piano]
volumen = 0.4             # solo lo que cambia

[instrumentos.rhodes_suave]
base = "rhodes"           # uno nuevo a partir de otro
catedral = 0.5
```

```sh
python main.py --estilo noche.toml     # desde cualquier carpeta
python main.py --estilo noche          # si lo guardas en estilos/
```

- `estilos/pop.toml` es un estilo completo, con cada campo explicado.
- `instrumentos/biblioteca.toml` reúne los instrumentos disponibles en todos los estilos. También funcionan con `--solista`.
- `distorsion`, de 0 a 1, pasa un instrumento por un amplificador de guitarra: 0.3 cruje, 0.6 es rock y 0.9, metal.
- `altavoz`, en Hz, usa otro amplificador, más oscuro, que corta los agudos a partir de ahí: `altavoz = 4000`.
- `ligada = true` une las notas sueltas casi seguidas, y `octavas = -1` hace sonar el instrumento una octava más abajo.
- `estira_cada = 5` estira, como mucho, una de cada cinco notas, como al empujar la cuerda. Solo con el timbre `cuerda`.
- Una voz puede llevar varios instrumentos, que tocan lo mismo a la vez: `melodia = ["saxofon", "flauta"]`. Añadir otro no cambia lo que toca el primero; si la voz queda muy fuerte, baja el `volumen` de cada uno.
- Una lista que escribas sustituye a la heredada. Para sumar los patrones de otro estilo, usa `[mezcla]`, como en `estilos/electro-funk.toml`.
- Los acordes van en números romanos. La calidad (`7`, `maj7`, mayúsculas) es solo orientativa: la decide el modo.
- Si algo está mal escrito, el programa dice qué y no genera nada.

Dos voces opcionales dan más vida a un estilo:

```toml
[voces]
remate = "plato"           # un plato al cambiar de sección y al final
respuesta = "saxofon"      # segunda melodía, que contesta en los huecos de la primera
```

El remate suena donde la batería. La respuesta calla en los solos y, salvo en `blues` y `blues-rock`, en la primera A; en una intro o en las capas, hay que nombrarla.

Los patrones duran un compás, con pulsos de 0 a 3.99, o dos, si alguno pasa de 4: `bombo = [[0, 2, 4, 5.5, 6]]`.

Además de `bombo`, `caja` y `platillo`, un estilo puede añadir las piezas de percusión que quiera:

```toml
[percusion.congas]
instrumento = "conga"                # o una lista; "" calla una heredada
patrones = [[1.5, [3, 0.6], 3.5]]    # pulsos, o [pulso, fuerza]
frecuencia = 200                     # Hz: lo grave o agudo que suena
```

Suenan donde suena la batería, y su nombre también sirve en `[cancion.intros]` y `[cancion.capas]`. Añadir una pieza no cambia lo que tocan las demás voces. La biblioteca incluye `conga` y `guira`.

Cambiar instrumentos no altera las notas de una semilla, salvo la octava si el instrumento tiene un límite agudo. Cambiar las progresiones altera también la melodía; cambiar los patrones, solo lo que toca esa voz.

## Crear un timbre

Los sonidos también se pueden describir en el estilo, sin programar:

```toml
[timbres.cristal]
parciales = [[1, 1], [2.8, 0.4], [5.4, 0.2]]   # [múltiplo de la frecuencia, peso]
apagado = 2                                    # segundos en que se extingue

[timbres.electrica]
cuerda = { pastilla = 0.17, brillo = 1.05 }    # cuerda de guitarra eléctrica

[timbres.mi_caja]
muestra = "sonidos/caja.wav"                   # junto al archivo del estilo

[instrumentos.cristal]
base = "campana"                               # envolvente, volumen, reverberación...
onda = "cristal"

[instrumentos.mi_caja]
base = "caja"
onda = "mi_caja"

[voces]
melodia = "cristal"
caja = "mi_caja"
```

Una `cuerda` admite `pua` y `pastilla` (dónde se pulsa y dónde se recoge el sonido, en fracciones de la cuerda), `vibrato`, `vibrato_hz` (su velocidad), `vibrato_tarda` (los segundos hasta que entra), `brillo` y `apagado`: 1 es normal y 9 imita la púa muteada. Trae su propio ataque y su propia caída, así que de la envolvente del instrumento solo usa `relajacion`.

Un `canto` es una voz con sílabas inventadas: `{ tipo = "mujer", doble = true }`, con tipo `soprano`, `mujer`, `hombre` o `bajo`. Canta la melodía entera de una vez, con ligados y respiraciones, y se muda ella sola a su octava; de la envolvente no usa nada. Con `doble` suenan tres tomas repartidas en estéreo. La biblioteca trae `voz_soprano`, `voz_mujer`, `voz_hombre`, `voz_bajo` y las mismas terminadas en `_doble`, por ejemplo para `--solista voz_mujer`. El tipo `coro` son ocho cantantes. Con `coro = "coro_a_cuatro"` en `[voces]`, cantan los acordes a cuatro voces en la B, el clímax y el final de las canciones, como en `rock` y `blues-rock`; `--no-coro` lo quita.

Con `cantantes = ["voz_mujer", "voz_hombre"]` en `[musica]`, la semilla elige cuál canta lo que toca el instrumento `voz`: así lo hacen todos los estilos con voz menos `electro-funk`. Un arreglo puede llevar sus propios `cantantes`.

Con `nota = "La4"`, una muestra se afina a cada nota; sin ella suena siempre igual, como conviene a la percusión. Al final de `instrumentos/biblioteca.toml` están todos los ajustes y tres ejemplos: `campana`, `marimba` y `cuerdas`.

Si compartes un estilo con muestras, incluye los `.wav` y comprueba que puedes redistribuirlos.

## Código

- `main.py`: opciones de la línea de comandos.
- `musica/archivos.py`: lectura, herencia y comprobación de los estilos.
- `musica/estilos.py`: escalas, forma y lo que define la música de un estilo.
- `musica/plan.py`: tonalidad, tempo y acordes de la pieza.
- `musica/melodia.py` y `musica/acompanamiento.py`: composición de cada voz.
- `musica/pieza.py`: reparto entre instrumentos y humanización.
- `musica/arreglos.py` y `musica/transiciones.py`: cómo se toca una canción y cómo pasa de una sección a otra.
- `musica/blues.py`, `musica/vueltas.py` y `musica/gestos.py`: notas de blues, vueltas de doce compases y notas estiradas.
- `musica/partitura.py`: el evento, la nota que comparten composición y sonido.
- `musica/ondas.py`: síntesis de los timbres incluidos.
- `musica/timbres.py`: timbres descritos en los TOML y muestras.
- `musica/caracter.py`: si cada instrumento suena más suave, más brillante o más roto.
- `musica/voces.py` y `musica/coro.py`: voces con letra, que cantan la melodía entera, y el coro a cuatro voces.
- `musica/comprobar.py`: comprobaciones comunes.
- `musica/orquesta.py`: instrumentos y comprobación de sus datos.
- `musica/mezcla.py`: efectos y estéreo.
- `musica/album.py`: elección y enlace de las canciones de un álbum.
- `musica/salida.py`: guardado en cada formato.
- `musica/listado.py`: resumen que muestra `--listar`.
- `interfaz/`: servidor local, creación de piezas, favoritas, editor de estilos y la página.

## Tests

```sh
python -m unittest                     # todos; tarda unos minutos
python -m unittest tests.test_errores  # solo una parte
```

Comprueban que cada semilla sigue dando la misma pieza, que los estilos componen en todos sus modos, intros y formas, que un TOML mal escrito da un mensaje claro y que todos los formatos se guardan bien.

Las semillas se comparan con `tests/referencias.json`. Si añades un estilo, o cambias uno a propósito, actualízalo:

```sh
python -m tests.referencias            # añade los estilos nuevos
python -m tests.referencias rock       # rehace los que indiques
```

## Licencia

El código y los estilos se publican con la [licencia MIT](LICENSE): puedes usarlos, modificarlos y compartirlos conservando el aviso. La licencia no pone condiciones a la música que generes con el programa.
