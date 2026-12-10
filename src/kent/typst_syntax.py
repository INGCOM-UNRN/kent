"""Helpers para generar código Typst de forma segura desde Python."""

from __future__ import annotations

import string
from typing import Any

_ESCAPE = set(string.punctuation)


def escape_markup(text: str) -> str:
    """Escapa texto plano para el modo markup de Typst.

    Todo signo de puntuación ASCII se antepone con `\\`, lo que en Typst siempre
    produce el carácter literal. Los saltos de línea se convierten en espacios.
    """
    out = []
    for ch in text:
        if ch in _ESCAPE:
            out.append("\\" + ch)
        elif ch in "\r\n":
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def string_lit(text: str) -> str:
    """Literal de string de Typst."""
    out = ['"']
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            continue
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{{{ord(ch):x}}}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


class Markup(str):
    """Marca un string como markup Typst ya generado (se emite como `[...]`)."""


class Code(str):
    """Marca un string como expresión Typst ya generada (se emite tal cual)."""


def literal(value: Any) -> str:
    """Convierte un valor Python a un literal Typst."""
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Code):
        return str(value)
    if isinstance(value, Markup):
        return f"[{value}]"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return string_lit(value)
    if isinstance(value, dict):
        if not value:
            return "(:)"
        items = ", ".join(f"{string_lit(str(k))}: {literal(v)}" for k, v in value.items())
        return f"({items})"
    if isinstance(value, (list, tuple)):
        if not value:
            return "()"
        return "(" + ", ".join(literal(v) for v in value) + ",)"
    raise TypeError(f"No se puede convertir {type(value)!r} a Typst")


def call(fn: str, *args: Any, trailing: str | None = None, **kwargs: Any) -> str:
    """Genera `#fn(arg, k: v)[body]`."""
    parts = [literal(a) for a in args]
    parts += [f"{k.replace('_', '-')}: {literal(v)}" for k, v in kwargs.items()]
    s = f"#{fn}({', '.join(parts)})"
    if trailing is not None:
        s += f"[{trailing}]"
    return s
