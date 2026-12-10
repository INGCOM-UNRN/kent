// kent.typ — componentes para renderizar un pull request al estilo de GitHub.
// Los colores y textos se ajustan editando `kent-palette` y `kent-labels`.

#let kent-palette = (
  border: rgb("#d0d7de"),
  header-bg: rgb("#f6f8fa"),
  muted: rgb("#59636e"),
  accent: rgb("#0969da"),
  green: rgb("#1a7f37"),
  green-bg: rgb("#dafbe1"),
  red: rgb("#cf222e"),
  red-bg: rgb("#ffebe9"),
  purple: rgb("#8250df"),
  yellow: rgb("#9a6700"),
  yellow-bg: rgb("#fff8c5"),
  hl: rgb("#fff8c5"),
  add-bg: rgb("#e6ffec"),
  add-num: rgb("#ccffd8"),
  del-bg: rgb("#ffebe9"),
  del-num: rgb("#ffd7d5"),
)

#let kent-labels = (
  OPEN: "Abierto",
  DRAFT: "Borrador",
  CLOSED: "Cerrado",
  MERGED: "Fusionado",
  APPROVED: "aprobó estos cambios",
  CHANGES_REQUESTED: "solicitó cambios",
  COMMENTED: "revisó",
  DISMISSED: "revisó (descartada)",
  PENDING: "revisión pendiente",
  ORPHAN: "Comentarios de código",
  approved: "Aprobado",
  changes: "Cambios solicitados",
  commented: "Comentado",
)

#import "/vendor/mitex/lib.typ": mitex-convert, mitex-scope

#let _p = kent-palette
#let _l = kent-labels

// ---------------------------------------------------------------- utilidades

#let _avatar-colors = (
  rgb("#0969da"), rgb("#8250df"), rgb("#bf3989"), rgb("#1a7f37"),
  rgb("#bc4c00"), rgb("#9a6700"), rgb("#57606a"), rgb("#cf222e"),
)

#let kent-avatar(login, size: 1.6em) = {
  let h = login.codepoints().fold(7, (acc, c) => calc.rem(acc * 31 + str.to-unicode(c), 9973))
  let col = _avatar-colors.at(calc.rem(h, _avatar-colors.len()))
  let initial = if login.len() > 0 { upper(login.codepoints().first()) } else { "?" }
  box(
    width: size, height: size, radius: 50%, fill: col.lighten(80%), stroke: 0.5pt + col.lighten(40%),
    align(center + horizon, text(fill: col.darken(20%), weight: "bold", size: size * 0.5, initial)),
  )
}

#let kent-badge(body, fill: _p.muted, bg: none, stroke: none) = box(
  inset: (x: 0.5em, y: 0.25em),
  radius: 1em,
  fill: if bg == none { fill } else { bg },
  stroke: stroke,
  text(size: 0.8em, weight: "semibold", fill: if bg == none { white } else { fill }, body),
)

#let kent-state-badge(state) = {
  let (col, label) = if state == "OPEN" { (_p.green, _l.OPEN) }
    else if state == "MERGED" { (_p.purple, _l.MERGED) }
    else if state == "CLOSED" { (_p.red, _l.CLOSED) }
    else { (_p.muted, _l.DRAFT) }
  kent-badge(fill: col, label)
}

#let _maybe-link(url, body) = if url == none { body } else { link(url, body) }

#let _icon(kind) = {
  let (col, sym) = if kind == "APPROVED" { (_p.green, "✓") }
    else if kind == "CHANGES_REQUESTED" { (_p.red, "±") }
    else if kind == "merged" { (_p.purple, "⑂") }
    else if kind == "closed" { (_p.red, "×") }
    else if kind == "reopened" { (_p.green, "↺") }
    else if kind == "commit" { (_p.muted, "•") }
    else if kind == "push" { (_p.muted, "↑") }
    else { (_p.muted, "●") }
  box(
    width: 1.5em, height: 1.5em, radius: 50%,
    fill: if kind in ("APPROVED", "CHANGES_REQUESTED", "merged", "closed", "reopened") { col } else { _p.header-bg },
    stroke: 0.5pt + _p.border,
    align(center + horizon, text(size: 0.85em, weight: "bold",
      fill: if kind in ("APPROVED", "CHANGES_REQUESTED", "merged", "closed", "reopened") { white } else { col },
      sym)),
  )
}

// Fila de la línea de tiempo: ícono/avatar a la izquierda + contenido.
#let _timeline-row(marker, body) = grid(
  columns: (2em, 1fr),
  column-gutter: 0.6em,
  align(center, marker),
  body,
)

#let _card(header, body, stroke-col: _p.border, header-fill: _p.header-bg) = block(
  width: 100%,
  stroke: 0.6pt + stroke-col,
  radius: 4pt,
  clip: true,
  breakable: true,
  {
    block(width: 100%, fill: header-fill, inset: (x: 0.8em, y: 0.5em), below: 0pt,
      text(size: 0.9em, header))
    if body != none and body != [] {
      line(length: 100%, stroke: 0.6pt + stroke-col)
      block(width: 100%, inset: (x: 0.8em, y: 0.6em), above: 0pt, body)
    }
  },
)

// --------------------------------------------------------- markdown helpers

#let kent-md-heading(level, body) = block(above: 0.9em, below: 0.5em,
  text(size: (1.35em, 1.2em, 1.08em, 1em, 0.95em, 0.9em).at(level - 1), weight: "bold", body))

#let kent-md-code(r) = block(
  width: 100%, fill: _p.header-bg, inset: 0.7em, radius: 4pt, breakable: true,
  text(size: 0.85em, r),
)

#let kent-md-quote(body) = block(
  inset: (left: 0.9em, y: 0.2em),
  stroke: (left: 2.5pt + _p.border),
  text(fill: _p.muted, body),
)

#let kent-md-hr() = line(length: 100%, stroke: 1pt + _p.border)

#let kent-md-table(..args) = text(size: 0.9em, table(
  stroke: 0.5pt + _p.border, inset: 0.45em, ..args,
))

#let kent-md-image(src, alt) = box(
  inset: (x: 0.3em, y: 0.15em), radius: 3pt, stroke: 0.5pt + _p.border, fill: _p.header-bg,
  text(size: 0.85em, fill: _p.muted)[🖼 #link(src, if alt == "" { "imagen" } else { alt })],
)

// Matemática (LaTeX de GitHub vía mitex). Las fórmulas que mitex no puede
// convertir se reemplazan por kent-math-raw-* y se muestra el LaTeX tal cual.
#let _math-raw(src, block: false) = if block {
  kent-md-code(raw(block: true, lang: "latex", src))
} else { box(inset: (x: 0.2em), fill: _p.header-bg, radius: 2pt, raw(src)) }
// mitex 0.2.6 emite nombres de símbolos que Typst 0.15 ya no tiene.
#let _mitex-scope = mitex-scope + (
  sect: sym.inter,
  planck: symbol("ℎ", ("reduce", "ħ")),
)
#let _mitex(src, block) = math.equation(
  block: block,
  eval("$" + mitex-convert(mode: "math", src) + "$", scope: _mitex-scope),
)
#let kent-math-inline(src) = _mitex(src, false)
#let kent-math-display(src) = _mitex(src, true)
#let kent-math-block(src) = block(width: 100%, _mitex(src, true))
#let kent-math-raw-inline(src) = _math-raw(src)
#let kent-math-raw-display(src) = _math-raw(src, block: true)
#let kent-math-raw-block(src) = _math-raw(src, block: true)

#let _alert-style = (
  NOTE: (rgb("#0969da"), "ⓘ", "Nota"),
  TIP: (rgb("#1a7f37"), "✦", "Consejo"),
  IMPORTANT: (rgb("#8250df"), "!", "Importante"),
  WARNING: (rgb("#9a6700"), "⚠", "Advertencia"),
  CAUTION: (rgb("#cf222e"), "⛔", "Precaución"),
)

#let kent-md-alert(kind, body) = {
  let (col, sym, title) = _alert-style.at(kind, default: (_p.muted, "●", kind))
  block(
    width: 100%, inset: (left: 0.9em, y: 0.35em, right: 0.4em), stroke: (left: 2.5pt + col),
    breakable: true,
    {
      text(fill: col, weight: "semibold")[#sym #title]
      block(above: 0.5em, body)
    },
  )
}

#let kent-md-check(checked) = box(
  width: 0.85em, height: 0.85em, baseline: 0.1em, radius: 2pt,
  stroke: 0.7pt + if checked { _p.accent } else { _p.muted },
  fill: if checked { _p.accent } else { none },
  if checked { align(center + horizon, text(fill: white, size: 0.7em, weight: "bold", "✓")) },
)

#let kent-md-details(summary, body) = block(
  width: 100%, stroke: 0.6pt + _p.border, radius: 4pt, clip: true, breakable: true,
  {
    block(width: 100%, fill: _p.header-bg, inset: (x: 0.7em, y: 0.4em), below: 0pt,
      text(weight: "semibold")[▾ #summary])
    if body != [] { block(width: 100%, inset: 0.7em, above: 0pt, body) }
  },
)

#let kent-md-diagram(lang, src) = block(
  width: 100%, stroke: 0.6pt + _p.border, radius: 4pt, clip: true, breakable: true,
  {
    block(width: 100%, fill: _p.header-bg, inset: (x: 0.7em, y: 0.4em), below: 0pt,
      text(size: 0.8em, weight: "semibold", fill: _p.muted)[Diagrama #lang (se muestra el código fuente)])
    block(width: 100%, inset: 0.7em, above: 0pt, text(size: 0.85em, raw(block: true, lang: lang, src)))
  },
)

#let kent-md-kbd(body) = box(
  inset: (x: 0.3em, y: 0.15em), radius: 3pt, fill: _p.header-bg,
  stroke: (paint: _p.border, thickness: 0.6pt), text(size: 0.85em, font: "DejaVu Sans Mono", body),
)

#let kent-md-code-inline(body) = box(
  inset: (x: 0.2em), radius: 2pt, fill: _p.header-bg, text(font: "DejaVu Sans Mono", size: 0.9em, body),
)

#let _parse-color(s) = {
  let t = lower(s.trim())
  if t.starts-with("#") { return rgb(t) }
  let nums = t.matches(regex("\\d+")).map(m => int(m.text))
  if t.starts-with("rgb") and nums.len() == 3 { return rgb(..nums) }
  if t.starts-with("hsl") and nums.len() == 3 {
    return color.hsl(nums.at(0) * 1deg, nums.at(1) * 1%, nums.at(2) * 1%)
  }
  none
}

#let kent-md-color(s) = {
  let c = _parse-color(s)
  box(inset: (x: 0.25em, y: 0.1em), radius: 2pt, fill: _p.header-bg, {
    raw(s)
    if c != none { h(0.25em); box(width: 0.7em, height: 0.7em, radius: 50%, fill: c, baseline: 0.05em) }
  })
}

#let kent-md-img(path, alt, url, width: auto) = block(
  above: 0.6em, below: 0.6em,
  layout(size => {
    // Las imágenes nunca superan el ancho disponible.
    let w = if type(width) == length { calc.min(width, size.width) } else { width }
    let img = image(path, alt: if alt == "" { none } else { alt }, width: w, fit: "contain")
    let nat = measure(img)
    link(url, if w == auto and nat.width > size.width { image(path, width: 100%) } else { img })
  }),
)

#let kent-attachment(name: "", size: 0, files: 0, description: "") = block(
  width: 100%, inset: 0.8em, radius: 4pt, stroke: 0.6pt + _p.border, above: 1.2em,
  text(size: 0.9em)[
    📎 *Adjunto:* #raw(name) · #files archivos ·
    #if size < 1024 * 1024 [#calc.round(size / 1024, digits: 1) KiB] else [#calc.round(size / 1024 / 1024, digits: 1) MiB] \
    #text(fill: _p.muted)[#description Se abre desde el panel de adjuntos del lector de PDF.]
  ],
)

#let kent-suggestion(r) = block(
  width: 100%, stroke: 0.6pt + _p.border, radius: 4pt, clip: true, breakable: true,
  {
    block(width: 100%, fill: _p.header-bg, inset: (x: 0.7em, y: 0.4em), below: 0pt,
      text(size: 0.8em, weight: "semibold", fill: _p.muted)[Cambio sugerido])
    block(width: 100%, fill: _p.add-bg, inset: 0.7em, above: 0pt, text(size: 0.85em, r))
  },
)

// ---------------------------------------------------------------- bloques

#let kent-pr-header(
  number: 0, title: "", url: none, repo: "", repo-url: none, state: "OPEN", author: "",
  base: "", head: "", created: "", commits: 0, files: 0, additions: 0, deletions: 0,
) = block(width: 100%, below: 1.2em, {
  text(size: 1.6em, weight: "bold")[#title #text(fill: _p.muted, weight: "regular", _maybe-link(url, [\##number]))]
  v(0.2em)
  set text(size: 0.9em)
  kent-state-badge(state)
  h(0.5em)
  [*#author* quiere fusionar #commits commit#if commits != 1 [s] en ]
  box(fill: rgb("#ddf4ff"), inset: (x: 0.3em, y: 0.1em), radius: 3pt, raw(base))
  [ desde ]
  box(fill: rgb("#ddf4ff"), inset: (x: 0.3em, y: 0.1em), radius: 3pt, raw(head))
  linebreak()
  text(fill: _p.muted)[
    #_maybe-link(repo-url, repo) · abierto el #created · #files archivo#if files != 1 [s] ·
    #text(fill: _p.green)[+#additions] #text(fill: _p.red)[−#deletions]
  ]
  v(0.3em)
  line(length: 100%, stroke: 0.6pt + _p.border)
})

#let kent-summary(reviewers: (), threads: 0, resolved: 0, outdated: 0, comments: 0) = {
  if reviewers.len() == 0 and threads == 0 { return }
  block(width: 100%, below: 1.2em, inset: 0.8em, radius: 4pt, stroke: 0.6pt + _p.border, {
    set text(size: 0.9em)
    grid(
      columns: (1fr, auto),
      column-gutter: 1em,
      {
        text(weight: "bold")[Revisiones]
        v(0.2em)
        if reviewers.len() == 0 { text(fill: _p.muted)[Sin revisiones] }
        for r in reviewers {
          let (col, lab) = if r.state == "APPROVED" { (_p.green, _l.approved) }
            else if r.state == "CHANGES_REQUESTED" { (_p.red, _l.changes) }
            else { (_p.muted, _l.commented) }
          block(above: 0.4em, below: 0.4em)[
            #box(baseline: 30%, kent-avatar(r.login, size: 1.3em)) *#r.login* ·
            #text(fill: col, weight: "semibold", lab) #text(fill: _p.muted)[· #r.date]
          ]
        }
      },
      align(right, {
        text(weight: "bold")[Hilos de código]
        v(0.2em)
        [#threads en total] ; linebreak()
        text(fill: _p.green)[#resolved resueltos] ; linebreak()
        text(fill: _p.yellow)[#outdated desactualizados] ; linebreak()
        text(fill: _p.muted)[#comments comentarios]
      }),
    )
  })
}

#let kent-comment(author: "", date: "", url: none, action: "comentó", body: []) = block(
  width: 100%, above: 1em, below: 1em,
  _timeline-row(
    kent-avatar(author),
    _card([*#author* #action #text(fill: _p.muted)[· #_maybe-link(url, date)]], body),
  ),
)

#let kent-commits(rows) = block(width: 100%, above: 1em, below: 1em, breakable: true, {
  _timeline-row(_icon("commit"), {
    text(size: 0.9em, fill: _p.muted)[
      #if rows.len() == 1 [1 commit] else [#rows.len() commits]
    ]
    v(0.1em)
    set text(size: 0.85em)
    for r in rows {
      block(above: 0.35em, below: 0.35em, breakable: false, grid(
        columns: (auto, 1fr, auto),
        column-gutter: 0.7em,
        kent-avatar(r.author, size: 1.25em),
        {
          [#r.headline]
          if r.body != "" {
            linebreak()
            text(fill: _p.muted, size: 0.95em, r.body.split("\n").filter(l => l.trim() != "").join(" · "))
          }
          linebreak()
          text(fill: _p.muted, size: 0.9em)[
            #r.author · #r.date ·
            #text(fill: _p.green)[+#r.additions] #text(fill: _p.red)[−#r.deletions]
          ]
        },
        _maybe-link(r.url, text(fill: _p.muted, raw(r.sha))),
      ))
    }
  })
})

#let kent-event(actor: "", icon: "event", date: "", body: []) = block(
  width: 100%, above: 0.8em, below: 0.8em,
  _timeline-row(_icon(icon), text(size: 0.9em)[*#actor* #body #text(fill: _p.muted)[· #date]]),
)

// Línea de código del contexto del comentario.
#let _code-lines(lines, lang, hl-start, hl-end) = {
  if lines.len() == 0 { return none }
  let cells = ()
  for (i, ln) in lines.enumerate() {
    let highlighted = i >= hl-start and i <= hl-end
    let (bg, numbg, sign) = if ln.kind == "add" { (_p.add-bg, _p.add-num, "+") }
      else if ln.kind == "del" { (_p.del-bg, _p.del-num, "-") }
      else { (white, white, " ") }
    if highlighted {
      bg = bg.mix(_p.hl)
      numbg = numbg.mix(_p.hl)
    }
    let num(n) = if n == none { [] } else { str(n) }
    cells += (
      table.cell(fill: numbg, align(right, text(fill: _p.muted, num(ln.old)))),
      table.cell(fill: numbg, align(right, text(fill: _p.muted, num(ln.new)))),
      table.cell(fill: bg, text(fill: _p.muted, raw(sign))),
      table.cell(fill: bg, raw(ln.text, lang: lang)),
    )
  }
  set text(size: 0.78em)
  table(
    columns: (auto, auto, auto, 1fr),
    stroke: none,
    inset: (x: 0.4em, y: 0.22em),
    ..cells,
  )
}

#let kent-thread-number(n) = box(
  inset: (x: 0.35em, y: 0.15em), radius: 3pt, fill: _p.accent,
  text(fill: white, weight: "bold", size: 0.9em)[\##n],
)

#let kent-thread(
  number: none, code-ref: none, path: "", lang: none, lines: (), hl-start: 0, hl-end: -1, line-label: "",
  outdated: false, resolved: false, resolved-by: none, commit: none, comments: (),
) = block(
  width: 100%, above: 0.8em, below: 0.8em, stroke: 0.6pt + _p.border, radius: 4pt,
  clip: true, breakable: true,
  {
    block(width: 100%, fill: _p.header-bg, inset: (x: 0.7em, y: 0.45em), below: 0pt, {
      set text(size: 0.82em)
      if number != none { kent-thread-number(number); h(0.4em) }
      raw(path)
      if line-label != "" { text(fill: _p.muted)[ · #line-label] }
      if commit != none { text(fill: _p.muted)[ · #raw(commit)] }
      if code-ref != none { text(fill: _p.muted)[ · ] + link(label(code-ref))[ver en el código ↓] }
      h(1fr)
      if outdated { kent-badge(fill: _p.yellow, bg: _p.yellow-bg)[Desactualizado] }
      if resolved {
        h(0.3em)
        kent-badge(fill: _p.green, bg: _p.green-bg)[Resuelto#if resolved-by != none [ por #resolved-by]]
      }
    })
    if lines.len() > 0 {
      line(length: 100%, stroke: 0.6pt + _p.border)
      block(width: 100%, above: 0pt, below: 0pt, _code-lines(lines, lang, hl-start, hl-end))
    }
    for (i, c) in comments.enumerate() {
      line(length: 100%, stroke: 0.6pt + _p.border)
      block(width: 100%, inset: (x: 0.7em, y: 0.6em), above: 0pt, below: 0pt, {
        grid(
          columns: (auto, 1fr),
          column-gutter: 0.6em,
          kent-avatar(c.author, size: 1.4em),
          {
            text(size: 0.88em)[*#c.author* #text(fill: _p.muted)[· #_maybe-link(c.url, c.date)]]
            block(above: 0.5em, c.body)
          },
        )
      })
    }
  },
)

#let kent-review(author: "", state: "COMMENTED", date: "", url: none, body: [], threads: ()) = {
  let (stroke-col, header-fill) = if state == "APPROVED" { (_p.green, _p.green-bg) }
    else if state == "CHANGES_REQUESTED" { (_p.red, _p.red-bg) }
    else { (_p.border, _p.header-bg) }
  block(width: 100%, above: 1.2em, below: 1.2em, breakable: true, {
    if state == "ORPHAN" {
      block(sticky: true, text(weight: "bold", _l.ORPHAN))
    } else {
      block(sticky: true, _timeline-row(
        _icon(state),
        text(size: 0.9em)[
          #box(baseline: 30%, kent-avatar(author, size: 1.3em)) *#author* #_l.at(state, default: state)
          #text(fill: _p.muted)[· #_maybe-link(url, date)]
        ],
      ))
    }
    let inner = {
      if body != [] {
        _card(
          [*#author* #text(fill: _p.muted)[dejó un comentario general]],
          body,
          stroke-col: stroke-col,
          header-fill: header-fill,
        )
      }
      for t in threads { t }
    }
    if body != [] or threads.len() > 0 {
      pad(left: 2.6em, top: 0.3em, inner)
    }
  })
}

// ------------------------------------------------------- código completo

#let _fmt-size(n) = if n < 1024 { str(n) + " B" } else if n < 1024 * 1024 {
  str(calc.round(n / 1024, digits: 1)) + " KiB"
} else { str(calc.round(n / 1024 / 1024, digits: 1)) + " MiB" }

#let kent-code-summary(
  repo: "", repo-url: none, sha: "", url: none, shown: 0, binary: 0, large: 0, skipped: 0,
  ignored: 0, unchanged: 0, tree: (),
) = {
  block(below: 0.8em, text(size: 0.9em, fill: _p.muted)[
    #_maybe-link(repo-url, repo) en el commit #_maybe-link(url, raw(sha.slice(0, calc.min(7, sha.len())))) ·
    #shown archivo#if shown != 1 [s] mostrado#if shown != 1 [s]
    #if unchanged > 0 [· solo archivos modificados en el PR (#unchanged sin cambios omitido#if unchanged != 1 [s])]
    #if ignored > 0 [· #ignored excluido#if ignored != 1 [s] por `.gitignore` o filtros]
    #if binary > 0 [· #binary binario#if binary != 1 [s]]
    #if large > 0 [· #large demasiado grande#if large != 1 [s]]
    #if skipped > 0 [· #skipped omitido#if skipped != 1 [s] por cantidad]
  ])
  block(
    width: 100%, inset: 0.8em, radius: 4pt, stroke: 0.6pt + _p.border, below: 1.2em,
    breakable: true,
    {
      set text(size: 0.8em)
      set par(spacing: 0.35em, leading: 0.35em)
      for r in tree {
        let note = if r.status == "binary" { text(fill: _p.muted)[ (binario, #_fmt-size(r.size), no se muestra)] }
          else if r.status == "large" { text(fill: _p.muted)[ (#_fmt-size(r.size), demasiado grande, no se muestra)] }
          else if r.status == "skipped" { text(fill: _p.muted)[ (no se muestra)] }
          else { none }
        block(above: 0.25em, below: 0.25em, {
          h(r.depth * 1.2em)
          if r.dir { text(weight: "bold", raw(r.name)) } else { raw(r.name) }
          if r.modified { text(fill: _p.accent, weight: "semibold")[ ● modificado en el PR] }
          note
        })
      }
    },
  )
}

#let kent-code-file(path: "", lang: none, text: "", index: 0, modified: false, marks: (:)) = {
  {
    show heading: it => block(
      width: 100%, fill: _p.header-bg, stroke: 0.6pt + _p.border, radius: (top: 4pt),
      inset: (x: 0.7em, y: 0.45em), above: 1.2em, below: 0pt, sticky: true,
      std.text(size: 0.82em, weight: "regular", {
        it.body
        if modified { h(1fr); kent-badge(fill: _p.accent, bg: rgb("#ddf4ff"))[modificado en el PR] }
      }),
    )
    heading(level: 2, outlined: false, bookmarked: true, raw(path))
  }
  show raw.line: it => {
    let m = marks.at(str(it.number), default: none)
    let row = box(width: 100%, fill: if m != none { _p.hl } else { none }, grid(
      columns: (2.8em, 1fr, auto),
      column-gutter: 0.8em,
      align(right, std.text(fill: _p.muted, str(it.number))),
      it.body,
      if m != none { m.map(n => link(label("kent-t" + str(n)), kent-thread-number(n))).join(h(0.2em)) },
    ))
    if m != none [#row#label("kent-c-" + str(index) + "-" + str(it.number))] else { row }
  }
  block(
    width: 100%, stroke: 0.6pt + _p.border, radius: (bottom: 4pt), inset: (x: 0.4em, y: 0.5em),
    above: 0pt, breakable: true,
    std.text(size: 0.75em, raw(block: true, lang: lang, tab-size: 4, text)),
  )
}
