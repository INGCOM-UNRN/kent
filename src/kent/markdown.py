"""Conversión de Markdown estilo GitHub (GFM) a markup Typst.

Soporta lo que GitHub muestra en comentarios, PRs y archivos .md:

- CommonMark completo (párrafos, títulos, énfasis, listas, citas, código, enlaces,
  imágenes, HTML, entidades, saltos de línea);
- extensiones GFM: tablas, tachado (`~~x~~` y `~x~`), listas de tareas y enlaces
  automáticos (URLs, `www.`, correos);
- extras de GitHub: alertas (`> [!NOTE]`), notas al pie, matemáticas (`$…$`,
  `$$…$$`, `` $`…`$ `` y bloques ```math), emojis `:shortcode:`, menciones
  `@usuario`, referencias `#12`, `GH-12`, `owner/repo#12` y hashes de commit,
  muestras de color (`` `#0969da` ``), sugerencias (```suggestion), diagramas
  (```mermaid, geojson, topojson, stl: se muestra el código fuente), secciones
  plegables `<details>` y el HTML que GitHub permite.

Todo el texto se escapa (ver `escape_markup`) y todo lo que va a una expresión
Typst se emite como literal de string, así que el contenido no puede romper el
documento ni ejecutar código.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import emoji as _emoji
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.footnote import footnote_plugin

from .images import ImageStore, RepoRef
from .typst_syntax import escape_markup, literal, string_lit

_md = (
    MarkdownIt("commonmark", {"html": True, "linkify": True})
    .enable(["table", "strikethrough", "linkify"])
    .use(footnote_plugin)
    .use(dollarmath_plugin, allow_space=False, allow_digits=False, double_inline=True)
)

ALERTS = {"NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"}
DIAGRAM_LANGS = {"mermaid", "geojson", "topojson", "stl"}

_ALERT_RE = re.compile(r"^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*(?:\n|$)", re.I)
_TASK_RE = re.compile(r"^\[([ xX])\](?:\s|$)")
_COLOR_RE = re.compile(
    r"^(#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})|"
    r"rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)|"
    r"hsl\(\s*\d{1,3}(?:deg)?\s*,\s*\d{1,3}%\s*,\s*\d{1,3}%\s*\))$"
)

# Referencias que GitHub convierte en enlaces dentro del texto.
_REF_RE = re.compile(
    r"(?P<repo_ref>(?<![\w/.-])(?P<rr_repo>[A-Za-z0-9-]+/[A-Za-z0-9._-]+)#(?P<rr_num>\d+)\b)"
    r"|(?P<issue>(?<![\w&/#])(?:#|GH-)(?P<num>\d+)\b)"
    r"|(?P<mention>(?<![\w.`/@])@(?P<user>[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38})(?:/(?P<team>[A-Za-z0-9_.-]+))?(?![\w@]))"
    r"|(?P<sha>(?<![\w/@#-])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![\w-]))"
    r"|(?P<strike>(?<![~\w])~(?=[^\s~])(?P<strike_body>[^~\n]*?[^\s~])~(?![~\w]))"
)

_doc_counter = itertools.count(1)

# `\$` (dólar escapado) se oculta antes de analizar, para que el plugin de
# matemáticas no lo tome como delimitador; se restaura al emitir.
_DOLLAR = "\ue000"


def _lit(s: str) -> str:
    """Literal de string Typst para código/URLs (el `\\$` original se conserva)."""
    return string_lit(s.replace(_DOLLAR, "\\$"))


@dataclass
class MdContext:
    """Contexto de conversión."""

    lang_hint: str | None = None  # lenguaje de las sugerencias (archivo comentado)
    repo: str | None = None  # "owner/name": para #12, GH-12 y hashes de commit
    breaks: bool = True  # True en comentarios: un salto simple es salto de línea
    images: ImageStore | None = None  # None: las imágenes se muestran como enlace
    image_repo: RepoRef | None = None  # para resolver rutas relativas de imágenes
    image_dir: Path | None = None  # carpeta de un documento local (enunciado)
    autolink_refs: bool = True
    _doc: int = field(default_factory=lambda: next(_doc_counter))


def md_to_typst(text: str | None, lang_hint: str | None = None, ctx: MdContext | None = None) -> str:
    """Convierte Markdown de GitHub a markup Typst."""
    if not text or not text.strip():
        return ""
    if ctx is None:
        ctx = MdContext(lang_hint=lang_hint)
    elif lang_hint is not None:
        ctx = MdContext(**{**ctx.__dict__, "lang_hint": lang_hint, "_doc": next(_doc_counter)})
    env: dict = {}
    tokens = _md.parse(text.replace("\\$", _DOLLAR), env)
    tree = SyntaxTreeNode(tokens)
    r = _Renderer(ctx)
    r.collect_footnotes(tree)
    return r.blocks(tree.children).strip()


# ===================================================================== bloques


class _Renderer:
    def __init__(self, ctx: MdContext):
        self.ctx = ctx
        self.footnotes: dict[int, str] = {}  # id → contenido Typst
        self.footnote_used: set[int] = set()

    # ------------------------------------------------------------ notas al pie
    def collect_footnotes(self, tree: SyntaxTreeNode) -> None:
        for n in tree.walk():
            if n.type == "footnote":
                fid = n.meta.get("id")
                self.footnotes[fid] = self.blocks(n.children, tight=True)

    def _fn_label(self, fid: int) -> str:
        return f"kent-fn-{self.ctx._doc}-{fid}"

    # ------------------------------------------------------------ bloques
    def blocks(self, nodes, tight: bool = False) -> str:
        nodes = list(nodes)
        out = []
        i = 0
        while i < len(nodes):
            n = nodes[i]
            # <details> que abre en un bloque HTML y cierra en otro posterior,
            # con Markdown en el medio.
            if n.type == "html_block" and _opens_details(n.content):
                j, depth = i + 1, 1
                while j < len(nodes):
                    if nodes[j].type == "html_block":
                        depth += _details_balance(nodes[j].content)
                        if depth <= 0:
                            break
                    j += 1
                summary, rest = _split_summary(n.content)
                inner = []
                if rest.strip():
                    inner.append(_HtmlRenderer(self).render(rest))
                inner.append(self.blocks(nodes[i + 1 : j]))
                if j < len(nodes):  # contenido antes de </details> en el bloque de cierre
                    before = re.split(r"</details\s*>", nodes[j].content, maxsplit=1, flags=re.I)[0]
                    if before.strip():
                        inner.append(_HtmlRenderer(self).render(before))
                out.append(self._details(summary, "\n\n".join(x for x in inner if x)))
                i = j + 1
                continue
            s = self.block(n, tight)
            if s:
                out.append(s)
            i += 1
        return ("\n" if tight else "\n\n").join(out)

    def _details(self, summary_html: str, body: str) -> str:
        summary = _HtmlRenderer(self).render(summary_html, inline=True) if summary_html else "Detalles"
        return f"#kent-md-details([{summary}], [{body}])"

    def block(self, n: SyntaxTreeNode, tight: bool = False) -> str:
        t = n.type
        if t == "paragraph":
            return self.inlines(_inline_children(n))
        if t == "heading":
            level = int(n.tag[1])
            return f"#kent-md-heading({level})[{self.inlines(_inline_children(n))}]"
        if t in ("bullet_list", "ordered_list"):
            return self.list(n)
        if t in ("fence", "code_block"):
            return self.code(n)
        if t == "blockquote":
            return self.blockquote(n)
        if t == "hr":
            return "#kent-md-hr()"
        if t == "table":
            return self.table(n)
        if t == "html_block":
            return _HtmlRenderer(self).render(n.content)
        if t == "math_block" or t == "math_block_label":
            return f"#kent-math-block({_lit(n.content.strip())})"
        if t in ("footnote_block", "footnote"):
            return ""  # se muestran como notas al pie de página
        if n.children:
            return self.blocks(n.children, tight)
        return escape_markup(n.content or "")

    def list(self, n: SyntaxTreeNode) -> str:
        tight = _is_tight(n)
        items = []
        all_tasks = True
        for it in n.children:
            check, body = self._list_item(it, tight)
            all_tasks &= check is not None
            if check is not None:
                body = f"#kent-md-check({'true' if check else 'false'}) {body}"
            items.append(f"[{body}]")
        args = ", ".join(items)
        if n.type == "ordered_list":
            start = int(n.attrs.get("start", 1) or 1)
            return f"#enum(start: {start}, {args})"
        if all_tasks and items:
            return f"#list(marker: [], {args})"
        return f"#list({args})"

    def _list_item(self, it: SyntaxTreeNode, tight: bool) -> tuple[bool | None, str]:
        """(estado de la tarea o None, contenido)."""
        children = list(it.children)
        check = None
        if children and children[0].type == "paragraph":
            inline = children[0].children[0] if children[0].children else None
            m = _TASK_RE.match(inline.content) if inline is not None else None
            if m:
                check = m.group(1) in "xX"
                first = self.inlines(_inline_children(children[0]), strip_prefix=len(m.group(0)))
                rest = self.blocks(children[1:], tight=tight)
                return check, (first + ("\n" if tight else "\n\n") + rest if rest else first)
        return check, self.blocks(children, tight=tight)

    def code(self, n: SyntaxTreeNode) -> str:
        info = (n.info or "").strip().split()
        lang = info[0].lower() if info else None
        code = n.content.rstrip("\n")
        if lang == "suggestion":
            raw = f"raw(block: true, lang: {literal(self.ctx.lang_hint)}, {_lit(code)})"
            return f"#kent-suggestion({raw})"
        if lang == "math":
            return f"#kent-math-block({_lit(code)})"
        if lang in DIAGRAM_LANGS:
            return f"#kent-md-diagram({_lit(lang)}, {_lit(code)})"
        return f"#kent-md-code(raw(block: true, lang: {literal(lang)}, {_lit(code)}))"

    def blockquote(self, n: SyntaxTreeNode) -> str:
        children = list(n.children)
        if children and children[0].type == "paragraph" and children[0].children:
            inline = children[0].children[0]
            m = _ALERT_RE.match(inline.content)
            if m:
                kind = m.group(1).upper()
                first = self.inlines(_inline_children(children[0]), skip_first_line=True)
                rest = self.blocks(children[1:])
                body = "\n\n".join(x for x in (first, rest) if x.strip())
                return f"#kent-md-alert({_lit(kind)})[{body}]"
        return f"#kent-md-quote[{self.blocks(children)}]"

    def table(self, n: SyntaxTreeNode) -> str:
        cells = []
        ncols = 0
        aligns: list[str] = []
        for section in n.children:  # thead / tbody
            for row in section.children:
                cols = row.children
                ncols = max(ncols, len(cols))
                for c in cols:
                    content = self.inlines(_inline_children(c))
                    if section.type == "thead":
                        style = c.attrs.get("style", "") or ""
                        aligns.append(
                            "center" if "center" in style else "right" if "right" in style else "left"
                        )
                        cells.append(f"[*{content}*]")
                    else:
                        cells.append(f"[{content}]")
                # Filas con menos celdas que el encabezado
                if section.type != "thead" and len(cols) < ncols:
                    cells += ["[]"] * (ncols - len(cols))
        align = ", ".join(aligns[:ncols]) or "left"
        return f"#kent-md-table(columns: {ncols}, align: ({align},), {', '.join(cells)})"

    # ============================================================= inline
    def inlines(self, nodes, *, strip_prefix: int = 0, skip_first_line: bool = False, in_link: bool = False) -> str:
        nodes = list(nodes)
        if skip_first_line:
            # Alertas: se descarta "[!NOTE]" y el salto de línea siguiente.
            k = next((i for i, x in enumerate(nodes) if x.type in ("softbreak", "hardbreak")), None)
            nodes = nodes[k + 1 :] if k is not None else []
        out = []
        i = 0
        while i < len(nodes):
            n = nodes[i]
            if strip_prefix and n.type == "text":
                content = n.content[strip_prefix:].lstrip()
                strip_prefix = 0
                out.append(self.text(content, in_link))
                i += 1
                continue
            # Matemática con la sintaxis $`…`$
            if (
                n.type == "code_inline"
                and i > 0
                and nodes[i - 1].type == "text"
                and nodes[i - 1].content.endswith("$")
                and i + 1 < len(nodes)
                and nodes[i + 1].type == "text"
                and nodes[i + 1].content.startswith("$")
            ):
                prev = out.pop()
                out.append(prev[: -len(escape_markup("$"))])
                out.append(f"#kent-math-inline({_lit(n.content)})")
                nxt = nodes[i + 1].content[1:]
                out.append(self.text(nxt, in_link))
                i += 2
                continue
            # HTML inline: <b>…</b>, <kbd>…</kbd>, <a href>…</a>, etc.
            if n.type == "html_inline":
                tag, attrs, kind = _parse_tag(n.content)
                if kind == "open" and tag in _INLINE_WRAP:
                    j, depth = i + 1, 1
                    while j < len(nodes):
                        if nodes[j].type == "html_inline":
                            t2, _, k2 = _parse_tag(nodes[j].content)
                            if t2 == tag and k2 == "open":
                                depth += 1
                            elif t2 == tag and k2 == "close":
                                depth -= 1
                                if depth == 0:
                                    break
                        j += 1
                    inner = self.inlines(nodes[i + 1 : j], in_link=in_link or tag == "a")
                    out.append(_wrap_inline(tag, attrs, inner))
                    i = j + 1
                    continue
                out.append(self.html_inline(tag, attrs, kind, n.content))
                i += 1
                continue
            out.append(self.inline(n, in_link))
            i += 1
        return "".join(out)

    def inline(self, n: SyntaxTreeNode, in_link: bool = False) -> str:
        t = n.type
        if t == "text":
            return self.text(n.content, in_link)
        if t == "softbreak":
            return "#linebreak()" if self.ctx.breaks else " "
        if t == "hardbreak":
            return "#linebreak()"
        if t == "code_inline":
            if _COLOR_RE.match(n.content.strip()):
                return f"#kent-md-color({_lit(n.content.strip())})"
            return f"#raw({_lit(n.content)})"
        if t == "em":
            return f"#emph[{self.inlines(n.children, in_link=in_link)}]"
        if t == "strong":
            return f"#strong[{self.inlines(n.children, in_link=in_link)}]"
        if t == "s":
            return f"#strike[{self.inlines(n.children, in_link=in_link)}]"
        if t == "link":
            href = str(n.attrs.get("href", ""))
            return f"#link({_lit(href)})[{self.inlines(n.children, in_link=True)}]"
        if t == "image":
            src = str(n.attrs.get("src", ""))
            alt = "".join(c.content for c in n.walk() if c.type == "text") or n.content
            return self.image(src, alt or "")
        if t in ("math_inline", "math_inline_double"):
            fn = "kent-math-inline" if t == "math_inline" else "kent-math-display"
            src = n.content.strip()
            if len(src) > 1 and src.startswith("`") and src.endswith("`"):
                src = src.strip("`")  # sintaxis $`…`$ de GitHub
            return f"#{fn}({_lit(src)})"
        if t == "footnote_ref":
            fid = n.meta.get("id")
            label = self._fn_label(fid)
            if fid in self.footnote_used:
                return f"#footnote(<{label}>)"
            self.footnote_used.add(fid)
            return f"#footnote[{self.footnotes.get(fid, '')}]<{label}>"
        if t == "footnote_anchor":
            return ""
        if t == "html_inline":
            tag, attrs, kind = _parse_tag(n.content)
            return self.html_inline(tag, attrs, kind, n.content)
        if n.children:
            return self.inlines(n.children, in_link=in_link)
        return self.text(n.content or "", in_link)

    def html_inline(self, tag: str | None, attrs: dict, kind: str, raw: str) -> str:
        if kind == "comment" or tag is None:
            return ""
        if tag == "br":
            return "#linebreak()"
        if tag == "img":
            return self.image(attrs.get("src", ""), attrs.get("alt", ""), attrs.get("width"))
        if tag == "input" and attrs.get("type", "").lower() == "checkbox":
            return f"#kent-md-check({'true' if 'checked' in attrs else 'false'}) "
        return ""  # etiqueta sin equivalente: se descarta y se conserva el texto

    def image(self, src: str, alt: str, width: str | None = None) -> str:
        store = self.ctx.images
        path = (
            store.resolve(src, self.ctx.image_repo, self.ctx.image_dir) if store is not None else None
        )
        if path is None:
            return f"#kent-md-image({_lit(src)}, {_lit(alt)})"
        w = _px(width)
        return (
            f"#kent-md-img({_lit(path)}, {_lit(alt)}, {_lit(src)}"
            f"{', width: ' + w if w else ''})"
        )

    # ------------------------------------------------------------ texto
    def text(self, content: str, in_link: bool = False) -> str:
        if not content:
            return ""
        content = _emoji.emojize(content.replace(_DOLLAR, "$"), language="alias")
        if in_link or not self.ctx.autolink_refs:
            return self._strike_only(content)
        out = []
        pos = 0
        for m in _REF_RE.finditer(content):
            url = self._ref_url(m)
            if m.group("strike"):
                out.append(escape_markup(content[pos : m.start()]))
                out.append(f"#strike[{escape_markup(m.group('strike_body'))}]")
                pos = m.end()
            elif url:
                out.append(escape_markup(content[pos : m.start()]))
                out.append(f"#link({_lit(url)})[{escape_markup(m.group(0))}]")
                pos = m.end()
        out.append(escape_markup(content[pos:]))
        return "".join(out)

    def _strike_only(self, content: str) -> str:
        out, pos = [], 0
        for m in _REF_RE.finditer(content):
            if m.group("strike"):
                out.append(escape_markup(content[pos : m.start()]))
                out.append(f"#strike[{escape_markup(m.group('strike_body'))}]")
                pos = m.end()
        out.append(escape_markup(content[pos:]))
        return "".join(out)

    def _ref_url(self, m: re.Match) -> str | None:
        repo = self.ctx.repo
        if m.group("repo_ref"):
            return f"https://github.com/{m.group('rr_repo')}/issues/{m.group('rr_num')}"
        if m.group("issue") and repo:
            return f"https://github.com/{repo}/issues/{m.group('num')}"
        if m.group("mention"):
            user = m.group("user")
            if m.group("team"):
                return f"https://github.com/orgs/{user}/teams/{m.group('team')}"
            return f"https://github.com/{user}"
        if m.group("sha") and repo:
            return f"https://github.com/{repo}/commit/{m.group('sha')}"
        return None


# ===================================================================== HTML

_VOID = {"br", "img", "hr", "input", "source", "wbr", "meta", "link", "col", "area"}
_INLINE_WRAP = {
    "b", "strong", "i", "em", "code", "kbd", "sub", "sup", "del", "s", "strike",
    "ins", "u", "mark", "a", "small", "span", "samp", "var", "tt", "abbr", "q", "cite",
}
_TAG_RE = re.compile(r"^<\s*(/)?\s*([a-zA-Z][a-zA-Z0-9-]*)([^>]*?)(/)?\s*>$", re.S)
_ATTR_RE = re.compile(r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?""")


def _parse_tag(raw: str) -> tuple[str | None, dict, str]:
    raw = raw.strip()
    if raw.startswith("<!--"):
        return None, {}, "comment"
    m = _TAG_RE.match(raw)
    if not m:
        return None, {}, "other"
    tag = m.group(2).lower()
    attrs = {}
    for a in _ATTR_RE.finditer(m.group(3) or ""):
        val = a.group(2) if a.group(2) is not None else a.group(3) if a.group(3) is not None else a.group(4)
        attrs[a.group(1).lower()] = unescape(val) if val is not None else ""
    if m.group(1):
        kind = "close"
    elif m.group(4) or tag in _VOID:
        kind = "void"
    else:
        kind = "open"
    return tag, attrs, kind


def _wrap_inline(tag: str, attrs: dict, inner: str) -> str:
    if tag in ("b", "strong"):
        return f"#strong[{inner}]"
    if tag in ("i", "em", "var", "cite"):
        return f"#emph[{inner}]"
    if tag in ("code", "samp", "tt"):
        return f"#kent-md-code-inline[{inner}]"
    if tag == "kbd":
        return f"#kent-md-kbd[{inner}]"
    if tag == "sub":
        return f"#sub[{inner}]"
    if tag == "sup":
        return f"#super[{inner}]"
    if tag in ("del", "s", "strike"):
        return f"#strike[{inner}]"
    if tag in ("ins", "u"):
        return f"#underline[{inner}]"
    if tag == "mark":
        return f"#highlight[{inner}]"
    if tag == "small":
        return f"#text(size: 0.85em)[{inner}]"
    if tag == "q":
        return f"“{inner}”"
    if tag == "a" and attrs.get("href"):
        return f"#link({_lit(attrs['href'])})[{inner}]"
    return inner


def _px(width: str | None) -> str | None:
    """Ancho HTML (`300`, `300px`, `50%`) → longitud Typst."""
    if not width:
        return None
    w = width.strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(px)?", w)
    if m:
        return f"{float(m.group(1)) * 0.75:.1f}pt"
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%", w)
    if m:
        return f"{min(float(m.group(1)), 100):.0f}%"
    return None


def _opens_details(content: str) -> bool:
    return re.match(r"\s*<details\b", content, re.I) is not None and _details_balance(content) > 0


def _details_balance(content: str) -> int:
    return len(re.findall(r"<details\b", content, re.I)) - len(re.findall(r"</details\s*>", content, re.I))


def _split_summary(content: str) -> tuple[str, str]:
    """(HTML del <summary>, resto) del bloque que abre un <details>."""
    body = re.sub(r"^\s*<details\b[^>]*>", "", content, count=1, flags=re.I)
    m = re.search(r"<summary\b[^>]*>(.*?)</summary\s*>", body, re.I | re.S)
    if not m:
        return "", body
    return m.group(1), body[: m.start()] + body[m.end() :]


class _Node:
    def __init__(self, tag: str | None, attrs: dict | None = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list[_Node | str] = []


class _DomBuilder(HTMLParser):
    """Árbol tolerante a etiquetas sin cerrar."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node(None)
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, {k: (v if v is not None else "") for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(_Node(tag, {k: (v if v is not None else "") for k, v in attrs}))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


_BLOCK_TAGS = {
    "p", "div", "center", "section", "article", "header", "footer", "main", "nav",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "pre", "hr",
    "table", "details", "summary", "picture", "figure", "figcaption", "dl", "dt", "dd",
}


class _HtmlRenderer:
    """HTML (el subconjunto que GitHub permite) → markup Typst."""

    def __init__(self, md: _Renderer):
        self.md = md

    def render(self, html: str, inline: bool = False) -> str:
        p = _DomBuilder()
        p.feed(html)
        p.close()
        out = self.children(p.root, pre=False)
        return out.strip() if not inline else re.sub(r"\s*\n\s*", " ", out).strip()

    def children(self, node: _Node, pre: bool) -> str:
        parts = []
        for c in node.children:
            if isinstance(c, str):
                if pre:
                    parts.append(c)
                else:
                    text = re.sub(r"\s+", " ", c)
                    parts.append(self.md.text(text))
            else:
                parts.append(self.element(c))
        return "".join(parts)

    def element(self, n: _Node) -> str:
        tag, a = n.tag, n.attrs
        inner = lambda: self.children(n, pre=False).strip()  # noqa: E731
        if tag == "br":
            return "#linebreak()"
        if tag == "hr":
            return "\n\n#kent-md-hr()\n\n"
        if tag == "img":
            return self.md.image(a.get("src", ""), a.get("alt", ""), a.get("width"))
        if tag in ("picture",):
            imgs = [c for c in n.children if isinstance(c, _Node) and c.tag == "img"]
            return self.element(imgs[0]) if imgs else ""
        if tag == "input" and a.get("type", "").lower() == "checkbox":
            return f"#kent-md-check({'true' if 'checked' in a else 'false'}) "
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            return f"\n\n#kent-md-heading({tag[1]})[{inner()}]\n\n"
        if tag in ("p", "div", "center", "section", "article", "header", "footer", "main", "nav", "figure", "figcaption", "dd", "dt"):
            body = inner()
            align = (a.get("align") or ("center" if tag == "center" else "")).lower()
            if align in ("center", "right"):
                body = f"#align({align})[{body}]"
            return f"\n\n{body}\n\n" if body else ""
        if tag == "pre":
            code = self.children(n, pre=True).strip("\n")
            return f"\n\n#kent-md-code(raw(block: true, {_lit(code)}))\n\n"
        if tag == "blockquote":
            return f"\n\n#kent-md-quote[{inner()}]\n\n"
        if tag in ("ul", "ol"):
            items = [f"[{self.children(c, pre=False).strip()}]" for c in n.children if isinstance(c, _Node) and c.tag == "li"]
            if not items:
                return ""
            fn = "enum" if tag == "ol" else "list"
            return f"\n\n#{fn}({', '.join(items)})\n\n"
        if tag == "li":
            return f"\n\n#list([{inner()}])\n\n"
        if tag == "table":
            return self.table(n)
        if tag == "details":
            summary = next((c for c in n.children if isinstance(c, _Node) and c.tag == "summary"), None)
            title = self.children(summary, pre=False).strip() if summary else "Detalles"
            rest = _Node(None)
            rest.children = [c for c in n.children if c is not summary]
            body = self.children(rest, pre=False).strip()
            return f"\n\n#kent-md-details([{title}], [{body}])\n\n"
        if tag in _INLINE_WRAP:
            return _wrap_inline(tag, a, inner())
        return self.children(n, pre=False)

    def table(self, n: _Node) -> str:
        rows: list[list[tuple[str, bool]]] = []

        def walk(x: _Node):
            for c in x.children:
                if not isinstance(c, _Node):
                    continue
                if c.tag == "tr":
                    rows.append([
                        (self.children(td, pre=False).strip(), td.tag == "th")
                        for td in c.children
                        if isinstance(td, _Node) and td.tag in ("td", "th")
                    ])
                elif c.tag in ("thead", "tbody", "tfoot"):
                    walk(c)

        walk(n)
        ncols = max((len(r) for r in rows), default=0)
        if not ncols:
            return ""
        cells = []
        for r in rows:
            for content, header in r:
                cells.append(f"[*{content}*]" if header else f"[{content}]")
            cells += ["[]"] * (ncols - len(r))
        return f"\n\n#kent-md-table(columns: {ncols}, {', '.join(cells)})\n\n"


# ===================================================================== util


def _inline_children(n: SyntaxTreeNode):
    return n.children[0].children if n.children and n.children[0].type == "inline" else []


def _is_tight(list_node: SyntaxTreeNode) -> bool:
    for item in list_node.children:
        for c in item.children:
            if c.type == "paragraph" and c.hidden:
                return True
    return False
