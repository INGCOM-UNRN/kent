# Plantillas

La plantilla define **la página**: tamaño, márgenes, fuentes, encabezado, pie y
bloque de título. El contenido del PR (línea de tiempo, reviews, hilos) lo
dibujan siempre los componentes de kent, que se adaptan al tamaño de letra de la
plantilla.

## Plantillas incluidas

| nombre | descripción |
|---|---|
| `default` | A4. Encabezado con logo, institución, materia, comisión, alumno y legajo; pie con repositorio y PR (con enlaces), fecha de generación y página `n / total`; bloque de título con ficha (alumno, repositorio con enlace, docente, comisión, fecha, nota). |
| `minimal` | A4 sin encabezado ni bloque de título; solo el número de página. Útil para imprimir o para adjuntar a otro documento. |

```sh
kent templates          # lista las plantillas propias y las incluidas
```

## Elegir la plantilla

Con `-t` en la línea de comandos o `template` en el `kent.toml`. El valor puede ser:

| valor | ejemplo | se busca |
|---|---|---|
| ruta a una carpeta con `template.typ` | `-t ./plantillas/unrn` | relativa a la carpeta actual (o a la del `kent.toml` si viene de ahí) |
| ruta a un archivo `.typ` | `-t ./mi-plantilla.typ` | ídem |
| nombre | `-t unrn` | primero en `~/.config/kent/templates/unrn/`, después entre las incluidas |

Una carpeta en `~/.config/kent/templates/` con el mismo nombre que una incluida
(por ejemplo `default`) la reemplaza.

## Crear una plantilla

Lo más simple es partir de una incluida:

```sh
kent init-template unrn --user                # → ~/.config/kent/templates/unrn/, se usa con -t unrn
kent init-template ./plantillas/unrn          # → carpeta del proyecto, se usa con -t ./plantillas/unrn
kent init-template corta --user --base minimal
```

Después editá `template.typ`. Los cambios se ven en el próximo `kent pdf`, sin
reinstalar nada.

## Cómo se arma el documento

kent crea un proyecto Typst temporal con esta estructura:

```
main.typ            ← generado por kent
kent.typ            ← componentes visuales del PR
meta.json           ← variables de la plantilla
template/           ← copia de la carpeta de la plantilla
  template.typ
  (demás archivos de la plantilla)
assets/logo.png     ← si se configuró un logo
```

y `main.typ` hace:

```typst
#import "/kent.typ": *
#import "/template/template.typ": conf
#show: conf.with(meta: json("/meta.json"))

// contenido del PR (y, si hay consigna, "= Enunciado" y "= Corrección")
```

La raíz del proyecto es esa carpeta: las rutas que empiezan con `/` son
relativas a ella. Con `kent pdf --keep CARPETA` el proyecto queda guardado para
inspeccionarlo.

## Contrato de la plantilla

El archivo `template.typ` tiene que exportar una función `conf`:

```typst
#let conf(meta: (:), doc) = {
  set page(...)
  set text(...)
  // bloque de título (opcional)
  doc
}
```

- `meta` es un diccionario con las variables ([ver abajo](#variables-meta)).
  Las claves que no se configuraron **no existen**: siempre leelas con
  `meta.at("clave", default: none)`.
- `doc` es el contenido generado por kent. La función tiene que devolverlo
  (normalmente al final).
- Todo lo que se escriba antes de `doc` aparece al principio del PDF, antes del
  encabezado del PR.

### Archivos adicionales

La carpeta de la plantilla se copia completa, así que se pueden incluir
imágenes, fuentes u otros `.typ` y referenciarlos con rutas relativas a
`template.typ`:

```typst
#import "colores.typ": azul
#let escudo = image("escudo.svg", height: 1cm)
```

### Fuentes

kent usa las fuentes instaladas en el sistema y las que trae Typst (Libertinus
Serif, New Computer Modern, DejaVu Sans Mono). Las plantillas incluidas piden
una lista de alternativas:

```typst
set text(font: ("Inter", "Noto Sans", "DejaVu Sans", "Libertinus Serif"))
show raw: set text(font: ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono"))
```

y Typst usa la primera que encuentre. Para un resultado igual en todas las
computadoras, poné una lista con fuentes que estén en todas, o una fuente
incluida en Typst.

### Títulos de sección

Cuando hay consigna, kent agrega títulos de nivel 1 (`= Enunciado`,
`= Corrección`). La plantilla puede darles estilo con
`show heading.where(level: 1): ...`. Los títulos dentro de comentarios **no**
son títulos de Typst (no aparecen en un índice ni heredan ese estilo).

## Variables (`meta`)

### Completadas por kent

| clave | contenido |
|---|---|
| `repo` | `owner/repo` |
| `repo_url` | URL del repositorio (para enlazar `repo`: `link(meta.repo_url, meta.repo)`) |
| `pr` | número del PR (entero) |
| `pr_url` | URL del PR |
| `pr_title` | título del PR |
| `autor` | login del autor del PR |
| `generado` | fecha y hora de generación (`9 dic 2026, 16:22`) |
| `logo` | ruta de la imagen para usar con `image(meta.logo)`, o `none` |

### Configurables

Vienen de `[meta]` en el `kent.toml` y de `-v clave=valor`; pueden reemplazar a
las anteriores. La plantilla `default` usa:

| clave | dónde aparece |
|---|---|
| `titulo` | título grande. Por defecto: "Corrección de *nombre-del-repo*" |
| `subtitulo` | debajo del título |
| `institucion` | encabezado, en negrita |
| `materia` | encabezado |
| `comision` | encabezado (después de la materia) y ficha |
| `alumno` | encabezado a la derecha y ficha. Por defecto: el login del autor del PR |
| `repo`, `repo_url` | ficha ("Repositorio") y pie, como enlace al repositorio original |
| `legajo` | encabezado, debajo del alumno |
| `docente` | ficha y autor del PDF (metadatos) |
| `fecha` | ficha |
| `nota` | ficha |
| `logo` | encabezado, a la izquierda (1,1 cm de alto) |

La plantilla `minimal` solo usa `titulo`, como título del documento en los
metadatos del PDF.

Los valores llegan como **texto** (excepto `pr` y `logo`). Si una plantilla
necesita un número, convertilo: `int(meta.nota)`.

## Ejemplo: plantilla de cátedra

`~/.config/kent/templates/catedra/template.typ`:

```typst
#let conf(meta: (:), doc) = {
  let m(k, default: none) = meta.at(k, default: default)
  set text(font: "Libertinus Serif", size: 11pt, lang: "es")
  show raw: set text(font: "DejaVu Sans Mono")
  set page(
    paper: "a4",
    margin: (x: 2cm, top: 3cm, bottom: 2.5cm),
    header: [
      #image("escudo.png", height: 1.2cm) #h(1fr)
      #smallcaps(m("materia", default: "")) · #m("comision", default: "")
      #line(length: 100%)
    ],
    footer: context [
      #m("repo") #h(1fr) #counter(page).display("1 de 1", both: true)
    ],
  )

  align(center)[
    #text(size: 18pt, weight: "bold", m("titulo", default: "Devolución"))\
    #m("alumno", default: m("autor"))
    #if m("nota") != none [ — Nota: *#m("nota")*]
  ]
  v(1em)
  doc
}
```

con `escudo.png` en la misma carpeta, y en el `kent.toml`:

```toml
template = "catedra"

[meta]
materia = "Programación I"
comision = "Comisión A"
titulo = "Devolución TP6"
```

## Componentes de kent (`kent.typ`)

Los componentes que dibujan el PR están en `src/kent/typst/kent.typ`. Las
plantillas pueden importarlos (`#import "/kent.typ": *`), por ejemplo para
reutilizar `kent-avatar` o `kent-badge` en el encabezado.

| componente | dibuja |
|---|---|
| `kent-pr-header` | encabezado del PR |
| `kent-summary` | resumen de revisiones e hilos |
| `kent-comment` | comentario general (y descripción del PR) |
| `kent-commits` | grupo de commits |
| `kent-review` | review con su comentario general e hilos |
| `kent-thread` | hilo de código: fragmento del diff y comentarios |
| `kent-event` | evento (merge, cierre…) |
| `kent-avatar`, `kent-badge`, `kent-state-badge` | piezas chicas |
| `kent-md-*`, `kent-suggestion` | elementos de Markdown (títulos, código, citas, tablas, imágenes, sugerencias) |

Los colores están en `kent-palette`, los textos de estados y veredictos
("Abierto", "aprobó estos cambios"…) en `kent-labels`, y el resto de los textos
("Desactualizado", "Cambio sugerido"…) dentro de cada componente. Todo se define
en el propio `kent.typ`, así que **una plantilla no puede cambiarlos**: hay que
editar ese archivo y reinstalar kent (`uv tool install --reinstall .`).
