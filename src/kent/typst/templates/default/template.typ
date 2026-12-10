// Plantilla "default" de kent.
//
// Una plantilla es una carpeta con un `template.typ` que exporta
//   #let conf(meta: (:), doc) = ...
// `meta` es un diccionario con los valores de [meta] del kent.toml, las
// opciones --var y algunos campos que completa kent:
//   repo, repo_url, pr, pr_url, pr_title, autor (login del autor del PR),
//   generado (fecha de generación), logo (ruta absoluta dentro del proyecto o none)
// Los demás archivos de la carpeta (imágenes, fuentes...) se copian junto a él.

#let conf(meta: (:), doc) = {
  let m(key, default: none) = meta.at(key, default: default)
  // owner/repo con enlace al repositorio original
  let repo = if m("repo") == none { none } else if m("repo_url") == none { m("repo") } else {
    link(m("repo_url"), m("repo"))
  }
  let titulo = m("titulo", default: "Corrección de " + m("repo", default: "la entrega").split("/").last())
  let alumno = m("alumno", default: m("autor"))

  set document(title: titulo, author: (m("docente", default: ""),).filter(x => x != ""))
  set text(font: ("Inter", "Noto Sans", "DejaVu Sans", "Libertinus Serif"), size: 10pt, lang: "es")
  show raw: set text(font: ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono"))
  set par(justify: false, leading: 0.6em)
  show link: set text(fill: rgb("#0969da"))
  show heading.where(level: 1): it => block(above: 1.4em, below: 0.9em, {
    set text(size: 1.4em, weight: "bold")
    it.body
    v(-0.4em)
    line(length: 100%, stroke: 0.8pt + rgb("#d0d7de"))
  })

  set page(
    paper: "a4",
    margin: (x: 1.8cm, top: 2.6cm, bottom: 2.2cm),
    header: context {
      set text(size: 8.5pt, fill: rgb("#59636e"))
      grid(
        columns: (auto, 1fr, auto),
        column-gutter: 0.8em,
        align: horizon,
        if m("logo") != none { image(m("logo"), height: 1.1cm) },
        {
          if m("institucion") != none { strong(m("institucion")); linebreak() }
          if m("materia") != none { m("materia") }
          if m("comision") != none [ — #m("comision")]
        },
        align(right, {
          if alumno != none { strong(alumno); linebreak() }
          if m("legajo") != none [Legajo #m("legajo")]
        }),
      )
      v(-0.3em)
      line(length: 100%, stroke: 0.5pt + rgb("#d0d7de"))
    },
    footer: context {
      set text(size: 8pt, fill: rgb("#59636e"))
      line(length: 100%, stroke: 0.5pt + rgb("#d0d7de"))
      v(-0.3em)
      grid(
        columns: (1fr, auto),
        [#repo #if m("pr") != none [· #if m("pr_url") != none { link(m("pr_url"))[PR \##m("pr")] } else [PR \##m("pr")]] · generado el #m("generado", default: "")],
        counter(page).display("1 / 1", both: true),
      )
    },
  )

  // Bloque de título
  block(width: 100%, below: 1.5em, {
    text(size: 1.9em, weight: "bold", titulo)
    if m("subtitulo") != none {
      linebreak()
      text(size: 1.2em, fill: rgb("#59636e"), m("subtitulo"))
    }
    v(0.4em)
    let fields = (
      ("Alumno/a", alumno),
      ("Repositorio", repo),
      ("Docente", m("docente")),
      ("Comisión", m("comision")),
      ("Fecha", m("fecha")),
      ("Nota", m("nota")),
    ).filter(f => f.at(1) != none)
    if fields.len() > 0 {
      grid(
        columns: (auto, 1fr),
        column-gutter: 1em,
        row-gutter: 0.45em,
        ..fields.map(f => (text(fill: rgb("#59636e"), f.at(0)), strong(f.at(1)))).flatten(),
      )
    }
  })

  doc
}
