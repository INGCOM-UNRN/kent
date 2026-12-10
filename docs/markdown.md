# Markdown de GitHub

kent convierte a Typst el Markdown de los comentarios, las reviews, la
descripción del PR y la consigna (`--enunciado`). Soporta **GitHub Flavored
Markdown** completo y los agregados que GitHub muestra en issues, PRs y
archivos `.md`.

## Qué se soporta

### CommonMark

| elemento | ejemplo | en el PDF |
|---|---|---|
| Párrafos y saltos | `\` o dos espacios al final | salto de línea |
| Títulos | `#` … `######`, o subrayados con `===` / `---` | títulos en negrita, de tamaño decreciente; no aparecen en el índice del PDF |
| Énfasis | `*cursiva*`, `**negrita**`, `***ambas***` | igual |
| Código | `` `código` ``, bloques con ```` ``` ```` o `~~~`, o con sangría | código con resaltado de sintaxis según el lenguaje indicado |
| Listas | `-`, `*`, `+`, `1.`, `3)`, anidadas | igual, respetando el número inicial |
| Citas | `>` y anidadas | barra gris a la izquierda |
| Enlaces | `[texto](url "título")`, `<https://…>`, referencias `[texto][ref]` | enlaces activos |
| Imágenes | `![alt](url)` | la imagen (ver [Imágenes](#imágenes)) |
| Línea horizontal | `---`, `***` | línea |
| Entidades | `&copy;`, `&#169;` | © |
| Escapes | `\*no cursiva\*` | `*no cursiva*` |

### Extensiones GFM

| elemento | ejemplo | en el PDF |
|---|---|---|
| Tablas | `\| a \| b \|` con alineación `:--`, `:-:`, `--:` | tabla con encabezado en negrita y alineación por columna |
| Tachado | `~~texto~~` y `~texto~` | ~~texto~~ |
| Listas de tareas | `- [ ] pendiente`, `- [x] hecha` | casillas vacías o marcadas; si todos los ítems son tareas, sin viñetas |
| Enlaces automáticos | `https://…`, `www.ejemplo.com`, `correo@ejemplo.com` | enlaces |

### Agregados de GitHub

| elemento | ejemplo | en el PDF |
|---|---|---|
| **Alertas** | `> [!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`, `[!CAUTION]` | bloque con color, ícono y título: Nota, Consejo, Importante, Advertencia, Precaución |
| **Notas al pie** | `texto[^1]` … `[^1]: nota` | notas al pie de página, numeradas; una referencia repetida apunta a la misma nota |
| **Matemáticas** | `$x^2$`, `` $`x^2`$ ``, `$$…$$`, bloques ```` ```math ```` | fórmulas tipografiadas (ver [Matemáticas](#matemáticas)) |
| **Emojis** | `:rocket:`, `:+1:`, `:warning:` y emojis Unicode | 🚀 👍 ⚠️ |
| **Menciones** | `@usuario`, `@org/equipo` | enlace al perfil o al equipo |
| **Referencias** | `#12`, `GH-12`, `otra/repo#5` | enlace al issue o PR |
| **Commits** | `a5c3785ed8d6…` (7 a 40 caracteres hexadecimales) | enlace al commit |
| **Colores** | `` `#0969da` ``, `` `rgb(9, 105, 218)` ``, `` `hsl(212, 92%, 45%)` `` | el código con una muestra del color |
| **Sugerencias** | ```` ```suggestion ```` | bloque **Cambio sugerido**, resaltado con el lenguaje del archivo comentado |
| **Diagramas** | ```` ```mermaid ````, `geojson`, `topojson`, `stl` | el código fuente, rotulado "Diagrama mermaid (se muestra el código fuente)" |
| **Secciones plegables** | `<details><summary>Título</summary>…</details>` | caja con el título y el contenido **desplegado** (incluido el Markdown de adentro) |

Las referencias `#12`, `GH-12` y los hashes de commit se enlazan al
repositorio de la entrega. Dentro de enlaces y de código no se buscan
referencias.

### HTML

GitHub permite un subconjunto de HTML. kent convierte:

| etiquetas | resultado |
|---|---|
| `<b>`, `<strong>`, `<i>`, `<em>` | negrita, cursiva |
| `<code>`, `<kbd>`, `<samp>` | código; `<kbd>` como tecla |
| `<sub>`, `<sup>` | subíndice, superíndice |
| `<del>`, `<s>`, `<ins>`, `<u>`, `<mark>`, `<small>` | tachado, subrayado, resaltado, más chico |
| `<a href>` | enlace |
| `<br>`, `<hr>` | salto de línea, línea horizontal |
| `<img src alt width>`, `<picture>` | imagen (`width` en píxeles o `%`) |
| `<p>`, `<div align="center\|right">`, `<center>` | párrafo, con alineación |
| `<h1>` … `<h6>` | títulos |
| `<ul>`, `<ol>`, `<li>` | listas |
| `<table>`, `<tr>`, `<th>`, `<td>` | tabla |
| `<blockquote>`, `<pre>` | cita, bloque de código |
| `<details>`, `<summary>` | sección plegable (desplegada) |
| `<input type="checkbox" checked>` | casilla |
| `<!-- comentario -->` | se omite |

Las demás etiquetas se quitan y se conserva su texto.

## Saltos de línea

GitHub trata distinto los saltos simples según dónde está el texto, y kent hace
lo mismo:

- en **comentarios, reviews y descripción del PR**, un salto simple es un salto
  de línea;
- en la **consigna** (`--enunciado`, un archivo `.md`), un salto simple es un
  espacio: el párrafo continúa.

## Imágenes

Las imágenes se descargan e incrustan en el PDF, con un enlace a la original.
Si no se pueden obtener, se muestran como un enlace con el texto alternativo.

| origen | cómo se obtiene |
|---|---|
| `https://…` | se descarga |
| adjuntos de GitHub (`github.com/user-attachments/…`, `*.githubusercontent.com`) | se descarga enviando el token de `gh`, para que funcionen los de repositorios privados. Si GitHub no acepta el token para ese adjunto, queda como enlace. |
| ruta relativa en la consigna tomada del repo (`-e repo:README.md`) | se lee del repositorio, relativa a la carpeta del `.md` |
| ruta relativa en una consigna local | se lee de la carpeta del archivo (sin salir de ella) |

Formatos: PNG, JPEG, GIF, SVG y WebP. El formato se reconoce por el contenido,
no por la extensión. Las imágenes más anchas que la página se achican.

**Seguridad.** Las URLs vienen de texto escrito por otras personas, así que:

- solo se descargan URLs `https`;
- no se aceptan hosts locales ni direcciones privadas;
- el máximo es 10 MiB por imagen;
- el token de `gh` se envía solo a hosts de GitHub, y se quita si una
  redirección lleva a otro host.

Las imágenes quedan en la [caché](cache.md) y no se vuelven a descargar.
`--no-images` (o `images = false` en el `kent.toml`) desactiva la descarga.

## Matemáticas

Las fórmulas se escriben en LaTeX, como en GitHub, y se convierten a fórmulas
de Typst con [mitex](https://github.com/mitex-rs/mitex). mitex viene incluido en
kent, así que no hace falta conexión.

| sintaxis | tipo |
|---|---|
| `$x^2$` y `` $`x^2`$ `` | en línea |
| `$$…$$` en una línea, o en un bloque propio | destacada (centrada) |
| ```` ```math ```` | bloque destacado |

Para no confundir precios con fórmulas, `$5 y $10` no es una fórmula: el
contenido no puede empezar ni terminar con un espacio, ni el `$` de cierre
estar seguido por un dígito. Un `\$` escapado siempre es un signo de pesos.

Si una fórmula tiene un error de LaTeX (`\frac{` sin cerrar, un comando
desconocido), se muestra el LaTeX sin convertir, en un recuadro de código, y kent
avisa:

```
  ✓ tp6-alumno-pr1.pdf
    1 fórmula(s) LaTeX inválida(s): se muestran sin convertir
```

Las demás fórmulas del documento se convierten normalmente.

## Lo que no se reproduce

- **Diagramas** (mermaid, GeoJSON, TopoJSON, STL): se muestra el código, no el
  dibujo.
- **Secciones plegables:** en papel no hay forma de plegar; se muestran
  abiertas.
- **Videos** y otros adjuntos que no son imágenes: quedan como enlace.
- **Anclas de títulos** y enlaces internos del tipo `#titulo`: no se generan.
- **Estilos CSS** en el HTML (`style="…"`): se ignoran, salvo `align`.
