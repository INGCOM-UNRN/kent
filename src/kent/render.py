"""Arma el proyecto Typst temporal (lib + plantilla + contenido) y compila el PDF."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from importlib import resources
from pathlib import Path

import typst

from dataclasses import dataclass

from .markdown import MdContext, md_to_typst
from .typst_syntax import Code, call, escape_markup, string_lit

TYPST_DIR = resources.files("kent") / "typst"


def config_dir() -> Path:
    """Carpeta de configuración del usuario (kent.toml global y plantillas propias)."""
    if env := os.environ.get("KENT_CONFIG_DIR"):
        return Path(env).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "kent"


def user_templates_dir() -> Path:
    return config_dir() / "templates"


def builtin_templates() -> list[str]:
    return sorted(p.name for p in (TYPST_DIR / "templates").iterdir() if p.is_dir())


def user_templates() -> list[str]:
    d = user_templates_dir()
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if (p / "template.typ").is_file())


def resolve_template(spec: str | None, base: Path | None = None) -> Path:
    """`spec` puede ser el nombre de una plantilla incluida, una carpeta o un .typ."""
    spec = spec or "default"
    candidates = []
    p = Path(spec).expanduser()
    if base and not p.is_absolute():
        candidates.append(base / p)
    candidates.append(p)
    for c in candidates:
        if c.is_dir() and (c / "template.typ").is_file():
            return c / "template.typ"
        if c.is_file() and c.suffix == ".typ":
            return c
    user = user_templates_dir() / spec / "template.typ"
    if user.is_file():
        return user
    builtin = TYPST_DIR / "templates" / spec / "template.typ"
    if builtin.is_file():
        return Path(str(builtin))
    available = user_templates() + builtin_templates()
    raise FileNotFoundError(
        f"No se encontró la plantilla {spec!r}. Disponibles: {', '.join(available)}"
    )


@dataclass
class Attachment:
    """Archivo a incrustar en el PDF (panel de adjuntos del lector)."""

    name: str
    data: bytes
    mime: str = "application/octet-stream"
    description: str = ""
    files: int = 0  # cantidad de archivos que contiene (para el aviso visible)


def build_project(
    build_dir: Path,
    template: Path,
    meta: dict,
    sections: list[tuple[str | None, str]],
    logo: Path | None = None,
    images: dict[str, bytes] | None = None,
    attachments: list[Attachment] | None = None,
) -> Path:
    """Escribe main.typ en `build_dir` y devuelve su ruta.

    `sections` es una lista de (título de sección o None, markup Typst).
    `images` son las imágenes del Markdown (nombre → contenido), que se
    referencian como `/assets/img/<nombre>`.
    """
    build_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(str(TYPST_DIR / "kent.typ")), build_dir / "kent.typ")
    vendor = build_dir / "vendor"
    if vendor.exists():
        shutil.rmtree(vendor)
    shutil.copytree(Path(str(TYPST_DIR / "vendor")), vendor)
    tpl_dir = build_dir / "template"
    if tpl_dir.exists():
        shutil.rmtree(tpl_dir)
    if template.name == "template.typ":
        shutil.copytree(template.parent, tpl_dir)
    else:
        tpl_dir.mkdir()
        shutil.copyfile(template, tpl_dir / "template.typ")
    # La plantilla puede usar los componentes de kent con `#import "/kent.typ": *`.

    meta = dict(meta)
    assets = build_dir / "assets"
    assets.mkdir(exist_ok=True)
    if logo:
        dest = assets / ("logo" + logo.suffix.lower())
        shutil.copyfile(logo, dest)
        meta["logo"] = "/assets/" + dest.name
    else:
        meta.setdefault("logo", None)
    if images:
        img_dir = assets / "img"
        img_dir.mkdir(exist_ok=True)
        for name, data in images.items():
            (img_dir / name).write_bytes(data)
    (build_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

    parts = [
        '#import "/kent.typ": *',
        '#import "/template/template.typ": conf',
        '#show: conf.with(meta: json("/meta.json"))',
        "",
    ]
    for i, (title, body) in enumerate(sections):
        if title:
            parts.append(f"= {_heading_text(title)}\n")
        parts.append(body)
        if i < len(sections) - 1:
            parts.append("#pagebreak(weak: true)\n")
    if attachments:
        att_dir = build_dir / "attach"
        att_dir.mkdir(exist_ok=True)
        for att in attachments:
            (att_dir / att.name).write_bytes(att.data)
            # Con los datos explícitos, el primer argumento es solo el nombre visible.
            parts.append(
                call(
                    "pdf.attach",
                    att.name,
                    Code(f"read({string_lit('/attach/' + att.name)}, encoding: none)"),
                    relationship="supplement",
                    mime_type=att.mime,
                    description=att.description or att.name,
                )
            )
            parts.append(
                call(
                    "kent-attachment",
                    name=att.name,
                    size=len(att.data),
                    files=att.files,
                    description=att.description,
                )
            )
    main = build_dir / "main.typ"
    main.write_text("\n".join(parts))
    return main


def _heading_text(title: str) -> str:
    return escape_markup(title)


_MATH_CALL_RE = re.compile(r'#kent-math-(inline|display|block)\(("(?:[^"\\]|\\.)*")\)')


def _formula_ok(root: Path, kind: str, lit: str) -> bool:
    probe = root / "_kent_math_probe.typ"
    probe.write_text(f'#import "/kent.typ": *\n#kent-math-{kind}({lit})\n')
    try:
        typst.compile(str(probe), root=str(root))
        return True
    except Exception:
        return False
    finally:
        probe.unlink(missing_ok=True)


def compile_pdf(main: Path, output: Path) -> int:
    """Compila el PDF.

    Una fórmula LaTeX inválida hace fallar a mitex (y a todo el documento).
    Ante un error, si hay fórmulas, se prueba cada una por separado y las que
    fallan se muestran como LaTeX sin convertir. Devuelve cuántas fueron.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    root = main.parent
    try:
        typst.compile(str(main), output=str(output), root=str(root))
        return 0
    except Exception as first:
        source = main.read_text()
        calls = set(_MATH_CALL_RE.findall(source))
        if not calls:
            raise
        bad = {(k, lit) for k, lit in calls if not _formula_ok(root, k, lit)}
        if not bad:
            raise
        for kind, lit in bad:
            source = source.replace(f"#kent-math-{kind}({lit})", f"#kent-math-raw-{kind}({lit})")
        main.write_text(source)
        try:
            typst.compile(str(main), output=str(output), root=str(root))
        except Exception:
            raise first from None
        return len(bad)


def render(
    output: Path,
    template: Path,
    meta: dict,
    sections: list[tuple[str | None, str]],
    logo: Path | None = None,
    keep_dir: Path | None = None,
    images: dict[str, bytes] | None = None,
    attachments: list[Attachment] | None = None,
) -> int:
    """Genera el PDF. Devuelve cuántas fórmulas se mostraron como LaTeX sin convertir."""
    if keep_dir:
        main = build_project(keep_dir, template, meta, sections, logo, images, attachments)
        return compile_pdf(main, output)
    with tempfile.TemporaryDirectory(prefix="kent-") as tmp:
        main = build_project(Path(tmp), template, meta, sections, logo, images, attachments)
        return compile_pdf(main, output)


def markdown_section(text: str, ctx: MdContext | None = None) -> str:
    return md_to_typst(text, ctx=ctx)
