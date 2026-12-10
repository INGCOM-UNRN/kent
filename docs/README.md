# Manual de kent

`kent` genera PDFs con la corrección de entregas universitarias hechas en GitHub
y revisadas en pull requests. También lista las entregas de una organización
con sus métricas, para filtrar y generar los reportes de todo un curso a la vez.

## Contenido

1. [Instalación](instalacion.md): requisitos, instalación como herramienta y actualización.
2. [Generar un PDF: `kent pdf`](pdf.md): qué incluye el PDF, cómo se elige el PR y todas las opciones.
3. [Listar entregas y reportes masivos: `kent repos`](repos.md): métricas, filtros, formatos de salida y generación masiva.
4. [Configuración: `kent.toml`](configuracion.md): dónde se busca, claves disponibles y variables de plantilla.
5. [Markdown de GitHub](markdown.md): qué se soporta, imágenes y fórmulas.
6. [Plantillas](plantillas.md): cómo funcionan, cómo crear una propia y referencia de `meta`.
7. [Recetas para el docente](recetas.md): flujos habituales de una cursada.
8. [Referencia de comandos](comandos.md): todas las opciones en un solo lugar.
9. [Caché local](cache.md): cómo se evitan consultas repetidas a GitHub y cómo trabajar sin conexión.
10. [Solución de problemas](problemas.md).
11. [Arquitectura y desarrollo](desarrollo.md): módulos, consultas a GitHub y cómo extender kent.

## Vista rápida

```sh
uv tool install .                                   # instalar
kent init-config --global                           # datos de la materia (una sola vez)

kent pdf ORG/tp6-alumno                             # PDF de una entrega
kent repos ORG -m '^p1-2026-tp6-'                   # tabla con todas las entregas del TP6
kent repos ORG -m '^p1-2026-tp6-' --pdf pdfs/       # PDF de todas
```

## Conceptos

- **Entrega**: un repositorio, normalmente creado por GitHub Classroom
  (`org/tpN-alumno`).
- **PR de corrección**: el pull request donde se corrige la entrega. En
  Classroom es el PR **Feedback** (de `main` hacia `feedback`). Casi siempre hay
  uno solo por repositorio; si hay varios, kent elige uno (ver
  [cómo se elige el PR](pdf.md#cómo-se-elige-el-pr)).
- **Review**: una revisión enviada en el PR (aprobada, con cambios solicitados o
  solo comentada). Puede tener un comentario general y comentarios en el código.
- **Hilo**: un comentario sobre una o más líneas de código, con sus respuestas.
- **Plantilla**: archivo Typst que define la página (encabezado, pie, bloque
  de título). El contenido del PR lo dibuja kent.
