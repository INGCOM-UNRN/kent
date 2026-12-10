# Listar entregas y reportes masivos: `kent repos`

```sh
kent repos OWNER [opciones]
```

Lista los repositorios de una organización (o de un usuario) con métricas del
PR de corrección de cada uno. Sirve para:

- ver de un vistazo el estado de todas las entregas de un TP;
- encontrar las que faltan corregir, las que tienen pocos commits o las que
  revisó otra persona;
- exportar las métricas a CSV o JSON;
- generar los PDFs de las entregas filtradas.

## Qué se mide

Para cada repositorio se toma el PR de corrección con el mismo criterio que
`kent pdf` (ver [cómo se elige el PR](pdf.md#cómo-se-elige-el-pr)).

| columna | significado |
|---|---|
| **repositorio** | nombre. En la tabla se quita el prefijo común y se muestra como título (`ORG/p1-2026-tp6-…`). |
| **PR** | número del PR de corrección, o `—` si no hay. |
| **commits** | commits de la entrega: los del PR. Si no hay PR, los de la rama principal. |
| **estado** | veredicto de la revisión: `aprobado`, `cambios` (solicitó cambios), `comentado` o `—` (sin revisar). Si algún revisor pidió cambios, se informa `cambios`, aunque otro haya aprobado. |
| **coment.** | total de comentarios. |
| **comentarios por usuario** | comentarios de cada persona, de mayor a menor (`docente1:5, alumno1:1`). |
| **participantes** | autor del PR, autores de commits, revisores y quienes comentaron. |

### Qué cuenta como comentario

Para cada usuario se suman:

- los comentarios generales del PR;
- las reviews que tienen texto (una review sin texto no cuenta, aunque sí cuenta
  su veredicto);
- cada comentario en el código, incluidas las respuestas en los hilos.

Es el mismo criterio con que el PDF muestra los comentarios: el número coincide
con lo que se ve en el reporte.

## Filtros

Todos los filtros se combinan: un repositorio tiene que cumplirlos todos.

| opción | filtra |
|---|---|
| `-m`, `--match REGEX` | por nombre del repositorio (expresión regular de Python, busca en cualquier parte del nombre; usá `^` para anclar al inicio) |
| `--min-commits N` / `--max-commits N` | por cantidad de commits de la entrega |
| `-u`, `--user LOGIN` | que el usuario participe. Repetible: tienen que participar **todos**. |
| `-U`, `--without-user LOGIN` | que el usuario **no** participe. Repetible. |
| `--min-comments N` | total de comentarios ≥ N |
| `--min-comments LOGIN=N` | comentarios de ese usuario ≥ N |
| `--max-comments N` | total de comentarios ≤ N |
| `--max-comments LOGIN=N` | comentarios de ese usuario ≤ N. `LOGIN=0`: el usuario no comentó. |
| `--verdict V` | por veredicto: `approved`, `changes`, `commented` o `none` (sin revisar). Repetible: alcanza con que coincida uno. |
| `--with-pr` / `--without-pr` | solo repositorios con PR / sin PR |
| `--archived` | incluir repositorios archivados (por defecto se excluyen) |

Los logins se pueden escribir con o sin `@`, pero respetando mayúsculas y
minúsculas tal como figuran en GitHub.

### Ejemplos de filtros

```sh
# Entregas del TP6 que todavía no comenté
kent repos ORG -m '^p1-2026-tp6-' --max-comments docente1=0

# Sin revisar, o con cambios pedidos
kent repos ORG -m tp6 --verdict none --verdict changes

# Entregas con pocos commits (posible entrega de último momento)
kent repos ORG -m tp6 --max-commits 2

# Las que revisó el ayudante y no yo
kent repos ORG -m tp6 -u ayudante1 -U docente1

# Donde el alumno respondió al menos una vez (el login del alumno varía por repo:
# para "cualquier alumno" usá el total y descontá lo propio)
kent repos ORG -m tp6 --min-comments 3 --max-comments docente1=2

# Repos sin PR de corrección (Classroom no lo creó, o se borró)
kent repos ORG -m tp6 --without-pr
```

## Orden

`--sort` acepta:

| valor | orden |
|---|---|
| `name` (por defecto) | alfabético |
| `commits` | más commits primero |
| `comments` | más comentarios primero |
| `user:LOGIN` | más comentarios de ese usuario primero |

## Formatos de salida

`-f`, `--format`:

| formato | contenido | uso típico |
|---|---|---|
| `table` (por defecto) | tabla en la terminal | mirar el estado |
| `csv` | una fila por repo; columnas `repo, pr, pr_state, commits, pr_commits, branch_commits, reviews, verdict, total_comments, participants, url` y una columna `comments:LOGIN` por cada persona que comentó | planilla de seguimiento |
| `json` | lista de objetos con todos los datos, incluidos `comments` (diccionario) y `participants` (lista) | procesar con otros programas (`jq`) |
| `list` | un destino por línea (`ORG/repo#N`, o `ORG/repo` si no hay PR) | pasar a `kent pdf --from` |

`-o ARCHIVO` guarda el listado en un archivo en lugar de imprimirlo. Con
`table` y `-o` se guarda una versión en texto tabulado.

Los mensajes de progreso van a la salida de errores, así que redirigir la salida
estándar (`> archivo.csv` o `| kent pdf --from -`) produce un listado limpio.

## Generar los PDFs

Con `--pdf CARPETA`, después de listar se genera el PDF de cada repositorio que
pasó los filtros (los repos sin PR se omiten y se avisa):

```sh
kent repos ORG -m '^p1-2026-tp6-' --verdict approved --pdf pdfs/tp6/
```

Para los PDFs se usan el `kent.toml` y estas opciones:

| opción | |
|---|---|
| `-t`, `--template` | plantilla |
| `-c`, `--config` | `kent.toml` |
| `-v`, `--var` | variables de plantilla (repetible) |
| `-e`, `--enunciado` | consigna (con `repo:RUTA` se toma del repo de cada entrega) |
| `-M`, `--only-modified` | anexo de código solo con los archivos cambiados en el PR |

Las demás opciones de `kent pdf` (`--context`, `--no-commits`, el anexo de
código…) se toman del `kent.toml`. Para controlarlas desde la línea de comandos, usá el flujo en dos
pasos:

```sh
kent repos ORG -m tp6 --verdict approved -f list -o aprobados.txt
kent pdf --from aprobados.txt -o pdfs/ --no-commits --context 8
```

## Rendimiento

Una organización de Classroom puede tener miles de repositorios. Para no
listarlos todos:

- si `--match` contiene un texto fijo de al menos 3 caracteres (por ejemplo
  `p1-2026-tp6-` en `^p1-2026-tp6-`), kent busca primero con el buscador de
  GitHub y después aplica la regex completa sobre los resultados;
- si la regex no permite deducir un texto fijo (usa `|`, por ejemplo), o la
  búsqueda devuelve 1000 resultados o más, se listan todos los repositorios.

Como referencia, en una organización de 2443 repositorios, listar todo tarda
unos 24 s y la búsqueda unos 1,5 s. `--full-scan` desactiva la búsqueda, por si
GitHub no indexó todavía un repositorio recién creado.

Las métricas se piden en lotes de 10 repositorios, con 4 consultas en paralelo
(unos 5 s para 26 repositorios).

Todo queda en la [caché local](cache.md): repetir el listado, con los mismos u
otros filtros, tarda menos de medio segundo y no consulta GitHub durante 10
minutos. Pasado ese tiempo, kent verifica con una consulta liviana (50
repositorios por consulta) qué repositorios cambiaron y descarga solo esos.
`--max-age 0s` fuerza esa verificación y `--refresh` descarga todo de nuevo.

## Límites

Para que cada consulta sea liviana, por cada repositorio se leen a lo sumo:

- 5 PRs (los más antiguos);
- 100 commits del PR para calcular participantes (el **número** de commits es
  siempre exacto);
- 100 comentarios generales, 100 reviews y 100 hilos con hasta 50 comentarios
  cada uno.

Superar esos números en una entrega es muy raro; si pasa, los conteos por
usuario de `kent repos` pueden quedar cortos. El PDF no tiene estos límites:
`kent pdf` lee la línea de tiempo y los hilos completos.
