# Configuración: `kent.toml`

La configuración evita repetir opciones en cada comando: datos de la materia,
plantilla, zona horaria y qué partes incluir en el PDF.

## Crear el archivo

```sh
kent init-config              # ./kent.toml
kent init-config --global     # ~/.config/kent/kent.toml
kent init-config otra/ruta.toml
```

El archivo creado es un ejemplo comentado, igual a
[`kent.toml.example`](../kent.toml.example).

## Dónde se busca

Se usa **un solo** archivo, el primero que se encuentre en este orden:

1. el indicado con `-c` / `--config`;
2. `kent.toml` en la carpeta actual o en cualquiera de sus carpetas superiores;
3. el global: `~/.config/kent/kent.toml`.

Los archivos no se combinan: si hay un `kent.toml` local, el global se ignora.

La búsqueda en carpetas superiores permite organizar el trabajo así:

```
cursada-2026/
├── kent.toml                ← institución, docente, tz, plantilla
├── tp6/
│   ├── kent.toml            ← igual que el anterior + titulo y enunciado del TP6
│   └── consigna.md
└── tp7/                     ← sin kent.toml: usa el de cursada-2026/
```

La carpeta de configuración global se puede cambiar:

| variable de entorno | efecto |
|---|---|
| `KENT_CONFIG_DIR` | carpeta completa (contiene `kent.toml` y `templates/`) |
| `XDG_CONFIG_HOME` | se usa `$XDG_CONFIG_HOME/kent` |

`kent paths` muestra qué archivo está activo y dónde se buscan las plantillas.

## Rutas relativas

Las rutas del `kent.toml` (`template`, `enunciado`, `logo`) son relativas a la
carpeta del propio `kent.toml`, no a la carpeta desde donde se ejecuta kent.

## Claves

```toml
template = "default"
context = 4
tz = "America/Argentina/Buenos_Aires"
enunciado = "consigna.md"
commits = true
events = true
description = false
summary = true

[meta]
institucion = "Universidad Nacional de Río Negro"
materia = "Programación I"
docente = "Nombre Apellido"
comision = "Comisión A"
titulo = "TP6 — {autor}"
logo = "logo.png"
```

### Generales

| clave | tipo | por defecto | descripción |
|---|---|---|---|
| `template` | texto | `"default"` | plantilla: nombre (propia o incluida), carpeta o archivo `.typ` |
| `context` | entero | `4` | líneas de código previas a cada comentario; `-1` = todo el bloque del diff |
| `tz` | texto | zona del sistema | zona horaria IANA para las fechas |
| `enunciado` | texto | — | consigna: archivo `.md` o `repo:RUTA[@ref]` |
| `commits` | booleano | `true` | incluir commits en la línea de tiempo |
| `events` | booleano | `true` | incluir eventos (merge, cierre…) |
| `description` | booleano | `true` | incluir la descripción del PR |
| `summary` | booleano | `true` | incluir el resumen de revisiones |
| `images` | booleano | `true` | descargar e incrustar las imágenes del Markdown |

### `[code]`: código del repositorio

| clave | tipo | por defecto | descripción |
|---|---|---|---|
| `enabled` | booleano | `true` | anexar el código completo al final del PDF |
| `scope` | texto | `"all"` | `"all"`: todo el repositorio; `"modified"`: solo archivos cambiados en el PR |
| `gitignore` | booleano | `true` | respetar los `.gitignore` del repositorio |
| `exclude` | lista de textos | `[]` | patrones adicionales a excluir, con sintaxis `.gitignore` |
| `max_kb` | entero | `200` | archivos más grandes (KiB) se listan sin contenido |
| `max_files` | entero | `400` | máximo de archivos con contenido |
| `attach` | booleano | `false` | adjuntar el repositorio completo (sin `.git`) como `.zip` dentro del PDF |

`--code-exclude` se **suma** a `exclude`; `--code`/`--no-code`,
`--code-scope` (o `-M`), `--code-max-kb` y `--attach-repo` reemplazan al valor del
archivo. Ver
[Código del repositorio](pdf.md#código-del-repositorio---no-code-lo-omite).

### `[cache]`

| clave | tipo | por defecto | descripción |
|---|---|---|---|
| `enabled` | booleano | `true` | usar la caché local |
| `ttl` | duración | `"10m"` | antigüedad hasta la que PRs, métricas y archivos se usan sin consultar GitHub |
| `list_ttl` | duración | `"1h"` | ídem para listados y búsquedas de repositorios |
| `dir` | ruta | `~/.cache/kent` | carpeta de la caché |

Ver [Caché local](cache.md).

### `[meta]`: variables de la plantilla

Cualquier clave de `[meta]` llega a la plantilla como `meta.<clave>`. Las que
usa la plantilla `default` están en
[Plantillas → variables](plantillas.md#variables-meta). Se pueden agregar otras
para plantillas propias.

`logo` es especial: es una ruta a una imagen (PNG, JPG, SVG…) que kent copia al
proyecto Typst. Si no existe, kent se detiene con un error.

### Valores con datos del PR

Dentro de los valores de `[meta]` (y de `--var`) se pueden usar estos campos
entre llaves:

| campo | ejemplo |
|---|---|
| `{repo}` | `INGCOM-UNRN-P1/p1-2026-tp6-alumno` |
| `{repo_url}` | `https://github.com/INGCOM-UNRN-P1/p1-2026-tp6-alumno` |
| `{pr}` | `1` |
| `{pr_url}` | URL del PR |
| `{pr_title}` | `Feedback` |
| `{autor}` | login del autor del PR |
| `{generado}` | fecha de generación |

```toml
titulo = "Corrección TP6 — {autor}"
```

Para escribir una llave literal, duplicala: `{{` y `}}`. Un campo inexistente
(`{alumno}`) hace fallar ese PDF.

## Prioridades

De mayor a menor:

1. opciones de la línea de comandos (`-t`, `--context`, `--tz`, `-e`, `-v`);
2. el `kent.toml` en uso;
3. valores por defecto.

Las opciones booleanas (`--no-commits`, etc.) solo pueden **desactivar**: un
elemento aparece si ni el `kent.toml` ni la línea de comandos lo desactivan.

`-v clave=valor` reemplaza la clave de `[meta]` con el mismo nombre.
