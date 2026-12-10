# kent

Genera PDFs con la corrección de entregas universitarias hechas en GitHub y
corregidas en pull requests, por ejemplo el PR **Feedback** de GitHub
Classroom. También lista las entregas de toda una organización con sus
métricas, para filtrarlas y generar los reportes del curso de una vez.

- **Vista igual a la del PR en GitHub:** reviews con su veredicto, comentarios
  generales, commits y eventos, en orden cronológico.
- **Comentarios en el código con su contexto:** el fragmento del diff con
  números de línea, `+`/`−`, resaltado de sintaxis, líneas comentadas marcadas,
  respuestas del hilo y marcas *Resuelto* / *Desactualizado*.
- **GitHub Flavored Markdown completo:**
  - tablas, tareas, alertas y notas al pie;
  - fórmulas LaTeX, emojis, menciones y referencias;
  - `<details>` y el HTML de GitHub;
  - imágenes incrustadas.
- **Código completo del repositorio** al final del informe, respetando los
  `.gitignore`. Las líneas comentadas quedan marcadas y enlazadas con su hilo
  de corrección, y cada archivo es un marcador del PDF. Opcionalmente, el
  repositorio completo (sin `.git`) va **adjunto** al PDF como `.zip`.
- **Plantillas Typst** para encabezado, pie y bloque de título, con variables
  (alumno, materia, nota…) desde un `kent.toml` o la línea de comandos.
- **Listado masivo** (`kent repos`): commits, veredicto, comentarios por
  usuario y participantes de cada entrega, con filtros, exportación a
  CSV/JSON y generación de PDFs en lote.
- **Repositorios privados:** usa `gh`, así que alcanza con tener acceso desde
  tu cuenta. No hace falta instalar Typst.
- **Caché local:** las respuestas de GitHub se guardan en disco y solo se
  vuelven a descargar si cambiaron. Repetir un listado o un PDF no vuelve a
  consultar la API, y con `--offline` se trabaja sin conexión.

## Instalación

Requiere [uv](https://docs.astral.sh/uv/) y [GitHub CLI](https://cli.github.com/)
con la sesión iniciada (`gh auth login`).

```sh
uv tool install .              # desde este repositorio
uv tool install --reinstall .  # para actualizar
```

## Uso rápido

```sh
# Configuración de la materia (una vez)
kent init-config --global
$EDITOR ~/.config/kent/kent.toml

# PDF de una entrega
kent pdf ORG/p1-2026-tp6-alumno
kent pdf https://github.com/ORG/p1-2026-tp6-alumno/pull/1 -v nota=8 -o devolucion.pdf

# Estado de todas las entregas de un TP
kent repos ORG -m '^p1-2026-tp6-'

# Las que todavía no comenté
kent repos ORG -m '^p1-2026-tp6-' --max-comments MI_LOGIN=0

# Planilla y PDFs de las aprobadas
kent repos ORG -m '^p1-2026-tp6-' -f csv -o tp6.csv
kent repos ORG -m '^p1-2026-tp6-' --verdict approved --pdf pdfs/tp6/
```

## Comandos

| comando | |
|---|---|
| `kent pdf` | genera el PDF de uno o más PRs |
| `kent repos` | lista entregas de una organización con métricas y filtros; `--pdf` genera en lote |
| `kent templates` | lista las plantillas disponibles |
| `kent paths` | muestra qué configuración y plantillas se usan |
| `kent init-config` | crea un `kent.toml` de ejemplo (`--global` para el del usuario) |
| `kent init-template` | copia una plantilla para personalizarla (`--user` para usarla por nombre) |
| `kent cache` | `info` y `clear`: administra la caché local |

## Licencias de terceros

kent incluye [mitex](https://github.com/mitex-rs/mitex) 0.2.6
(Apache-2.0, ver `src/kent/typst/vendor/mitex/LICENSE`) para convertir fórmulas
LaTeX.

## Documentación

El manual completo está en [`docs/`](docs/README.md):

- [Instalación](docs/instalacion.md)
- [Generar un PDF: `kent pdf`](docs/pdf.md)
- [Listar entregas y reportes masivos: `kent repos`](docs/repos.md)
- [Configuración: `kent.toml`](docs/configuracion.md)
- [Markdown de GitHub](docs/markdown.md)
- [Plantillas](docs/plantillas.md)
- [Recetas para el docente](docs/recetas.md)
- [Referencia de comandos](docs/comandos.md)
- [Caché local](docs/cache.md)
- [Solución de problemas](docs/problemas.md)
- [Arquitectura y desarrollo](docs/desarrollo.md)
