# Arquitectura y desarrollo

## Estructura

```
kent/
├── pyproject.toml              proyecto uv; punto de entrada `kent = "kent:main"`
├── kent.toml.example
├── docs/                       este manual
└── src/kent/
    ├── __init__.py             main(): arranca la CLI
    ├── cli.py                  comandos (typer), configuración y generación por lote
    ├── cache.py                caché en disco de las respuestas de GitHub
    ├── code.py                 código del repositorio: tarball, .gitignore y sección Typst
    ├── github.py               llamadas a `gh` y consultas GraphQL del PR
    ├── repos.py                listado de repos, métricas y filtros de `kent repos`
    ├── report.py               PR → código Typst (línea de tiempo)
    ├── diffhunk.py             parseo del diff y recorte del contexto de código
    ├── markdown.py             Markdown de GitHub (GFM + extras de GitHub) → markup Typst
    ├── images.py               descarga segura de imágenes del Markdown
    ├── typst_syntax.py         escape y literales Typst seguros
    ├── render.py               proyecto Typst temporal, plantillas y compilación
    └── typst/
        ├── kent.typ            componentes visuales
        ├── vendor/mitex/       paquete mitex 0.2.6 (LaTeX → Typst), Apache-2.0
        └── templates/
            ├── default/template.typ
            └── minimal/template.typ
```

Dependencias:
- `typer` (CLI) y `rich` (tablas);
- `markdown-it-py`, `mdit-py-plugins` (notas al pie, matemáticas) y
  `linkify-it-py` (enlaces automáticos) para el Markdown;
- `emoji` (`:shortcodes:`);
- `pathspec` (reglas de `.gitignore`);
- `typst` (compilador de Typst embebido en Python).

`mitex` está copiado en `src/kent/typst/vendor/` para no depender del gestor
de paquetes de Typst ni de la red. GitHub se consulta siempre con
el CLI `gh`, que kent ejecuta como subproceso.

## Flujo de `kent pdf`

```
destino ──parse_target──▶ (owner, repo, N)
                │
                ▼
     github.fetch_pr          2 consultas GraphQL paginadas:
                │               · datos del PR + timelineItems
                │               · reviewThreads con sus comentarios
                ▼
     report.ReportBuilder     arma main.typ: llamadas a componentes de kent.typ
                │               · markdown.md_to_typst para cada texto
                │               · diffhunk.context_window para cada hilo
                ▼
     render.build_project     carpeta temporal: kent.typ, template/, meta.json, main.typ
                │
                ▼
     typst.compile            PDF
```

### Datos de GitHub (`github.py`)

- `TIMELINE_QUERY` pide el PR y su `timelineItems` filtrado a: commits,
  comentarios, reviews, fusión, cierre, reapertura, force-push, "listo para
  revisión" y pedidos de revisión. Se pagina de a 100.
- `THREADS_QUERY` pide `reviewThreads` (de a 50) con hasta 100 comentarios por
  hilo, incluido `diffHunk`, la review a la que pertenece cada comentario y los
  datos de línea (`line`, `originalLine`, `startLine`, `diffSide`…).
- `gh()` ejecuta `gh` y convierte los errores en `GhError`.

### Armado de la línea de tiempo (`report.py`)

- Cada hilo se asigna a la review de su **primer** comentario; las respuestas
  quedan dentro del hilo.
- Las reviews `COMMENTED` sin texto y sin hilos propios se omiten (solo tienen
  respuestas a hilos ya mostrados).
- Los commits seguidos se agrupan en un solo bloque.
- Los hilos sin review visible se muestran al final.
- El resumen toma el último veredicto de cada revisor, sin que un `COMMENTED`
  reemplace un veredicto anterior.

### Contexto de código (`diffhunk.py`)

El `diffHunk` de GitHub es el bloque del diff que **termina** en la línea
comentada. `parse_hunk` asigna a cada línea su número viejo y nuevo;
`context_window` busca la línea final y la inicial (en comentarios de varias
líneas) según el lado (`LEFT` = números viejos, `RIGHT` = nuevos) y devuelve las
`context` líneas previas más el rango resaltado. Se usan `originalLine` y
`originalStartLine`, porque el bloque corresponde al commit original.

El lenguaje para el resaltado sale de la extensión (`EXT_LANG`).

### Markdown a Typst (`markdown.py`, `typst_syntax.py`)

- `markdown-it-py` en modo CommonMark con tablas, tachado, linkify, notas al
  pie (`footnote_plugin`) y matemáticas (`dollarmath_plugin`). El resto de lo
  que agrega GitHub se resuelve al recorrer el árbol:
  - listas de tareas: prefijo `[ ]`/`[x]` del primer párrafo del ítem;
  - alertas: primer renglón `[!NOTE]` de una cita;
  - `$`…`$`: un `code_inline` entre dos `$`;
  - emojis y referencias (`@user`, `#12`, SHAs, `~tachado~`): en los nodos de
    texto, fuera de enlaces;
  - muestras de color: `code_inline` con un color;
  - diagramas y `suggestion`: según el lenguaje del bloque.
- `MdContext` lleva el repositorio (para enlazar referencias), si un salto
  simple corta la línea (`breaks`), el `ImageStore` y desde dónde resolver
  rutas relativas.
- HTML: las etiquetas inline que abren y cierran en el mismo párrafo se
  emparejan (`_INLINE_WRAP`). Los bloques HTML se convierten con un parser
  tolerante (`_DomBuilder` + `_HtmlRenderer`). Un `<details>` que abre en un
  bloque HTML y cierra en otro (con Markdown en el medio) se agrupa en
  `_Renderer.blocks`.
- Las notas al pie se juntan antes de renderizar y se emiten como `#footnote`
  de Typst, con etiquetas únicas por documento (`kent-fn-<doc>-<id>`).
- El texto se escapa con `escape_markup`, que antepone `\` a **todo** signo de
  puntuación ASCII. En Typst, `\` seguido de cualquier símbolo produce el
  símbolo literal, así que ningún texto de un comentario puede romper el
  documento ni ejecutar código.
- El código (bloques, `code_inline`) y las URLs van como literales de string
  (`string_lit`) dentro de llamadas: `#raw("…")`, `#link("…")[…]`.
- Los elementos de bloque se emiten como llamadas a componentes `kent-md-*` de
  `kent.typ`, para que el estilo esté en un solo lugar.

Fórmulas: se emiten como `#kent-math-inline("…")` / `-display` / `-block`.
`kent.typ` las convierte con `mitex-convert` y un ámbito que agrega los
símbolos que mitex 0.2.6 usa y Typst 0.15 renombró (`sect` → `inter`,
`planck.reduce`). Si la compilación falla, `render.compile_pdf` prueba cada
fórmula por separado (`_formula_ok`), reemplaza las inválidas por
`#kent-math-raw-*` (LaTeX sin convertir) y recompila.

### Imágenes (`images.py`)

`ImageStore.resolve(src, repo, local_dir)` devuelve la ruta Typst
`/assets/img/<sha256>.<ext>` o `None` (y anota el motivo en `failed`):

- `https`: descarga con `urllib`, con un manejador de redirecciones que valida
  cada salto (https, host público) y quita el token si se sale de GitHub;
- relativa: del repositorio (API de contenidos, con `RepoRef`) o de la carpeta
  local del documento (sin salir de ella);
- el formato se detecta por los primeros bytes (`sniff`);
- descargas en la caché binaria (`img`), sin vencimiento.

`render.build_project` escribe `ImageStore.files` en `assets/img/`.

### Adjuntos

`code.repo_zip` arma el ZIP desde el tarball en memoria (mismas reglas de
seguridad que el anexo). `render.Attachment` se incrusta con
`pdf.attach(nombre, read("/attach/…", encoding: none), …)`, y se agrega el
recuadro `kent-attachment`.

`typst_syntax.literal` convierte valores Python (dict, list, str, int, None,
bool) a literales Typst; `Markup` marca un string como contenido (`[...]`) y
`call()` arma `#función(arg: valor)`.

### Render (`render.py`)

- `resolve_template`: ruta (relativa a la carpeta actual o a la del
  `kent.toml`) → plantilla del usuario (`config_dir()/templates`) → incluida.
- `build_project` copia la carpeta de la plantilla a `template/`, el logo a
  `assets/`, escribe `meta.json` y `main.typ`.
- `compile_pdf` llama a `typst.compile` con la carpeta como raíz.

### Código del repositorio (`code.py`)

1. `fetch_tarball` descarga el tarball del commit `headRefOid` del PR
   (`gh api repos/O/R/tarball/SHA`, un solo pedido) y lo guarda en la caché
   binaria sin vencimiento (espacio `tarball`). `_tar_members` lo lee **en
   memoria**: no extrae nada a disco, solo toma archivos regulares y descarta
   rutas con `..` o absolutas. `fetch_snapshot` decodifica cada archivo como
   texto, o `None` si es binario.
2. `GitIgnore` junta los `.gitignore` del repositorio (cada uno aplica a su
   carpeta) más los patrones de `exclude`, y decide como git: primero se mira
   si alguna carpeta antecesora está ignorada; si no, el último patrón que
   coincide, evaluando de la raíz hacia adentro, tiene la última palabra.
3. `select_files` aplica eso, el alcance (`scope`; con `modified` los archivos
   del PR salen de `github.pr_changed_files`, que pagina por REST si son más de
   100, y los omitidos van a `CodeSelection.unchanged`), el tamaño máximo y la
   cantidad máxima, y marca cada archivo como `ok`, `binary`, `large` o
   `skipped`.
4. `CodeSelection.index()` numera los archivos mostrados. `ReportBuilder`
   recibe ese índice **antes** de armar la línea de tiempo, para saber qué
   hilos se pueden enlazar. Mientras arma cada hilo:
   - le asigna un número y la etiqueta `<kent-tN>`;
   - si el hilo está vigente, registra sus líneas en `code_marks`;
   - devuelve el ancla `kent-c-<archivo>-<línea>`.
5. `build_section` genera `kent-code-summary` (árbol) y un `kent-code-file` por
   archivo. En Typst, `kent-code-file` usa `show raw.line` para numerar las
   líneas, resaltar las marcadas, poner las etiquetas `kent-c-…` y los enlaces
   a los hilos.

Typst falla si un enlace apunta a una etiqueta que no existe. Por eso
`_link_code` solo devuelve un ancla si el archivo está en el índice y la línea
existe en el archivo; y las anclas se crean justamente en las líneas marcadas.

## Caché (`cache.py`)

`Cache` guarda cada dato como JSON en `<dir>/<tipo>/<sha256 de la clave>.json`
con `created`, `fingerprint` y `data`. Las escrituras son atómicas (archivo
temporal + `os.replace`), así que las consultas en paralelo no dejan archivos
a medio escribir.

Hay una instancia global (`cache.configure()` / `cache.current()`) que la CLI
configura al empezar cada comando según `[cache]`, `--refresh`, `--offline`,
`--no-cache` y `--max-age`. Fuera de la CLI (por ejemplo, desde un script), la
caché arranca deshabilitada.

API para quien consulta GitHub:

| método | uso |
|---|---|
| `get(tipo, clave, ttl=None)` | datos si están frescos; `None` si no; en modo offline lanza `CacheMiss` si no hay entrada |
| `read(tipo, clave)` + `fresh(entrada)` | para revalidar: leer la entrada aunque esté vencida y decidir |
| `put(tipo, clave, datos, fingerprint=None)` | guardar una descarga |
| `touch(tipo, clave, entrada)` | marcar como fresca una entrada revalidada |

Patrón con revalidación (ver `github.fetch_pr` y `repos.fetch_stats`):

```python
entry = c.read("pr", key)
if c.fresh(entry):                          # fresca, u offline con entrada
    return entry.data
if c.offline:
    raise CacheMiss(...)
if entry and c.can_revalidate:              # solo en modo normal
    if huella_liviana() == entry.fingerprint:
        c.touch("pr", key, entry)
        return entry.data
data = descarga_completa()
c.put("pr", key, data, fingerprint=huella_de(data))
```

La huella que se guarda tiene que calcularse igual desde la descarga completa
y desde la consulta liviana (`_pr_fingerprint`, `_repo_fingerprint`).

## Flujo de `kent repos`

```
OWNER, --match ──literal_hint──▶ texto fijo?
        │                          ├─ sí: search_repo_names (búsqueda de GitHub, < 1000 resultados)
        │                          └─ no: list_repo_names (todos, paginado de a 100)
        ▼
  filtro por regex
        ▼
  fetch_stats       por repo: caché fresca → usar; vencida → huella (lotes de 50);
                    sin entrada o cambiado → consultas con alias r0..r9 (lotes de 10, 4 en paralelo)
        ▼
  _stats_from       RepoStats: PR elegido, commits, comentarios por usuario, participantes, veredicto
        ▼
  Filters.ok        filtros numéricos y de usuarios
        ▼
  tabla / csv / json / list  y opcionalmente _generate (los mismos PDFs que `kent pdf`)
```

`choose_pr` (en `repos.py`) es el criterio único para elegir el PR de
corrección; lo usan los dos comandos.

## Entorno de desarrollo

```sh
uv sync                    # crea .venv con las dependencias
uv run kent --help         # ejecutar sin instalar
uv tool install -e .       # instalación editable: los cambios en Python se ven sin reinstalar
```

Con la instalación editable, `kent.typ` y las plantillas se leen desde `src/`,
así que tampoco hace falta reinstalar al cambiarlos.

## Probar cambios

Todavía no hay una batería de tests automáticos. Para verificar a mano:

1. **Con un PR real:**
   ```sh
   uv run kent pdf ORG/REPO --keep /tmp/kent-build -o /tmp/prueba.pdf
   ```
   Para iterar sobre plantillas o el renderizado sin consultar GitHub, agregá
   `--offline` después de la primera ejecución. Para probar la caché sin tocar
   la real: `KENT_CACHE_DIR=/tmp/kent-cache uv run kent …`.
   y revisar el PDF. Si falla la compilación, `typst compile --root
   /tmp/kent-build /tmp/kent-build/main.typ` muestra el error con contexto.

2. **Con datos armados a mano**, para casos difíciles de Markdown: construir un
   diccionario con la forma que devuelve `github.fetch_pr` (`timeline`,
   `threads`, etc.) y pasarlo a `ReportBuilder(pr, Options()).build()` y
   `render.render(...)`. Casos que conviene cubrir:
   - texto con `#`, `$`, `@`, `[`, `]`, `\`, `//`, `<`, `>` y comillas;
   - listas anidadas, tablas, bloques de código, `suggestion`;
   - HTML (`<details>`, `<br>`, `<img>`);
   - comentarios de varias líneas, del lado `LEFT` y sobre el archivo
     (`subjectType: FILE`);
   - reviews vacías con solo respuestas;
   - hilos huérfanos.

3. **`kent repos`:** comparar los conteos con la web de GitHub para un par de
   repositorios, y verificar los formatos `csv`, `json` y `list`.

## Extender kent

**Otro tipo de evento en la línea de tiempo:** agregar el tipo a
`itemTypes` y su fragmento en `TIMELINE_QUERY`, y un caso en
`ReportBuilder.event`.

**Otro lenguaje para el resaltado:** agregar la extensión a `EXT_LANG` en
`diffhunk.py` (el nombre tiene que ser uno que reconozca Typst).

**Otra métrica o filtro en `kent repos`:** pedir el dato en `REPO_FRAGMENT`
(cuidando el costo de la consulta: los `first:` se multiplican),
calcularlo en `_stats_from`, agregarlo a `RepoStats.as_dict` / `_write_csv`, y
el filtro en `Filters` y en las opciones de `repos` en `cli.py`.

**Cambiar el aspecto del PR:** editar `kent.typ` (`kent-palette`,
`kent-labels` y los componentes).
