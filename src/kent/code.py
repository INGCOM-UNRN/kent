"""Código completo del repositorio para anexar al informe.

Se descarga el tarball del commit (un solo pedido a GitHub, guardado en caché
para siempre porque un commit no cambia), se filtran los archivos según los
`.gitignore` del propio repositorio y exclusiones adicionales, y se genera la
sección Typst con el árbol de archivos y cada archivo con números de línea.
"""

from __future__ import annotations

import io
import tarfile
import zipfile
from dataclasses import dataclass, field

from pathspec import GitIgnoreSpec

from . import cache as _cache
from .diffhunk import lang_for
from .github import GhError, gh_bytes
from .typst_syntax import call

SNAPSHOT_VERSION = 1


# ------------------------------------------------------------------ descarga


def _decode(data: bytes) -> str | None:
    """Texto del archivo, o None si es binario."""
    if b"\0" in data[:8192]:
        return None
    for enc in ("utf-8", "cp1252"):  # cp1252: fuentes guardadas en Windows
        try:
            return data.decode(enc).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            continue
    return None


def _snapshot_from_tarball(blob: bytes) -> list[dict]:
    files = [
        {"path": path, "size": len(data), "text": _decode(data)}
        for path, data, _mode in _tar_members(blob)
    ]
    files.sort(key=lambda f: f["path"])
    return files


def fetch_tarball(owner: str, name: str, sha: str) -> bytes:
    """Tarball (.tar.gz) del repositorio en el commit `sha`.

    Un commit es inmutable, así que la caché no vence.
    """
    c = _cache.current()
    key = [SNAPSHOT_VERSION, owner.lower(), name.lower(), sha]
    blob = c.read_bytes("tarball", key)
    if blob is not None:
        return blob
    if c.offline:
        raise _cache.CacheMiss(
            f"el código de {owner}/{name}@{sha[:7]} no está en la caché; "
            "ejecutá una vez sin --offline para guardarlo"
        )
    blob = gh_bytes("api", f"repos/{owner}/{name}/tarball/{sha}")
    c.put_bytes("tarball", key, blob)
    return blob


def _tar_members(blob: bytes):
    """(ruta relativa, bytes) de cada archivo regular del tarball, de forma segura."""
    try:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
            for m in tar.getmembers():
                if not m.isfile():
                    continue  # directorios, enlaces simbólicos, etc.
                # El tarball de GitHub tiene una carpeta raíz "owner-repo-sha/".
                parts = m.name.split("/", 1)
                if len(parts) < 2 or not parts[1]:
                    continue
                path = parts[1]
                if path.startswith("/") or ".." in path.split("/"):
                    continue
                f = tar.extractfile(m)
                yield path, (f.read() if f else b""), m.mode
    except (tarfile.TarError, OSError, EOFError) as e:
        raise GhError(f"No se pudo leer el código del repositorio: {e}") from e


def tar_paths(blob: bytes):
    for path, _data, _mode in _tar_members(blob):
        yield path


def fetch_snapshot(owner: str, name: str, sha: str) -> list[dict]:
    """Archivos de texto/binarios del repositorio en el commit `sha`."""
    return _snapshot_from_tarball(fetch_tarball(owner, name, sha))


def repo_zip(blob: bytes, root: str) -> bytes:
    """ZIP con todos los archivos del repositorio (sin .git), bajo la carpeta `root`."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for path, data, mode in sorted(_tar_members(blob)):
            info = zipfile.ZipInfo(f"{root}/{path}", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (mode & 0o777 | 0o100000) << 16
            z.writestr(info, data)
    return out.getvalue()


# ------------------------------------------------------------------ filtrado


class GitIgnore:
    """Aplica los `.gitignore` del repositorio, incluidos los de subcarpetas."""

    def __init__(self, files: list[dict], extra: list[str] | None = None):
        self.specs: list[tuple[str, GitIgnoreSpec]] = []
        for f in files:
            p = f["path"]
            if p == ".gitignore" or p.endswith("/.gitignore"):
                base = p[: -len(".gitignore")].rstrip("/")
                self.specs.append((base, GitIgnoreSpec.from_lines((f["text"] or "").splitlines())))
        if extra:
            self.specs.append(("", GitIgnoreSpec.from_lines(extra)))
        # Los más profundos se evalúan al final: tienen la última palabra.
        self.specs.sort(key=lambda s: (s[0].count("/") + (1 if s[0] else 0)))

    def _check(self, path: str, is_dir: bool) -> bool:
        result = None
        for base, spec in self.specs:
            if base and not path.startswith(base + "/"):
                continue
            rel = path[len(base) + 1 :] if base else path
            r = spec.check_file(rel + "/" if is_dir else rel).include
            if r is not None:
                result = r
        return bool(result)

    def ignored(self, path: str) -> bool:
        parts = path.split("/")
        # Si una carpeta está ignorada, todo su contenido lo está (como en git).
        for i in range(1, len(parts)):
            if self._check("/".join(parts[:i]), is_dir=True):
                return True
        return self._check(path, is_dir=False)


@dataclass
class CodeOptions:
    enabled: bool = True
    gitignore: bool = True
    exclude: list[str] = field(default_factory=list)  # patrones estilo .gitignore
    max_kb: int = 200  # archivos más grandes se listan pero no se muestran
    max_files: int = 400
    scope: str = "all"  # "all" | "modified" (solo archivos cambiados en el PR)
    attach: bool = False  # adjuntar el repositorio completo como .zip


@dataclass
class CodeFile:
    path: str
    size: int
    text: str | None
    status: str  # "ok" | "binary" | "large"


@dataclass
class CodeSelection:
    files: list[CodeFile]
    ignored: list[str]
    truncated: int = 0  # archivos no mostrados por superar max_files
    unchanged: list[str] = field(default_factory=list)  # omitidos por no cambiar en el PR

    def index(self) -> dict[str, tuple[int, int]]:
        """Ruta → (índice del archivo en el informe, cantidad de líneas)."""
        out = {}
        for f in self.files:
            if f.status == "ok":
                nlines = len((f.text or "").rstrip("\n").split("\n"))
                out[f.path] = (len(out), nlines)
        return out


def select_files(
    snapshot: list[dict], opts: CodeOptions, modified: set[str] | None = None
) -> CodeSelection:
    gi = GitIgnore(snapshot if opts.gitignore else [], opts.exclude)
    files: list[CodeFile] = []
    ignored: list[str] = []
    unchanged: list[str] = []
    for f in snapshot:
        if gi.ignored(f["path"]):
            ignored.append(f["path"])
            continue
        if opts.scope == "modified" and f["path"] not in (modified or set()):
            unchanged.append(f["path"])
            continue
        if f["text"] is None:
            status = "binary"
        elif f["size"] > opts.max_kb * 1024:
            status = "large"
        else:
            status = "ok"
        files.append(CodeFile(f["path"], f["size"], f["text"], status))
    truncated = 0
    shown = [f for f in files if f.status == "ok"]
    if len(shown) > opts.max_files:
        drop = {f.path for f in shown[opts.max_files :]}
        truncated = len(drop)
        for f in files:
            if f.path in drop:
                f.status = "skipped"
    return CodeSelection(files, ignored, truncated, unchanged)


# ------------------------------------------------------------------ Typst


def file_anchor(index: int, line: int) -> str:
    return f"kent-c-{index}-{line}"


def _tree_rows(sel: CodeSelection, modified: set[str]) -> list[dict]:
    rows = []
    seen_dirs: set[str] = set()
    for f in sel.files:
        parts = f.path.split("/")
        for depth in range(len(parts) - 1):
            d = "/".join(parts[: depth + 1])
            if d not in seen_dirs:
                seen_dirs.add(d)
                rows.append({"depth": depth, "name": parts[depth] + "/", "dir": True,
                             "status": "", "modified": False, "size": 0})
        rows.append({
            "depth": len(parts) - 1,
            "name": parts[-1],
            "dir": False,
            "status": f.status,
            "modified": f.path in modified,
            "size": f.size,
        })
    return rows


def build_section(
    sel: CodeSelection,
    *,
    repo: str,
    sha: str,
    url: str | None,
    repo_url: str | None = None,
    modified: set[str],
    marks: dict[str, dict[int, list[int]]],
) -> str:
    """Markup Typst de la sección de código.

    `marks`: ruta → {línea → [números de hilo]}. Las anclas de las líneas son
    `kent-c-<índice del archivo>-<línea>` (ver `CodeSelection.index`).
    """
    out = [
        call(
            "kent-code-summary",
            repo=repo,
            repo_url=repo_url,
            sha=sha,
            url=url,
            shown=sum(1 for f in sel.files if f.status == "ok"),
            binary=sum(1 for f in sel.files if f.status == "binary"),
            large=sum(1 for f in sel.files if f.status == "large"),
            skipped=sel.truncated,
            ignored=len(sel.ignored),
            unchanged=len(sel.unchanged),
            tree=_tree_rows(sel, modified),
        )
    ]
    index = sel.index()
    for f in sel.files:
        if f.status != "ok":
            continue
        i = index[f.path][0]
        file_marks = marks.get(f.path, {})
        text = f.text.rstrip("\n") if f.text else ""
        out.append(
            call(
                "kent-code-file",
                path=f.path,
                lang=lang_for(f.path),
                text=text,
                index=i,
                modified=f.path in modified,
                marks={str(line): nums for line, nums in sorted(file_marks.items())},
            )
        )
    return "\n\n".join(out) + "\n"
