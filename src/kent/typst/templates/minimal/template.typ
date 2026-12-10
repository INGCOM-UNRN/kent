// Plantilla "minimal": sin encabezado, solo número de página.
#let conf(meta: (:), doc) = {
  set document(title: meta.at("titulo", default: "Corrección"))
  set text(font: ("Inter", "Noto Sans", "DejaVu Sans", "Libertinus Serif"), size: 10pt, lang: "es")
  show raw: set text(font: ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono"))
  show link: set text(fill: rgb("#0969da"))
  set page(paper: "a4", margin: 1.6cm, numbering: "1 / 1")
  doc
}
