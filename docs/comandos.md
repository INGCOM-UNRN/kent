# Referencia de comandos

```
kent [--version] [--help] COMANDO [opciones]
```

| comando | descripción |
|---|---|
| [`pdf`](#kent-pdf) | genera el PDF de corrección de uno o más PRs |
| [`repos`](#kent-repos) | lista las entregas de una organización, con métricas y filtros |
| [`templates`](#kent-templates) | lista las plantillas disponibles |
| [`paths`](#kent-paths) | muestra qué configuración se usa y dónde se buscan las plantillas |
| [`init-config`](#kent-init-config) | crea un `kent.toml` de ejemplo |
| [`init-template`](#kent-init-template) | copia una plantilla para personalizarla |
| [`cache`](#kent-cache) | administra la caché local (`info`, `clear`) |

Todos los comandos aceptan `--help`.

**Códigos de salida:**
- `0`: todo bien.
- `1`: falló al menos un destino, o hubo un error de GitHub o de configuración.
- `2`: opciones inválidas.

Los mensajes de progreso y de error se escriben en la salida de errores; los
listados, en la salida estándar.

---

## `kent pdf`

```
kent pdf [DESTINO...] [opciones]
```

| argumento / opción | valor | descripción |
|---|---|---|
| `DESTINO` | `owner/repo`, `owner/repo#N` o URL | entregas a procesar (cero o más) |
| `--from` | archivo o `-` | leer destinos, uno por línea |
| `-o`, `--output` | ruta | archivo `.pdf` (un destino) o carpeta |
| `-t`, `--template` | nombre, carpeta o `.typ` | plantilla |
| `-c`, `--config` | archivo | `kent.toml` a usar |
| `-v`, `--var` | `clave=valor` | variable de plantilla (repetible) |
| `-e`, `--enunciado` | archivo o `repo:RUTA[@ref]` | consigna en Markdown |
| `--context` | entero | líneas previas a cada comentario; `-1` = todo el bloque |
| `--commits` / `--no-commits` | | commits en la línea de tiempo |
| `--events` / `--no-events` | | eventos |
| `--description` / `--no-description` | | descripción del PR |
| `--summary` / `--no-summary` | | resumen de revisiones |
| `--tz` | zona IANA | zona horaria de las fechas |
| `--keep` | carpeta | conservar el proyecto Typst |
| `--refresh` | | ignorar la caché y actualizarla |
| `--offline` | | usar solo la caché, sin consultar GitHub |
| `--no-cache` | | no leer ni escribir la caché |
| `--max-age` | duración (`10m`, `2h`…) | antigüedad máxima antes de revalidar |
| `--code` / `--no-code` | | anexar el código completo del repositorio |
| `--code-scope` | `all`, `modified` | todo el repo o solo los archivos cambiados en el PR |
| `-M`, `--only-modified` | | atajo de `--code-scope modified` |
| `--code-exclude` | patrón `.gitignore` | excluir archivos del código (repetible) |
| `--code-max-kb` | entero | tamaño máximo de un archivo para mostrarlo |
| `--attach-repo` / `--no-attach-repo` | | adjuntar el repositorio completo como `.zip` en el PDF |
| `--images` / `--no-images` | | descargar e incrustar las imágenes del Markdown |

Hay que indicar al menos un destino o `--from`. Detalles en [pdf.md](pdf.md).

---

## `kent repos`

```
kent repos OWNER [opciones]
```

| argumento / opción | valor | descripción |
|---|---|---|
| `OWNER` | login | organización o usuario |
| `-m`, `--match` | regex | filtro por nombre del repositorio |
| `--min-commits` / `--max-commits` | entero | commits de la entrega |
| `-u`, `--user` | login | debe participar (repetible, todos) |
| `-U`, `--without-user` | login | no debe participar (repetible) |
| `--min-comments` | `N` o `login=N` | mínimo de comentarios, total o de un usuario (repetible) |
| `--max-comments` | `N` o `login=N` | máximo de comentarios (repetible) |
| `--verdict` | `approved`, `changes`, `commented`, `none` | veredicto (repetible, alguno) |
| `--with-pr` / `--without-pr` | | con o sin PR de corrección |
| `--archived` / `--no-archived` | | incluir archivados (por defecto no) |
| `--full-scan` | | no usar la búsqueda de GitHub para prefiltrar |
| `--sort` | `name`, `commits`, `comments`, `user:LOGIN` | orden |
| `-f`, `--format` | `table`, `csv`, `json`, `list` | formato del listado |
| `-o`, `--output` | archivo | guardar el listado |
| `--pdf` | carpeta | generar el PDF de cada repo filtrado |
| `-t`, `--template` | | plantilla para `--pdf` |
| `-c`, `--config` | | `kent.toml` para `--pdf` |
| `-v`, `--var` | | variables para `--pdf` |
| `-e`, `--enunciado` | | consigna para `--pdf` |
| `-M`, `--only-modified` | | con `--pdf`: anexo de código solo con los archivos cambiados en el PR |
| `--refresh`, `--offline`, `--no-cache`, `--max-age` | | caché, igual que en `kent pdf` |

Con `--pdf`, el anexo de código se controla desde `[code]` en el `kent.toml`,
salvo `-M`.

Detalles en [repos.md](repos.md). Sobre la caché: [cache.md](cache.md).

---

## `kent templates`

```
kent templates
```

Lista las plantillas propias (en `~/.config/kent/templates/`, con su ruta) y las
incluidas.

---

## `kent paths`

```
kent paths
```

Muestra:

- el `kent.toml` que se usaría desde la carpeta actual;
- la ruta de la configuración global;
- la carpeta de plantillas del usuario;
- la carpeta de plantillas incluidas (dentro del paquete instalado);
- la carpeta de la caché por defecto.

---

## `kent init-config`

```
kent init-config [DESTINO] [--global]
```

| argumento / opción | descripción |
|---|---|
| `DESTINO` | ruta del archivo; por defecto `./kent.toml` |
| `--global` | crear `~/.config/kent/kent.toml` |

No sobrescribe un archivo existente.

---

## `kent init-template`

```
kent init-template DESTINO [--user] [--base PLANTILLA]
```

| argumento / opción | descripción |
|---|---|
| `DESTINO` | carpeta a crear; con `--user`, el nombre de la plantilla |
| `--user` | crearla en `~/.config/kent/templates/DESTINO` (se usa con `-t DESTINO`) |
| `--base` | plantilla a copiar (por defecto `default`); puede ser cualquier plantilla válida para `-t` |

No sobrescribe una carpeta que tenga archivos.

---

## `kent cache`

```
kent cache info  [-c KENT.TOML]
kent cache clear [--older-than DURACIÓN] [-c KENT.TOML]
```

| subcomando | descripción |
|---|---|
| `info` | carpeta, estado, vencimientos (`ttl`, `list_ttl`) y, por tipo de dato, cantidad de entradas, tamaño y la más antigua |
| `clear` | borra toda la caché; con `--older-than` (p. ej. `30d`), solo lo descargado o revalidado antes de ese tiempo |

`-c` indica qué `kent.toml` usar, por si define otra carpeta (`[cache] dir`).
Ver [cache.md](cache.md).

---

## Variables de entorno

| variable | efecto |
|---|---|
| `KENT_CONFIG_DIR` | carpeta de configuración del usuario (por defecto `~/.config/kent`) |
| `XDG_CONFIG_HOME` | si está definida y no hay `KENT_CONFIG_DIR`, se usa `$XDG_CONFIG_HOME/kent` |
| `KENT_CACHE_DIR` | carpeta de la caché (por defecto `~/.cache/kent`) |
| `XDG_CACHE_HOME` | si está definida y no hay `KENT_CACHE_DIR`, la caché va en `$XDG_CACHE_HOME/kent` |
| `GH_TOKEN`, `GH_HOST`, etc. | las interpreta `gh`, no kent (por ejemplo, para usar otra cuenta) |
