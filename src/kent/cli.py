"""Interfaz de línea de comandos de kent."""

from __future__ import annotations

import io
import json
import posixpath
import re
import shutil
import sys
import tomllib
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Annotated, Optional
from zoneinfo import ZoneInfo

import typer

from . import cache as kcache
from . import github
from importlib.metadata import version as _pkg_version

from .render import (
    TYPST_DIR,
    Attachment,
    builtin_templates,
    config_dir,
    markdown_section,
    render,
    resolve_template,
    user_templates,
    user_templates_dir,
)
from .code import (
    CodeOptions,
    build_section,
    fetch_snapshot,
    fetch_tarball,
    repo_zip,
    select_files,
    tar_paths,
)
from .images import ImageStore, RepoRef
from .markdown import MdContext
from .report import Options, ReportBuilder, fmt_date
from .repos import CountFilter, Filters, RepoStats, choose_pr, fetch_stats, list_repo_names, literal_hint, search_repo_names

app = typer.Typer(
    help="Genera un PDF (Typst) con la corrección de una entrega hecha en un pull request de GitHub.",
    no_args_is_help=True,
    add_completion=False,
)


def _find_config() -> Path | None:
    """Busca kent.toml en la carpeta actual y sus padres; si no, el global."""
    cwd = Path.cwd().resolve()
    for d in (cwd, *cwd.parents):
        c = d / "kent.toml"
        if c.is_file():
            return c
    g = config_dir() / "kent.toml"
    return g if g.is_file() else None


def _load_config(path: Path | None) -> tuple[dict, Path | None]:
    if path is None:
        path = _find_config()
        if path is None:
            return {}, None
    with open(path, "rb") as f:
        return tomllib.load(f), path.resolve().parent


def _version_cb(value: bool):
    if value:
        typer.echo(f"kent {_pkg_version('kent')}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version_cb, is_eager=True, help="Mostrar la versión."),
    ] = False,
):
    pass


def _parse_vars(items: list[str]) -> dict:
    out = {}
    for it in items:
        if "=" not in it:
            raise typer.BadParameter(f"--var espera clave=valor, se recibió {it!r}")
        k, v = it.split("=", 1)
        out[k.strip()] = v
    return out


def _pick_pr(owner: str, name: str) -> int:
    prs = github.list_prs(owner, name)
    chosen = choose_pr(prs)
    if chosen is None:
        raise github.GhError(f"{owner}/{name} no tiene pull requests")
    if len(prs) > 1:
        typer.secho(
            f"  {owner}/{name} tiene {len(prs)} PRs; uso #{chosen['number']} "
            f"({chosen['title']}). Indicá otro con owner/repo#N.",
            fg="yellow",
            err=True,
        )
    return chosen["number"]


def _load_enunciado(
    spec: str, owner: str, name: str, base: Path | None, images: ImageStore | None
) -> tuple[str, MdContext]:
    """Texto de la consigna y el contexto para convertirla (un archivo .md se
    muestra como en GitHub: los saltos simples no cortan la línea)."""
    if spec.startswith("repo:"):
        ref = None
        path = spec[5:]
        if "@" in path:
            path, ref = path.rsplit("@", 1)
        text = github.fetch_repo_file(owner, name, path, ref)
        ctx = MdContext(
            repo=f"{owner}/{name}",
            breaks=False,
            images=images,
            image_repo=RepoRef(owner, name, ref, posixpath.dirname(path)),
        )
        return text, ctx
    p = Path(spec).expanduser()
    if base and not p.is_absolute() and not p.exists():
        p = base / p
    ctx = MdContext(repo=f"{owner}/{name}", breaks=False, images=images, image_dir=p.parent)
    return p.read_text(encoding="utf-8"), ctx


RefreshOpt = Annotated[
    bool, typer.Option("--refresh", help="Ignorar la caché: consultar GitHub y actualizarla.")
]
OfflineOpt = Annotated[
    bool,
    typer.Option("--offline", help="Usar solo la caché, sin consultar GitHub (aunque esté vencida)."),
]
NoCacheOpt = Annotated[bool, typer.Option("--no-cache", help="No leer ni escribir la caché.")]
MaxAgeOpt = Annotated[
    Optional[str],
    typer.Option(
        "--max-age",
        help="Antigüedad máxima de la caché antes de revalidar (p. ej. 30s, 10m, 2h, 1d).",
    ),
]


def _setup_cache(
    cfg: dict,
    cfg_dir: Path | None,
    refresh: bool = False,
    offline: bool = False,
    no_cache: bool = False,
    max_age: str | None = None,
) -> kcache.Cache:
    cc = cfg.get("cache", {}) or {}
    if refresh and offline:
        raise typer.BadParameter("--refresh y --offline no se pueden combinar.")
    if no_cache or not cc.get("enabled", True):
        if offline:
            raise typer.BadParameter("--offline necesita la caché habilitada.")
        mode = "off"
    elif offline:
        mode = "offline"
    elif refresh:
        mode = "refresh"
    else:
        mode = "normal"
    directory = None
    if cc.get("dir"):
        directory = Path(cc["dir"]).expanduser()
        if cfg_dir and not directory.is_absolute():
            directory = cfg_dir / directory
    try:
        ttl = kcache.parse_duration(max_age or cc.get("ttl"), kcache.DEFAULT_TTL)
        list_ttl = kcache.parse_duration(
            max_age or cc.get("list_ttl"), kcache.DEFAULT_LIST_TTL
        )
    except ValueError as e:
        raise typer.BadParameter(str(e))
    return kcache.configure(kcache.Cache(directory, mode, ttl, list_ttl))


def _report_cache() -> None:
    c = kcache.current()
    if c.mode != "off" and (c.hits or c.revalidated or c.downloads):
        typer.secho(c.summary(), dim=True, err=True)


@dataclass
class PdfSettings:
    opts: Options
    template: Path
    meta: dict
    logo: Path | None
    enunciado: str | None
    cfg_dir: Path | None
    tz: Optional[tzinfo]
    code: CodeOptions
    images: bool = True


def _code_options(
    cfg: dict,
    code: bool | None = None,
    exclude: list[str] | None = None,
    max_kb: int | None = None,
    scope: str | None = None,
    attach: bool | None = None,
) -> CodeOptions:
    cc = cfg.get("code", {}) or {}
    if (scope or cc.get("scope", "all")) not in ("all", "modified"):
        raise typer.BadParameter("El alcance del código debe ser 'all' o 'modified'.")
    ex = cc.get("exclude", [])
    if isinstance(ex, str):
        ex = [ex]
    return CodeOptions(
        enabled=cc.get("enabled", True) if code is None else code,
        gitignore=cc.get("gitignore", True),
        exclude=list(ex) + list(exclude or []),
        max_kb=int(max_kb if max_kb is not None else cc.get("max_kb", 200)),
        max_files=int(cc.get("max_files", 400)),
        scope=scope or cc.get("scope", "all"),
        attach=cc.get("attach", False) if attach is None else attach,
    )


def _settings(
    config: Path | None,
    template: str | None = None,
    var: list[str] | None = None,
    enunciado: str | None = None,
    context: int | None = None,
    commits: bool = True,
    events: bool = True,
    description: bool = True,
    summary: bool = True,
    tz: str | None = None,
    code: bool | None = None,
    code_exclude: list[str] | None = None,
    code_max_kb: int | None = None,
    code_scope: str | None = None,
    attach_repo: bool | None = None,
    images: bool | None = None,
) -> PdfSettings:
    cfg, cfg_dir = _load_config(config)
    meta_cfg = dict(cfg.get("meta", {}))
    meta_cfg.update(_parse_vars(var or []))
    tz_name = tz or cfg.get("tz")
    tzinfo_ = ZoneInfo(tz_name) if tz_name else None
    opts = Options(
        context=context if context is not None else int(cfg.get("context", 4)),
        commits=commits and cfg.get("commits", True),
        events=events and cfg.get("events", True),
        description=description and cfg.get("description", True),
        summary=summary and cfg.get("summary", True),
        tz=tzinfo_,
    )
    tpl = resolve_template(template or cfg.get("template"), cfg_dir if not template else None)

    logo = meta_cfg.pop("logo", None)
    logo_path = None
    if logo:
        logo_path = Path(logo).expanduser()
        if cfg_dir and not logo_path.is_absolute():
            logo_path = cfg_dir / logo_path
        if not logo_path.is_file():
            typer.secho(f"No se encontró el logo {logo_path}", fg="red", err=True)
            raise typer.Exit(1)
    return PdfSettings(
        opts=opts,
        template=tpl,
        meta=meta_cfg,
        logo=logo_path,
        enunciado=enunciado or cfg.get("enunciado"),
        cfg_dir=cfg_dir,
        tz=tzinfo_,
        code=_code_options(cfg, code, code_exclude, code_max_kb, code_scope, attach_repo),
        images=cfg.get("images", True) if images is None else images,
    )


def _generate(
    targets: list[str], s: PdfSettings, output: Path | None, keep: Path | None = None
) -> int:
    """Genera un PDF por destino. Devuelve la cantidad de fallas."""
    if output and len(targets) > 1 and output.suffix.lower() == ".pdf":
        raise typer.BadParameter("Con varios destinos, --output debe ser una carpeta.")
    failures = 0
    for idx, target in enumerate(targets, 1):
        try:
            owner, name, number = github.parse_target(target)
            if number is None:
                number = _pick_pr(owner, name)
            counter = f"[{idx}/{len(targets)}] " if len(targets) > 1 else ""
            typer.echo(f"→ {counter}{owner}/{name}#{number}", err=True)
            pr = github.fetch_pr(owner, name, number)

            meta = {
                "repo": pr["repository"]["nameWithOwner"],
                "repo_url": pr["repository"]["url"],
                "pr": pr["number"],
                "pr_url": pr["url"],
                "pr_title": pr["title"],
                "autor": (pr.get("author") or {}).get("login"),
                "generado": fmt_date(datetime.now().astimezone().isoformat(), s.tz),
            }
            meta.update(
                {k: v.format(**meta) if isinstance(v, str) else v for k, v in s.meta.items()}
            )

            sel = None
            modified = {f["path"] for f in (pr.get("files") or {}).get("nodes", [])}
            if s.code.enabled and pr.get("headRefOid"):
                if s.code.scope == "modified":
                    modified = github.pr_changed_files(pr)
                snapshot = fetch_snapshot(owner, name, pr["headRefOid"])
                sel = select_files(snapshot, s.code, modified)
            images = ImageStore(enabled=s.images)
            builder = ReportBuilder(
                pr, s.opts, code_index=sel.index() if sel else None, images=images
            )
            body = builder.build()

            sections: list[tuple[str | None, str]] = []
            if s.enunciado:
                text, ctx = _load_enunciado(s.enunciado, owner, name, s.cfg_dir, images)
                sections.append(("Enunciado", markdown_section(text, ctx)))
            sections.append(("Corrección" if (s.enunciado or sel) else None, body))
            if sel:
                sections.append((
                    "Código del repositorio",
                    build_section(
                        sel,
                        repo=pr["repository"]["nameWithOwner"],
                        sha=pr["headRefOid"],
                        url=f"{pr['repository']['url']}/tree/{pr['headRefOid']}",
                        repo_url=pr["repository"]["url"],
                        modified=modified,
                        marks=builder.code_marks,
                    ),
                ))

            out = output
            default_name = f"{name}-pr{number}.pdf"
            if out is None:
                out = Path(default_name)
            elif out.suffix.lower() != ".pdf":
                out = out / default_name
            attachments = []
            if s.code.attach and pr.get("headRefOid"):
                sha = pr["headRefOid"]
                root = f"{name}-{sha[:7]}"
                blob = fetch_tarball(owner, name, sha)
                attachments.append(
                    Attachment(
                        name=f"{root}.zip",
                        data=repo_zip(blob, root),
                        mime="application/zip",
                        description=f"Repositorio {owner}/{name} en el commit {sha[:7]} (sin .git).",
                        files=sum(1 for _ in tar_paths(blob)),
                    )
                )

            keep_dir = (keep / f"{name}-pr{number}") if keep and len(targets) > 1 else keep
            raw_math = render(
                out, s.template, meta, sections, logo=s.logo, keep_dir=keep_dir,
                images=images.files, attachments=attachments,
            )
            typer.secho(f"  ✓ {out}", fg="green", err=True)
            if raw_math:
                typer.secho(
                    f"    {raw_math} fórmula(s) LaTeX inválida(s): se muestran sin convertir",
                    fg="yellow", err=True,
                )
            if images.failed:
                typer.secho(
                    f"    {len(images.failed)} imagen(es) no se pudieron incluir; se muestran como enlace",
                    fg="yellow", err=True,
                )
        except (github.GhError, FileNotFoundError, RuntimeError, KeyError, ValueError) as e:
            failures += 1
            typer.secho(f"  ✗ {target}: {e}", fg="red", err=True)
    return failures


def _read_targets(source: str) -> list[str]:
    """Lee destinos de un archivo (o `-` = stdin): uno por línea, ignora # y CSV/TSV extra."""
    text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        first = re.split(r"[\s,;]", line, maxsplit=1)[0]
        if first.lower() in ("repo", "target"):  # encabezado CSV
            continue
        out.append(first)
    return out


@app.command()
def pdf(
    targets: Annotated[
        Optional[list[str]],
        typer.Argument(
            help="Repositorio o PR: owner/repo, owner/repo#N o URL. Se puede pasar más de uno."
        ),
    ] = None,
    from_file: Annotated[
        Optional[str],
        typer.Option(
            "--from",
            help="Archivo con un destino por línea (p. ej. la salida de `kent repos -f list`); - = stdin.",
        ),
    ] = None,
    output: Annotated[
        Optional[Path],
        typer.Option("-o", "--output", help="Archivo PDF (con un solo destino) o carpeta."),
    ] = None,
    template: Annotated[
        Optional[str],
        typer.Option("-t", "--template", help="Plantilla: nombre incluido, carpeta o archivo .typ."),
    ] = None,
    config: Annotated[
        Optional[Path],
        typer.Option(
            "-c",
            "--config",
            help="kent.toml (por defecto el de la carpeta actual o superiores, o el global).",
        ),
    ] = None,
    var: Annotated[
        list[str], typer.Option("-v", "--var", help="Variable para la plantilla: clave=valor.")
    ] = [],
    enunciado: Annotated[
        Optional[str],
        typer.Option(
            "-e",
            "--enunciado",
            help="Markdown con la consigna: archivo local o repo:RUTA\\[@ref] del repo de la entrega.",
        ),
    ] = None,
    context: Annotated[
        Optional[int],
        typer.Option(help="Líneas de código previas a cada comentario (-1 = hunk completo)."),
    ] = None,
    commits: Annotated[bool, typer.Option(help="Incluir commits en la línea de tiempo.")] = True,
    events: Annotated[bool, typer.Option(help="Incluir eventos (merge, cierre, ...).")] = True,
    description: Annotated[bool, typer.Option(help="Incluir la descripción del PR.")] = True,
    summary: Annotated[bool, typer.Option(help="Incluir el resumen de revisiones.")] = True,
    tz: Annotated[
        Optional[str], typer.Option(help="Zona horaria (p. ej. America/Argentina/Buenos_Aires).")
    ] = None,
    keep: Annotated[
        Optional[Path],
        typer.Option(help="Dejar el proyecto Typst generado en esta carpeta (para depurar)."),
    ] = None,
    refresh: RefreshOpt = False,
    offline: OfflineOpt = False,
    no_cache: NoCacheOpt = False,
    max_age: MaxAgeOpt = None,
    code: Annotated[
        Optional[bool],
        typer.Option(
            "--code/--no-code",
            help="Anexar el código completo del repositorio (por defecto sí, o lo que diga [code]).",
            show_default=False,
        ),
    ] = None,
    code_exclude: Annotated[
        list[str],
        typer.Option(
            "--code-exclude",
            help="Patrón estilo .gitignore a excluir del código (repetible), p. ej. '*.md'.",
        ),
    ] = [],
    code_max_kb: Annotated[
        Optional[int],
        typer.Option(help="Tamaño máximo (KiB) de un archivo para mostrarlo; por defecto 200."),
    ] = None,
    code_scope: Annotated[
        Optional[str],
        typer.Option(
            help="Qué archivos anexar: all (todo el repo) o modified (solo los cambiados en el PR).",
        ),
    ] = None,
    only_modified: Annotated[
        bool,
        typer.Option(
            "-M",
            "--only-modified",
            help="En el anexo de código, solo los archivos modificados en el PR "
            "(omite plantillas y archivos de gestión que no cambió el alumno). "
            "Equivale a --code-scope modified.",
        ),
    ] = False,
    attach_repo: Annotated[
        Optional[bool],
        typer.Option(
            "--attach-repo/--no-attach-repo",
            help="Adjuntar al PDF el repositorio completo (sin .git) como .zip.",
            show_default=False,
        ),
    ] = None,
    images: Annotated[
        Optional[bool],
        typer.Option(
            "--images/--no-images",
            help="Descargar e incrustar las imágenes del Markdown (si no, se muestran como enlace).",
            show_default=False,
        ),
    ] = None,
):
    """Genera el PDF de corrección de uno o más repositorios/PRs."""
    all_targets = list(targets or [])
    if from_file:
        all_targets += _read_targets(from_file)
    if not all_targets:
        raise typer.BadParameter("Indicá al menos un repositorio/PR o usá --from.")
    _setup_cache(*_load_config(config), refresh, offline, no_cache, max_age)
    s = _settings(
        config, template, var, enunciado, context, commits, events, description, summary, tz,
        code, code_exclude, code_max_kb,
        "modified" if only_modified else code_scope, attach_repo, images,
    )
    failures = _generate(all_targets, s, output, keep)
    _report_cache()
    if failures:
        raise typer.Exit(1)


# ------------------------------------------------------------------ repos

_VERDICT_LABEL = {
    "APPROVED": "aprobado",
    "CHANGES_REQUESTED": "cambios",
    "COMMENTED": "comentado",
    "": "—",
}


def _fmt_comments(c) -> str:
    return ", ".join(f"{u}:{n}" for u, n in c.most_common()) or "—"


def _print_table(rows: list[RepoStats]) -> None:
    import os.path

    from rich.console import Console
    from rich.table import Table

    prefix = os.path.commonprefix([r.name for r in rows]) if len(rows) > 1 else ""
    t = Table(
        show_lines=False,
        header_style="bold",
        title=f"{rows[0].owner}/{prefix}…" if prefix else None,
    )
    t.add_column("repositorio")
    t.add_column("PR", justify="right")
    t.add_column("commits", justify="right")
    t.add_column("estado")
    t.add_column("coment.", justify="right")
    t.add_column("comentarios por usuario")
    t.add_column("participantes")
    for r in rows:
        verdict = _VERDICT_LABEL.get(r.verdict, r.verdict)
        color = {"aprobado": "green", "cambios": "red"}.get(verdict, "")
        t.add_row(
            r.name[len(prefix):] or r.name,
            f"#{r.pr}" if r.pr else "—",
            str(r.commits),
            f"[{color}]{verdict}[/]" if color else verdict,
            str(r.total_comments),
            _fmt_comments(r.comments),
            ", ".join(sorted(r.participants)) or "—",
        )
    Console(stderr=False).print(t)


def _write_csv(rows: list[RepoStats], fh) -> None:
    import csv

    users = sorted({u for r in rows for u in r.comments})
    w = csv.writer(fh)
    w.writerow(
        ["repo", "pr", "pr_state", "commits", "pr_commits", "branch_commits", "reviews",
         "verdict", "total_comments", "participants", "url"]
        + [f"comments:{u}" for u in users]
    )
    for r in rows:
        w.writerow(
            [f"{r.owner}/{r.name}", r.pr or "", r.pr_state or "", r.commits, r.pr_commits,
             r.branch_commits, r.reviews, r.verdict, r.total_comments,
             " ".join(sorted(r.participants)), r.url]
            + [r.comments.get(u, 0) for u in users]
        )


@app.command()
def repos(
    owner: Annotated[str, typer.Argument(help="Organización (o usuario) de GitHub.")],
    match: Annotated[
        Optional[str],
        typer.Option("-m", "--match", help="Regex sobre el nombre del repo (p. ej. '^p1-2026-tp6-')."),
    ] = None,
    min_commits: Annotated[
        Optional[int], typer.Option(help="Mínimo de commits de la entrega (del PR, o de la rama si no hay PR).")
    ] = None,
    max_commits: Annotated[Optional[int], typer.Option(help="Máximo de commits de la entrega.")] = None,
    user: Annotated[
        list[str],
        typer.Option("-u", "--user", help="Debe participar este usuario (repetible: todos)."),
    ] = [],
    without_user: Annotated[
        list[str],
        typer.Option("-U", "--without-user", help="No debe participar este usuario (repetible)."),
    ] = [],
    min_comments: Annotated[
        list[str],
        typer.Option(help="Mínimo de comentarios: N (total) o usuario=N. Repetible."),
    ] = [],
    max_comments: Annotated[
        list[str],
        typer.Option(help="Máximo de comentarios: N (total) o usuario=N. Repetible (usuario=0 = sin corregir)."),
    ] = [],
    verdict: Annotated[
        list[str],
        typer.Option(
            help="Estado de la revisión: approved, changes, commented, none. Repetible.",
        ),
    ] = [],
    with_pr: Annotated[
        Optional[bool], typer.Option("--with-pr/--without-pr", help="Solo repos con / sin PR.")
    ] = None,
    archived: Annotated[bool, typer.Option(help="Incluir repos archivados.")] = False,
    full_scan: Annotated[
        bool,
        typer.Option(help="No prefiltrar con la búsqueda de GitHub; listar todos los repos."),
    ] = False,
    sort: Annotated[
        str, typer.Option(help="Orden: name, commits, comments, user:<login>.")
    ] = "name",
    fmt: Annotated[
        str, typer.Option("-f", "--format", help="Salida: table, csv, json, list.")
    ] = "table",
    output: Annotated[
        Optional[Path], typer.Option("-o", "--output", help="Guardar el listado en un archivo.")
    ] = None,
    pdf_dir: Annotated[
        Optional[Path],
        typer.Option("--pdf", help="Generar el PDF de cada repo filtrado en esta carpeta."),
    ] = None,
    template: Annotated[
        Optional[str], typer.Option("-t", "--template", help="Plantilla para --pdf.")
    ] = None,
    config: Annotated[Optional[Path], typer.Option("-c", "--config", help="kent.toml para --pdf.")] = None,
    var: Annotated[list[str], typer.Option("-v", "--var", help="Variable de plantilla para --pdf.")] = [],
    only_modified: Annotated[
        bool,
        typer.Option(
            "-M",
            "--only-modified",
            help="Con --pdf: en el anexo de código, solo los archivos modificados en el PR.",
        ),
    ] = False,
    enunciado: Annotated[
        Optional[str], typer.Option("-e", "--enunciado", help="Consigna para --pdf.")
    ] = None,
    refresh: RefreshOpt = False,
    offline: OfflineOpt = False,
    no_cache: NoCacheOpt = False,
    max_age: MaxAgeOpt = None,
):
    """Lista los repositorios de una organización con métricas de su PR de corrección.

    Sirve para filtrar entregas (por commits, participantes o comentarios) y
    generar los PDF en masa con --pdf, o pasar la lista a `kent pdf --from`.
    """
    verdict_map = {"approved": "APPROVED", "changes": "CHANGES_REQUESTED",
                   "commented": "COMMENTED", "none": "NONE"}
    try:
        filters = Filters(
            match=match,
            min_commits=min_commits,
            max_commits=max_commits,
            with_users=[u.lstrip("@") for u in user],
            without_users=[u.lstrip("@") for u in without_user],
            min_comments=[CountFilter.parse(x) for x in min_comments],
            max_comments=[CountFilter.parse(x) for x in max_comments],
            with_pr=with_pr,
            verdict=[verdict_map[v.lower()] for v in verdict],
        )
        if match:
            re.compile(match)
    except (ValueError, KeyError, re.error) as e:
        raise typer.BadParameter(f"Filtro inválido: {e}")
    if fmt not in ("table", "csv", "json", "list"):
        raise typer.BadParameter("--format debe ser table, csv, json o list")
    _setup_cache(*_load_config(config), refresh, offline, no_cache, max_age)

    try:
        hint = None if full_scan else literal_hint(match)
        found = search_repo_names(owner, hint, archived) if hint else None
        if found is None:
            if match:
                typer.echo("Listando todos los repositorios (puede demorar)…", err=True)
            found = list_repo_names(owner, archived)
        names = [n for n in found if filters.name_ok(n)]
        typer.echo(f"{len(names)} repositorios coinciden por nombre; obteniendo datos…", err=True)

        def progress(done, total):
            if sys.stderr.isatty():
                typer.echo(f"\r  {done}/{total}", err=True, nl=done == total)

        stats = fetch_stats(owner, names, progress=progress if names else None)
    except (github.GhError, kcache.CacheMiss) as e:
        typer.secho(str(e), fg="red", err=True)
        raise typer.Exit(1)

    rows = [r for r in stats if filters.ok(r)]
    if sort == "commits":
        rows.sort(key=lambda r: (-r.commits, r.name))
    elif sort == "comments":
        rows.sort(key=lambda r: (-r.total_comments, r.name))
    elif sort.startswith("user:"):
        u = sort[5:]
        rows.sort(key=lambda r: (-r.comments.get(u, 0), r.name))
    else:
        rows.sort(key=lambda r: r.name)
    typer.echo(f"{len(rows)} de {len(stats)} repositorios pasan los filtros.", err=True)

    if fmt == "table" and output is None:
        if rows:
            _print_table(rows)
    else:
        buf = io.StringIO()
        if fmt == "csv":
            _write_csv(rows, buf)
        elif fmt == "json":
            json.dump([r.as_dict() for r in rows], buf, ensure_ascii=False, indent=2)
            buf.write("\n")
        elif fmt == "list":
            buf.writelines(r.target + "\n" for r in rows)
        else:  # table a archivo: usamos texto plano tabulado
            for r in rows:
                buf.write(f"{r.target}\t{r.commits}\t{r.verdict}\t{r.total_comments}\t{_fmt_comments(r.comments)}\n")
        if output:
            output.write_text(buf.getvalue(), encoding="utf-8")
            typer.echo(f"Listado guardado en {output}", err=True)
        else:
            sys.stdout.write(buf.getvalue())

    if pdf_dir:
        targets = [r.target for r in rows if r.pr]
        skipped = len(rows) - len(targets)
        if skipped:
            typer.secho(f"{skipped} repos sin PR se omiten para --pdf.", fg="yellow", err=True)
        s = _settings(
            config, template, var, enunciado,
            code_scope="modified" if only_modified else None,
        )
        failures = _generate(targets, s, pdf_dir)
        _report_cache()
        if failures:
            raise typer.Exit(1)
    else:
        _report_cache()


@app.command()
def templates():
    """Lista las plantillas disponibles (propias del usuario e incluidas)."""
    for t in user_templates():
        typer.echo(f"{t}\t(usuario: {user_templates_dir() / t})")
    for t in builtin_templates():
        typer.echo(f"{t}\t(incluida)")


@app.command()
def paths():
    """Muestra dónde busca kent la configuración y las plantillas."""
    found = _find_config()
    typer.echo(f"config activa:      {found or '(ninguna)'}")
    typer.echo(f"config global:      {config_dir() / 'kent.toml'}")
    typer.echo(f"plantillas usuario: {user_templates_dir()}")
    typer.echo(f"plantillas incluidas: {TYPST_DIR / 'templates'}")
    typer.echo(f"caché:              {kcache.default_dir()}")


@app.command("init-template")
def init_template(
    dest: Annotated[
        str,
        typer.Argument(help="Carpeta donde crear la plantilla, o su nombre con --user."),
    ],
    base: Annotated[str, typer.Option(help="Plantilla a copiar.")] = "default",
    user: Annotated[
        bool,
        typer.Option("--user", help="Crearla en la carpeta de plantillas del usuario (usable por nombre)."),
    ] = False,
):
    """Copia una plantilla para personalizarla."""
    src = resolve_template(base).parent
    target = user_templates_dir() / dest if user else Path(dest)
    if target.exists() and any(target.iterdir()):
        raise typer.BadParameter(f"{target} ya existe y no está vacía")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, target, dirs_exist_ok=True)
    use = dest if user else str(target)
    typer.echo(f"Plantilla copiada en {target}. Usala con: kent pdf owner/repo -t {use}")


cache_app = typer.Typer(help="Administrar la caché local de datos de GitHub.", no_args_is_help=True)
app.add_typer(cache_app, name="cache")


def _cache_from_config(config: Path | None) -> kcache.Cache:
    return _setup_cache(*_load_config(config))


@cache_app.command("info")
def cache_info(
    config: Annotated[Optional[Path], typer.Option("-c", "--config", help="kent.toml.")] = None,
):
    """Muestra dónde está la caché, su tamaño y la configuración de vencimiento."""
    c = _cache_from_config(config)
    typer.echo(f"carpeta:   {c.dir}")
    typer.echo(f"estado:    {'deshabilitada' if c.mode == 'off' else 'habilitada'}")
    typer.echo(f"ttl:       {_fmt_secs(c.ttl)} (PRs y métricas)")
    typer.echo(f"list_ttl:  {_fmt_secs(c.list_ttl)} (listados de repositorios)")
    st = c.stats()
    if not st:
        typer.echo("vacía")
        return
    total = 0
    for space, d in st.items():
        total += d["bytes"]
        oldest = datetime.fromtimestamp(d["oldest"]).strftime("%Y-%m-%d %H:%M") if d["oldest"] else "-"
        typer.echo(f"  {space:<10} {int(d['entries']):>6} entradas  {_fmt_bytes(d['bytes']):>9}  más antigua: {oldest}")
    typer.echo(f"total:     {_fmt_bytes(total)}")


@cache_app.command("clear")
def cache_clear(
    older_than: Annotated[
        Optional[str],
        typer.Option("--older-than", help="Borrar solo entradas más viejas que esto (p. ej. 7d)."),
    ] = None,
    config: Annotated[Optional[Path], typer.Option("-c", "--config", help="kent.toml.")] = None,
):
    """Borra la caché (toda, o solo las entradas viejas)."""
    c = _cache_from_config(config)
    try:
        secs = kcache.parse_duration(older_than, 0) if older_than else None
    except ValueError as e:
        raise typer.BadParameter(str(e))
    n = c.clear(secs)
    typer.echo(f"{n} entradas borradas de {c.dir}")


def _fmt_secs(secs: float) -> str:
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= n and secs % n == 0:
            return f"{int(secs // n)}{unit}"
    return f"{int(secs)}s"


def _fmt_bytes(n: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TiB"


@app.command("init-config")
def init_config(
    dest: Annotated[Optional[Path], typer.Argument(help="Por defecto ./kent.toml.")] = None,
    glob: Annotated[
        bool, typer.Option("--global", help="Crear la configuración global del usuario.")
    ] = False,
):
    """Crea un kent.toml de ejemplo."""
    if dest is None:
        dest = config_dir() / "kent.toml" if glob else Path("kent.toml")
    if dest.exists():
        raise typer.BadParameter(f"{dest} ya existe")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(EXAMPLE_CONFIG, encoding="utf-8")
    typer.echo(f"Creado {dest}")


EXAMPLE_CONFIG = """\
# Configuración de kent. Las rutas relativas son relativas a este archivo.
template = "default"     # nombre incluido, carpeta o archivo .typ
context = 4              # líneas previas al código comentado (-1 = hunk completo)
# tz = "America/Argentina/Buenos_Aires"
# enunciado = "repo:README.md"   # o un archivo local .md
# images = true          # descargar e incrustar las imágenes del Markdown
# commits = true
# events = true
# description = true
# summary = true

[meta]
# Cualquier clave queda disponible en la plantilla como meta.<clave>.
# Se pueden usar {repo}, {pr}, {pr_title}, {autor} dentro de los valores.
institucion = "Universidad"
materia = "Programación I"
docente = "Docente"
# comision = "Comisión A"
titulo = "Corrección: {pr_title}"
# logo = "logo.png"

[cache]
# Respuestas de GitHub guardadas en disco (~/.cache/kent) para no repetir consultas.
# enabled = true
# ttl = "10m"        # PRs y métricas: antes de esto no se consulta GitHub;
#                    # después se revalida con una consulta liviana
# list_ttl = "1h"    # listados de repositorios de la organización
# dir = "~/.cache/kent"

[code]
# Código completo del repositorio (en el último commit del PR) al final del PDF.
# enabled = true
# gitignore = true     # respetar los .gitignore del repositorio
# exclude = ["*.md", "docs/"]   # patrones adicionales, estilo .gitignore
# max_kb = 200         # archivos más grandes se listan pero no se muestran
# max_files = 400
# scope = "all"        # "modified": solo los archivos cambiados en el PR
# attach = false       # adjuntar el repositorio completo (sin .git) como .zip
"""
