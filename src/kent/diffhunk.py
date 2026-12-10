"""Parseo de `diffHunk` para mostrar el código alrededor de un comentario."""

from __future__ import annotations

import re
from dataclasses import dataclass

_HEADER = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")

EXT_LANG = {
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".py": "python", ".java": "java", ".js": "js", ".ts": "ts", ".rs": "rust",
    ".go": "go", ".rb": "ruby", ".sh": "bash", ".md": "md", ".json": "json",
    ".yml": "yaml", ".yaml": "yaml", ".toml": "toml", ".cs": "cs", ".kt": "kotlin",
    ".html": "html", ".css": "css", ".sql": "sql", ".typ": "typ", ".tex": "latex",
    ".hs": "haskell", ".php": "php", ".lua": "lua", ".s": "asm", ".asm": "asm",
}

MAKEFILE_NAMES = {"makefile", "gnumakefile", "cmakelists.txt"}


def lang_for(path: str | None) -> str | None:
    if not path:
        return None
    name = path.rsplit("/", 1)[-1].lower()
    if name in MAKEFILE_NAMES:
        return "make" if "make" in name and "cmake" not in name else "cmake"
    if "." in name:
        return EXT_LANG.get("." + name.rsplit(".", 1)[-1])
    return None


@dataclass
class HunkLine:
    kind: str  # "add" | "del" | "ctx" | "meta"
    old: int | None
    new: int | None
    text: str


def parse_hunk(hunk: str) -> list[HunkLine]:
    lines: list[HunkLine] = []
    old = new = 0
    for raw in hunk.splitlines():
        m = _HEADER.match(raw)
        if m:
            old, new = int(m.group(1)), int(m.group(2))
            lines.append(HunkLine("meta", None, None, raw))
            continue
        if raw.startswith("\\"):
            continue  # "\ No newline at end of file"
        tag, text = (raw[:1], raw[1:]) if raw else (" ", "")
        if tag == "+":
            lines.append(HunkLine("add", None, new, text))
            new += 1
        elif tag == "-":
            lines.append(HunkLine("del", old, None, text))
            old += 1
        else:
            lines.append(HunkLine("ctx", old, new, text))
            old += 1
            new += 1
    return lines


def context_window(
    hunk: str,
    line: int | None,
    start_line: int | None,
    side: str | None,
    context: int,
) -> tuple[list[HunkLine], int, int]:
    """Recorta el hunk al estilo de la web de GitHub.

    Devuelve (líneas, índice_inicio_resaltado, índice_fin_resaltado) relativos a
    la lista recortada. `context` es la cantidad de líneas previas a mostrar
    (negativo = todo el hunk).
    """
    lines = [ln for ln in parse_hunk(hunk) if ln.kind != "meta"]
    if not lines:
        return [], 0, -1
    use_old = (side or "RIGHT").upper() == "LEFT"

    def find(num: int | None) -> int | None:
        if num is None:
            return None
        for i in range(len(lines) - 1, -1, -1):
            ln = lines[i]
            if (ln.old if use_old else ln.new) == num:
                return i
        return None

    # GitHub corta el hunk justo en la línea comentada.
    end = find(line)
    if end is None:
        end = len(lines) - 1
    start = find(start_line) if start_line and start_line != line else None
    if start is None or start > end:
        start = end
    first = 0 if context < 0 else max(0, start - context)
    window = lines[first : end + 1]
    return window, start - first, end - first
