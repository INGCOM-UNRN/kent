# Generar un PDF: `kent pdf`

```sh
kent pdf DESTINO [DESTINO...] [opciones]
```

Genera un PDF por cada destino con la corrección hecha en el pull request.

## Destinos

Se aceptan cuatro formas de indicar la entrega:

| forma | ejemplo |
|---|---|
| `owner/repo` | `INGCOM-UNRN-P1/p1-2026-tp6-alumno` |
| `owner/repo#N` | `INGCOM-UNRN-P1/p1-2026-tp6-alumno#2` |
| URL del repositorio | `https://github.com/INGCOM-UNRN-P1/p1-2026-tp6-alumno` |
| URL del PR | `https://github.com/INGCOM-UNRN-P1/p1-2026-tp6-alumno/pull/1` |

Se pueden pasar varios en la misma línea, o leerlos de un archivo con `--from`
(ver [Generación masiva](#generación-masiva)).

### Cómo se elige el PR

Si el destino no indica número de PR:

1. si el repositorio tiene un solo PR, se usa ese;
2. si tiene varios, se usa el titulado **Feedback** (el de GitHub Classroom);
3. si no hay ninguno con ese título, el primero que esté abierto;
4. si todos están cerrados, el más antiguo.

Cuando hay más de un PR, kent avisa cuál eligió. Para usar otro, indicalo con
`owner/repo#N`. Si el repositorio no tiene PRs, ese destino falla.

## Archivo de salida

| `-o` | resultado |
|---|---|
| sin `-o` | `REPO-prN.pdf` en la carpeta actual |
| `-o archivo.pdf` | ese archivo (solo con un destino) |
| `-o carpeta/` (o cualquier ruta que no termine en `.pdf`) | `carpeta/REPO-prN.pdf`; la carpeta se crea si no existe |

Con varios destinos, `-o` tiene que ser una carpeta.

## Qué contiene el PDF

El PDF reproduce la pestaña *Conversation* del PR en GitHub, en orden
cronológico.

### Bloque de título y página

Lo define la [plantilla](plantillas.md). La plantilla `default` muestra:

- **Encabezado de página:** logo, institución, materia y comisión a la izquierda; alumno y legajo a la derecha.
- **Pie de página:** repositorio, número de PR, fecha de generación y número de página (`n / total`).
- **Bloque de título:** título, subtítulo y una ficha con alumno, repositorio, docente,
  comisión, fecha y nota. Solo aparecen los campos que tengan valor.

En la ficha, el encabezado del PR y el pie, `ORG/REPO` es un **enlace a la URL
del repositorio original** y el número de PR es un enlace al PR. Así se llega a
la entrega desde las primeras líneas del PDF.

### Encabezado del PR

- título y número del PR;
- estado (*Abierto*, *Borrador*, *Fusionado*, *Cerrado*);
- autor, cantidad de commits y ramas (`main` → `feedback`);
- `ORG/REPO` con enlace al repositorio original, fecha de apertura, cantidad de
  archivos y líneas agregadas/quitadas.

### Resumen (`--no-summary` lo oculta)

- **Revisiones:** el último veredicto de cada revisor, como en GitHub: una
  review que solo comenta no reemplaza una aprobación o un pedido de cambios
  anterior.
- **Hilos de código:** total, resueltos, desactualizados y cantidad de
  comentarios.

### Descripción del PR (`--no-description` la oculta)

Se muestra como el primer comentario, "*autor* abrió el pull request". En
Classroom es el mensaje automático de bienvenida; conviene ocultarlo con
`description = false` en el [`kent.toml`](configuracion.md).

### Línea de tiempo

| elemento | cómo se muestra |
|---|---|
| **Commits** (`--no-commits` los oculta) | Los commits seguidos se agrupan ("6 commits"). De cada uno: título, cuerpo del mensaje resumido, autor, fecha, `+/−` y hash corto con enlace. |
| **Comentarios generales** | Tarjeta con autor, fecha (con enlace) y el texto. |
| **Reviews** | Ícono y color según el veredicto (verde = aprobó, rojo = solicitó cambios, gris = comentó). Debajo, el comentario general de la review y los hilos de código que se abrieron en ella. |
| **Eventos** (`--no-events` los oculta) | Fusión, cierre, reapertura, force-push, "listo para revisión" y pedidos de revisión. |

Las reviews sin texto que solo contienen respuestas a hilos ya mostrados se
omiten, para no repetir contenido: las respuestas aparecen dentro de su hilo.

Los hilos que no pertenecen a ninguna review visible aparecen al final, bajo
**Comentarios de código**.

### Hilos de código

Cada hilo muestra:

- **encabezado**: ruta del archivo, línea o rango ("línea 151", "líneas 3 a 5",
  o "comentario sobre el archivo"), commit sobre el que se comentó y las marcas
  **Desactualizado** (el código cambió después del comentario) y **Resuelto**
  (con quién lo resolvió);
- **fragmento de código**: las líneas del diff que preceden al comentario, con
  - número de línea anterior y nuevo,
  - fondo verde para líneas agregadas y rojo para quitadas,
  - resaltado de sintaxis según la extensión del archivo,
  - las líneas comentadas marcadas en amarillo;
- **comentarios**: el comentario original y todas sus respuestas, con autor y fecha.

El fragmento es el mismo que muestra GitHub: el diff hasta la línea comentada.
Por defecto se muestran **4 líneas** antes del comentario, como en la web.
`--context N` cambia esa cantidad y `--context -1` muestra el bloque completo
del diff (puede ser largo).

En los comentarios desactualizados se usan los números de línea del commit
original, que son los que corresponden al fragmento.

### Markdown

Los textos de comentarios, reviews, descripción y consigna admiten **GitHub
Flavored Markdown completo** y los agregados de GitHub:
- tablas, listas de tareas, tachado y enlaces automáticos;
- alertas (`> [!NOTE]`), notas al pie y fórmulas LaTeX;
- emojis `:shortcode:`, menciones y referencias `#12`;
- muestras de color, sugerencias y `<details>`;
- el HTML que GitHub permite.

Las imágenes se descargan e incrustan. Detalles en
[Markdown de GitHub](markdown.md).

### Código del repositorio (`--no-code` lo omite)

Al final del PDF, en una sección **Código del repositorio**, se anexa el código
completo de la entrega **en el último commit del PR** (el que se corrigió).

1. **Resumen:** commit (con enlace a GitHub) y cantidad de archivos mostrados,
   excluidos, binarios y demasiado grandes.
2. **Árbol de archivos:** los archivos cambiados en el PR van marcados con
   **● modificado en el PR**. Los que no se muestran indican el motivo.
3. **Cada archivo:** con su ruta como título (también como marcador del PDF,
   para saltar a un archivo desde el panel del lector), números de línea y
   resaltado de sintaxis.

**Hilos y código enlazados.** Cada hilo de la corrección tiene un número (`#3`).
Si el comentario sigue vigente (no está *Desactualizado*), es sobre el código
nuevo y no sobre líneas borradas, y el archivo está en el anexo:

- las líneas comentadas aparecen resaltadas en el código completo, con el
  número del hilo a la derecha; ese número es un enlace al hilo;
- el encabezado del hilo tiene un enlace **ver en el código ↓** a esas líneas.

Los comentarios desactualizados no se marcan, porque sus números de línea ya no
corresponden al código actual.

#### Qué archivos se incluyen

| criterio | por defecto | cómo cambiarlo |
|---|---|---|
| `.gitignore` del repositorio, incluidos los de subcarpetas, con negaciones (`!archivo`) y carpetas | se respetan: los archivos que coinciden no se muestran | `gitignore = false` en `[code]` |
| Exclusiones propias, con la misma sintaxis que `.gitignore` | ninguna | `--code-exclude PATRÓN` (repetible) o `exclude` en `[code]` |
| Alcance | todo el repositorio | `-M` / `--only-modified` (o `--code-scope modified`): solo los archivos cambiados en el PR |
| Binarios (imágenes, ejecutables…) | se listan en el árbol, sin contenido | — |
| Archivos grandes | más de 200 KiB: se listan, sin contenido | `--code-max-kb N` o `max_kb` |
| Cantidad | hasta 400 archivos; el resto se lista como omitido | `max_files` |

Como en git, si una carpeta está ignorada, nada de su contenido se muestra,
aunque otro patrón lo niegue.

Los archivos se leen como UTF-8; si no se puede, como Windows-1252 (fuentes con
tildes guardadas en Windows). Los finales de línea `CRLF` se normalizan.

#### Solo lo modificado en el PR (`-M`)

En GitHub Classroom, el PR de *Feedback* compara la rama del alumno con el
commit inicial de la plantilla. Con `-M` / `--only-modified`, el anexo muestra
**solo los archivos que el PR agrega o modifica**. Quedan afuera los que el
alumno no tocó: enunciados, `README.md`, bibliotecas y scripts de la cátedra,
`.github/`, configuración del repositorio. No hace falta mantener una lista de
exclusiones por TP.

- El árbol del principio también lista solo esos archivos. El resumen indica
  cuántos se omitieron por no tener cambios.
- Un archivo de la plantilla que el alumno sí modificó **se incluye**: es parte
  de la entrega.
- Se combina con `--code-exclude` y `.gitignore`: los patrones excluyen también
  archivos modificados.
- Si el PR cambia más de 100 archivos, la lista completa se pide aparte (una
  consulta, en caché).
- El adjunto `--attach-repo` sigue siendo el repositorio completo.

Para todo el curso, en el `kent.toml`:

```toml
[code]
scope = "modified"
```

#### Tamaño del PDF

El código completo puede ser largo: en una entrega del TP6 con la biblioteca
de pruebas de la cátedra, el PDF pasa de 2 a 109 páginas (y tarda unos 10 s).
Para dejar solo el trabajo del alumno:

```sh
kent pdf ORG/REPO -M                                        # 26 páginas
kent pdf ORG/REPO --code-exclude libs/ --code-exclude '*.md' --code-exclude tp.sh
```

o, para todo el curso, en el `kent.toml`:

```toml
[code]
exclude = ["libs/", "*.md", "tp.sh", ".deckard/", ".github/"]
```

El código se descarga una sola vez por commit y queda en la
[caché](cache.md) de forma permanente, porque un commit no cambia.

### Repositorio adjunto (`--attach-repo`)

Con `--attach-repo` (o `attach = true` en `[code]`), el PDF lleva **adentro** un
archivo `REPO-SHA.zip` con el repositorio completo en el último commit del PR:

- están **todos** los archivos del commit, incluidos binarios y los que
  coinciden con un `.gitignore`, porque es una copia fiel de la entrega. Los
  filtros de `--code-exclude` y `--code-scope` solo afectan al anexo impreso;
- no incluye la carpeta `.git` ni el historial;
- los archivos quedan dentro de una carpeta `REPO-SHA/` en el ZIP.

Al final del PDF se agrega un recuadro **📎 Adjunto** con el nombre, la cantidad
de archivos y el tamaño. El adjunto se abre desde el panel de adjuntos del
lector de PDF (Acrobat, Okular, Evince, Firefox…) o desde la terminal:

```sh
pdfdetach -list tp6-alumno-pr1.pdf
pdfdetach -save 1 tp6-alumno-pr1.pdf
```

Así, cada PDF archivado sirve también como copia de la entrega: se puede
descomprimir y compilar aunque el repositorio ya no exista.

El adjunto se arma con la misma descarga que el anexo de código: no agrega
consultas a GitHub.

### Consigna (`--enunciado`)

Si se indica una consigna, el PDF empieza con una sección **Enunciado** y la
corrección pasa a una sección **Corrección**, en página nueva. Cada sección
(Enunciado, Corrección, Código del repositorio) empieza en una página nueva.

```sh
kent pdf ORG/REPO -e consigna-tp6.md        # archivo local
kent pdf ORG/REPO -e repo:README.md         # archivo del repo de la entrega
kent pdf ORG/REPO -e repo:docs/tp.md@main   # en una rama, tag o commit concreto
```

La ruta local se busca primero desde la carpeta actual y después desde la
carpeta del `kent.toml`. Las imágenes con rutas relativas se buscan junto al
archivo (local o en el repo). Como en GitHub, en un archivo `.md` un salto de
línea simple no corta el párrafo.

## Fechas

Las fechas se muestran como `18 oct 2026, 12:44`, en la zona horaria del
sistema. Para fijar otra, usá `--tz America/Argentina/Buenos_Aires` o `tz` en
el `kent.toml`.

## Generación masiva

```sh
kent pdf ORG/tp6-ana ORG/tp6-beto ORG/tp6-carla -o pdfs/
kent pdf --from lista.txt -o pdfs/
kent repos ORG -m tp6 -f list | kent pdf --from - -o pdfs/
```

El archivo de `--from` tiene un destino por línea. Se ignoran:

- las líneas vacías y las que empiezan con `#`;
- todo lo que sigue al primer espacio, coma o punto y coma, así que sirve el CSV
  de `kent repos -f csv` (se usa la primera columna y se salta el encabezado).

Si un destino falla (sin PR, sin acceso, error de plantilla), kent sigue con
los demás, lo marca con `✗` y al final termina con código de salida 1.

## Opciones

| opción | descripción |
|---|---|
| `--from ARCHIVO` | leer destinos de un archivo; `-` = entrada estándar |
| `-o`, `--output RUTA` | archivo PDF o carpeta de salida |
| `-t`, `--template PLANTILLA` | plantilla: nombre (propia o incluida), carpeta o archivo `.typ` |
| `-c`, `--config ARCHIVO` | `kent.toml` a usar ([cómo se busca por defecto](configuracion.md#dónde-se-busca)) |
| `-v`, `--var CLAVE=VALOR` | variable para la plantilla; repetible; tiene prioridad sobre el `kent.toml` |
| `-e`, `--enunciado FUENTE` | consigna en Markdown: archivo local o `repo:RUTA[@ref]` |
| `--context N` | líneas de código previas a cada comentario (`-1` = todo el bloque del diff) |
| `--commits / --no-commits` | mostrar u ocultar los commits |
| `--events / --no-events` | mostrar u ocultar los eventos |
| `--description / --no-description` | mostrar u ocultar la descripción del PR |
| `--summary / --no-summary` | mostrar u ocultar el resumen |
| `--tz ZONA` | zona horaria de las fechas |
| `--keep CARPETA` | guardar el proyecto Typst generado (para depurar o retocar a mano) |
| `--code / --no-code` | anexar o no el código completo del repositorio |
| `--code-scope all\|modified` | todo el repositorio, o solo los archivos cambiados en el PR |
| `-M`, `--only-modified` | atajo de `--code-scope modified` |
| `--code-exclude PATRÓN` | excluir del código, con sintaxis `.gitignore`; repetible |
| `--code-max-kb N` | tamaño máximo de un archivo para mostrar su contenido |
| `--attach-repo / --no-attach-repo` | adjuntar el repositorio completo (sin `.git`) como `.zip` dentro del PDF |
| `--images / --no-images` | descargar e incrustar las imágenes del Markdown |
| `--refresh`, `--offline`, `--no-cache`, `--max-age` | control de la [caché](cache.md) |

Las opciones `--no-…` se combinan con el `kent.toml`: un elemento aparece solo
si ni la línea de comandos ni la configuración lo desactivan.

## Ejemplos

```sh
# Lo básico
kent pdf https://github.com/ORG/tp6-alumno/pull/1

# Con datos para la plantilla
kent pdf ORG/tp6-alumno -v alumno="Ana Pérez" -v legajo=12345 -v nota=8

# Solo la corrección: sin commits, eventos, mensaje de Classroom ni código
kent pdf ORG/tp6-alumno --no-commits --no-events --no-description --no-code

# Con el código, pero solo lo que cambió el alumno
kent pdf ORG/tp6-alumno -M

# Más contexto de código y otra plantilla
kent pdf ORG/tp6-alumno --context 10 -t minimal

# Revisar o retocar el Typst generado
kent pdf ORG/tp6-alumno --keep build/
typst compile --root build build/main.typ   # si tenés typst instalado
```
