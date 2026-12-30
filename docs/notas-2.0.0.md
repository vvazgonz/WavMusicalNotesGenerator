Las canciones ya no siguen todas el mismo esquema, y los estilos de rock suenan de otra manera: guitarras nuevas en los diez y un `blues-rock` que ahora es un blues de verdad.

## Novedades

- **Formas distintas:** cada estilo tiene varias, y la semilla elige una. `--forma 2` pide una concreta y `--listar` las muestra.
- **Guitarras nuevas** en `rock` y sus nueve subgéneros: cuerdas pulsadas que pasan por un amplificador, con la distorsión propia de cada estilo.
- **`blues-rock`, de doce compases:** séptimas y notas de blues, frases que la guitarra contesta, notas estiradas y vibrato lento. En cada canción, una vuelta va con golpes secos, en otra la banda se retira y la última es la más intensa.
- **`blues`, un estilo nuevo,** y ya son 22: lento, con voz, armónica en los solos, una guitarra limpia que contesta, piano y contrabajo, también en vueltas de doce compases.
- **`rock` con arreglos y transiciones:** cuatro maneras de tocar cada canción, que va creciendo, con redobles, silencios y notas de paso entre secciones.
- **`grunge`** ya no se queda sin armonía en la primera estrofa.
- **Para crear estilos:** timbre `cuerda`, `altavoz`, `ligada`, `octavas`, `estira_cada`, progresiones de doce acordes y arreglos. El [README](https://github.com/vvazgonz/semilla-sonora/blob/v2.0.0/README.md) los explica.

## Tus semillas de la 1.0.0

Algunas suenan distintas, y por eso el número pasa a 2.0.0:

- **Los once estilos de la 1.0.0 que no son de rock:** las piezas cortas suenan igual. Las canciones también, con `--forma 1`.
- **Los estilos de rock:** cambian todos. La mayoría conserva las notas, pero `blues-rock` y las canciones de `rock` son otras.
- **Tus favoritas** siguen funcionando, y usan la forma 1.

El README tiene [la tabla completa](https://github.com/vvazgonz/semilla-sonora/blob/v2.0.0/README.md#semillas-de-la-versión-100) y explica cómo tener las dos versiones a la vez. La [1.0.0](https://github.com/vvazgonz/semilla-sonora/releases/tag/v1.0.0) sigue disponible.

Las semillas de esta versión sonarán igual en todas las 2.x.

## Cómo empezar

Requiere Python 3.11 o posterior. Descarga «Source code (zip)», descomprímelo y, desde su carpeta:

```sh
python -m venv .venv
source .venv/bin/activate          # en fish, activate.fish; en Windows, .venv\Scripts\activate
pip install -r requirements.txt
python -m interfaz
```

Si ya usabas la 1.0.0, copia a la carpeta nueva tu `favoritas.json` y tu carpeta `estilos/propios/`. Un estilo propio basado en `blues-rock` con progresiones de cuatro acordes dará un error: ahora deben tener doce.

La interfaz se ha probado en Chrome, en Linux.
