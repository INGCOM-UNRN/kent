# Caché local

kent guarda en disco las respuestas de GitHub para no repetir consultas. Así:

- no se gasta el cupo de la API: GitHub limita las consultas por hora;
- se puede repetir `kent repos` con otros filtros, o regenerar un PDF con otra
  plantilla, sin volver a descargar nada;
- se puede trabajar sin conexión (`--offline`) con lo ya descargado.

## Cómo funciona

Cada dato se guarda con la fecha en que se descargó y, si corresponde, una
**huella** que permite saber si cambió:

| antigüedad de la entrada | qué hace kent |
|---|---|
| menor que el `ttl` (10 min por defecto) | la usa sin consultar GitHub |
| mayor que el `ttl` | consulta una **huella liviana** a GitHub; si no cambió, reutiliza la entrada y la marca como fresca; si cambió, la descarga de nuevo |
| no existe | la descarga y la guarda |

La revalidación cuesta mucho menos que descargar de nuevo:

| dato | descarga completa | revalidación |
|---|---|---|
| PR para `kent pdf` | 2 consultas o más (línea de tiempo y hilos, paginados) | 1 consulta chica |
| métricas de `kent repos` | 1 consulta pesada cada 10 repositorios | 1 consulta liviana cada **50** repositorios |

Las métricas se guardan **por repositorio**: si un repositorio cambió, se
descarga solo ese. Filtrar distinto, o pedir un subconjunto (`-m tp6-a`),
reutiliza lo ya guardado.

### Qué datos se guardan

| tipo | contenido | vencimiento | huella |
|---|---|---|---|
| `pr` | PR completo (línea de tiempo e hilos) | `ttl` | fecha de actualización del PR, último commit, estado, cantidad de hilos y cuáles están resueltos |
| `prs` | lista de PRs de un repositorio (para elegir el de corrección) | `ttl` | — (se descarga de nuevo, es una consulta chica) |
| `stats` | métricas de un repositorio para `kent repos` | `ttl` | último push del repositorio y fecha de actualización de sus PRs |
| `search` | resultado de la búsqueda por nombre | `list_ttl` | — |
| `repolist` | listado completo de repositorios de la organización | `list_ttl` | — |
| `file` | archivos del repositorio usados como consigna (`-e repo:…`) | `ttl` | — |
| `prfiles` | lista completa de archivos de un PR (solo con `-M` y más de 100 archivos) | `ttl` (la clave incluye el último commit del PR) | — |
| `tarball` | código completo del repositorio en un commit (anexo y adjunto del PDF) | **no vence** | — (un commit no cambia) |
| `img` | imágenes del Markdown | **no vence** | — |

Los listados vencen más tarde (`list_ttl`, 1 h por defecto) porque cambian
poco: solo cuando un alumno acepta la tarea y se crea un repositorio nuevo.

### Qué cambios detecta la huella

La huella de un PR cambia con commits nuevos, comentarios, reviews, cambios de
estado (fusión, cierre) y hilos resueltos o reabiertos.

**No** detecta la **edición** de un comentario existente, porque GitHub no
siempre actualiza la fecha del PR en ese caso. Si corregiste el texto de un
comentario y querés verlo en el PDF, usá `--refresh`.

## Opciones

`kent pdf` y `kent repos` aceptan:

| opción | efecto |
|---|---|
| (ninguna) | comportamiento normal, descrito arriba |
| `--refresh` | ignora lo guardado, consulta todo a GitHub y actualiza la caché |
| `--offline` | usa solo la caché, **sin importar la antigüedad**, y nunca consulta GitHub. Si falta algo, `kent pdf` marca ese destino como fallido y sigue con los demás; `kent repos` se detiene e indica qué falta. |
| `--no-cache` | ni lee ni escribe la caché |
| `--max-age DURACIÓN` | reemplaza `ttl` y `list_ttl` para esta ejecución. `--max-age 0s` revalida todo; `--max-age 1d` acepta datos de hasta un día sin consultar. |

Al terminar, kent informa en la salida de errores qué hizo:

```
caché: 25 reutilizados, 1 revalidados, 1 descargados
```

- **reutilizados:** se usaron sin consultar GitHub.
- **revalidados:** se verificaron con la consulta liviana y no habían cambiado.
- **descargados:** se descargaron completos.

Las duraciones se escriben como `30s`, `10m`, `2h`, `1d` o un número de
segundos.

## Configuración

En el [`kent.toml`](configuracion.md):

```toml
[cache]
enabled = true          # false = como --no-cache siempre
ttl = "10m"             # PRs, métricas y archivos
list_ttl = "1h"         # listados y búsquedas de repositorios
dir = "~/.cache/kent"   # relativa a la carpeta del kent.toml si no es absoluta
```

Carpeta por defecto: `~/.cache/kent`. También se cambia con variables de entorno:

| variable | efecto |
|---|---|
| `KENT_CACHE_DIR` | carpeta de la caché |
| `XDG_CACHE_HOME` | si está definida y no hay `KENT_CACHE_DIR`, se usa `$XDG_CACHE_HOME/kent` |

La clave `dir` del `kent.toml` tiene prioridad sobre las variables.

## Administrar la caché

```sh
kent cache info                     # carpeta, vencimientos, entradas y tamaño por tipo
kent cache clear                    # borrar todo
kent cache clear --older-than 30d   # borrar lo que no se usó en 30 días
```

`--older-than` mira cuándo se descargó o revalidó cada entrada por última vez
(usarla sin consultar GitHub no cuenta).

Como referencia, las métricas de 26 entregas ocupan unos 66 KiB, un PR completo
unos 20 KiB y el código de una entrega unos 100 KiB (se guarda comprimido). El código de commits
viejos no se borra solo: usá `kent cache clear --older-than 30d` de vez en
cuando.

## Recetas

```sh
# Mirar el estado del curso varias veces seguidas: solo la primera consulta GitHub
kent repos ORG -m '^p1-2026-tp6-'
kent repos ORG -m '^p1-2026-tp6-' --verdict none
kent repos ORG -m '^p1-2026-tp6-' --max-commits 2

# Recién terminé de corregir: forzar datos al día
kent repos ORG -m '^p1-2026-tp6-' --max-age 0s

# Probar plantillas sin consultar GitHub
kent pdf ORG/tp6-alumno -t borrador --offline

# Preparar todo con conexión y generar después, sin conexión
kent repos ORG -m tp6 --pdf pdfs/         # descarga y guarda
kent repos ORG -m tp6 --offline --pdf pdfs-v2/ -t otra
```

## Privacidad

La caché contiene los datos de los PRs: comentarios, nombres de usuario y
mensajes de commit de repositorios privados. Se guarda en tu carpeta personal
con los permisos de tu usuario. Si la computadora es compartida, borrala con
`kent cache clear` al terminar, o desactivala con `enabled = false`.
