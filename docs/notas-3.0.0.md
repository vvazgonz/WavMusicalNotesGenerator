Las canciones de un mismo estilo se parecen menos entre sí: la semilla elige ahora también quién toca, con qué ritmo, quién canta y con qué carácter suena cada instrumento.

## Novedades

- **Voces nuevas:** cantan la melodía entera con sílabas inventadas, ligados y respiraciones. En once estilos la semilla elige entre dos voces, y en `bossa-nova` canta siempre una mujer.
- **Coro a cuatro voces** en las canciones de `rock` y `blues-rock`.
- **Formaciones** en `blues`, `blues-rock` y `jazz-funk`: cuatro o cinco grupos distintos por estilo. En `blues`, por ejemplo, el solo puede ser de armónica, guitarra, piano o guitarra acústica.
- **Ritmos** en `salsa`, `cumbia`, `cumbia-percusion` y `reggae`: cuatro por estilo, cada uno con su batería, su bajo, sus acordes y su tempo.
- **`bossa-nova`, rehecha:** guitarra de nailon, contrabajo y cuatro ritmos, cada uno con su solista: flauta, voz, piano o saxofón.
- **Carácter** en los 22 estilos: cada instrumento puede sonar más suave, más brillante o más roto, sin cambiar notas ni volumen.
- **Para crear estilos:** timbre `canto`, `cantantes`, `formaciones`, `caracter`, y arreglos con su propio tempo y su percusión. El [README](https://github.com/vvazgonz/semilla-sonora/blob/v3.0.0/README.md) los explica.

## Tus semillas de la 2.0.0

Suenan distintas, y por eso el número pasa a 3.0.0. En los 22 estilos, cada semilla conserva su tonalidad, su forma y su melodía; cambia cómo se toca:

- **En todos los estilos** puede cambiar el carácter de los instrumentos.
- **En los que tienen voz,** menos `electro-funk`, canta una de las nuevas.
- **En `salsa`, las dos cumbias, `reggae` y `bossa-nova`** pueden cambiar el ritmo y el tempo.
- **En `blues`, `blues-rock`, `jazz-funk` y `bossa-nova`** pueden cambiar los instrumentos.

Tus favoritas siguen funcionando, con el sonido nuevo. Si quieres conservar alguna tal como sonaba, guárdala en un archivo desde la [2.0.0](https://github.com/vvazgonz/semilla-sonora/releases/tag/v2.0.0), que sigue disponible. El README tiene [la tabla completa](https://github.com/vvazgonz/semilla-sonora/blob/v3.0.0/README.md#semillas-de-versiones-anteriores) y explica cómo tener las dos versiones a la vez.

Las semillas de esta versión sonarán igual en todas las 3.x.

## Cómo empezar

Requiere Python 3.11 o posterior. Descarga «Source code (zip)», descomprímelo y, desde su carpeta:

```sh
python -m venv .venv
source .venv/bin/activate          # en fish, activate.fish; en Windows, .venv\Scripts\activate
pip install -r requirements.txt
python -m interfaz
```

Si ya usabas otra versión, copia a la carpeta nueva tu `favoritas.json` y tu carpeta `estilos/propios/`. Tus estilos propios heredan también las voces, los ritmos y el carácter de su base; los instrumentos y patrones que hayas cambiado tú se respetan.

Crear una canción tarda algo más que en la 2.0.0, sobre todo en los estilos con voz o guitarras con distorsión. La interfaz se ha probado en Chrome, en Linux.
