"""Caché local en disco de las respuestas de GitHub.

Cada entrada es un JSON en `<dir>/<espacio>/<hash>.json` con la fecha de
creación, una huella opcional (`fingerprint`) para revalidar y los datos.

Modos:
  normal   usa la entrada si es más nueva que el TTL; si venció y hay huella,
           el llamador puede revalidarla con una consulta liviana (`touch`).
  refresh  ignora lo guardado, consulta GitHub y actualiza la caché.
  offline  usa la caché sin importar la antigüedad; nunca consulta GitHub.
  off      no lee ni escribe la caché.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MODES = ("normal", "refresh", "offline", "off")

DEFAULT_TTL = 10 * 60  # datos de PRs y métricas
DEFAULT_LIST_TTL = 60 * 60  # listados de repositorios de una organización


class CacheMiss(RuntimeError):
    """En modo offline, el dato pedido no está en la caché."""


_SPACE_DESC = {
    "pr": "el pull request",
    "prs": "la lista de PRs del repositorio",
    "file": "el archivo del repositorio",
    "search": "la búsqueda de repositorios",
    "repolist": "el listado de repositorios de la organización",
    "stats": "las métricas del repositorio",
    "tarball": "el código del repositorio",
    "img": "la imagen",
    "prfiles": "la lista de archivos del PR",
}


def default_dir() -> Path:
    if env := os.environ.get("KENT_CACHE_DIR"):
        return Path(env).expanduser()
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "kent"


_DUR_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([smhd]?)\s*$", re.I)
_UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_duration(value: str | int | float | None, default: float) -> float:
    """`600`, `"90s"`, `"10m"`, `"2h"`, `"1d"` → segundos."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    m = _DUR_RE.match(value)
    if not m:
        raise ValueError(f"Duración inválida: {value!r} (usá p. ej. 30s, 10m, 2h, 1d)")
    return float(m.group(1)) * _UNITS[m.group(2).lower()]


@dataclass
class Entry:
    data: Any
    created: float
    fingerprint: Any = None

    @property
    def age(self) -> float:
        return time.time() - self.created


class Cache:
    def __init__(
        self,
        directory: Path | None = None,
        mode: str = "normal",
        ttl: float = DEFAULT_TTL,
        list_ttl: float = DEFAULT_LIST_TTL,
    ):
        if mode not in MODES:
            raise ValueError(f"Modo de caché inválido: {mode!r}")
        self.dir = directory or default_dir()
        self.mode = mode
        self.ttl = ttl
        self.list_ttl = list_ttl
        self.hits = 0  # usados sin consultar GitHub
        self.revalidated = 0  # verificados con una consulta liviana
        self.downloads = 0  # descargados completos

    # ---------------------------------------------------------------- claves
    def _path(self, space: str, key: Any) -> Path:
        raw = json.dumps(key, sort_keys=True, ensure_ascii=False)
        h = hashlib.sha256(raw.encode()).hexdigest()[:32]
        return self.dir / space / f"{h}.json"

    # ---------------------------------------------------------------- lectura
    def read(self, space: str, key: Any) -> Entry | None:
        """Devuelve la entrada guardada (sin mirar el TTL), o None."""
        if self.mode in ("off", "refresh"):
            return None
        p = self._path(space, key)
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            return Entry(raw["data"], raw["created"], raw.get("fingerprint"))
        except (OSError, ValueError, KeyError):
            return None

    def fresh(self, entry: Entry | None, ttl: float | None = None) -> bool:
        if entry is None:
            return False
        if self.mode == "offline":
            return True
        return entry.age < (self.ttl if ttl is None else ttl)

    def get(self, space: str, key: Any, ttl: float | None = None) -> Any | None:
        """Datos si hay una entrada fresca (o cualquiera en modo offline)."""
        e = self.read(space, key)
        if self.fresh(e, ttl):
            self.hits += 1
            return e.data
        if self.mode == "offline":
            what = _SPACE_DESC.get(space, space)
            raise CacheMiss(
                f"{what} no está en la caché; ejecutá una vez sin --offline para guardarlo"
            )
        return None

    # ---------------------------------------------------------------- escritura
    def put(
        self, space: str, key: Any, data: Any, fingerprint: Any = None, count: bool = True
    ) -> None:
        if count:
            self.downloads += 1
        if self.mode == "off":
            return
        p = self._path(space, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "key": key,
            "created": time.time(),
            "fingerprint": fingerprint,
            "data": data,
        }
        fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, p)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    # ---------------------------------------------------------------- binarios
    def read_bytes(self, space: str, key: Any) -> bytes | None:
        """Datos binarios guardados (sin vencimiento: para contenido inmutable)."""
        if self.mode in ("off", "refresh"):
            return None
        try:
            data = self._path(space, key).with_suffix(".bin").read_bytes()
        except OSError:
            return None
        self.hits += 1
        return data

    def put_bytes(self, space: str, key: Any, data: bytes) -> None:
        self.downloads += 1
        if self.mode == "off":
            return
        p = self._path(space, key).with_suffix(".bin")
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, p)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def touch(self, space: str, key: Any, entry: Entry) -> None:
        """Marca como fresca una entrada revalidada (sin cambios en GitHub)."""
        self.revalidated += 1
        self.put(space, key, entry.data, entry.fingerprint, count=False)

    def summary(self) -> str:
        return (
            f"caché: {self.hits} reutilizados, {self.revalidated} revalidados, "
            f"{self.downloads} descargados"
        )

    @property
    def offline(self) -> bool:
        return self.mode == "offline"

    @property
    def can_revalidate(self) -> bool:
        return self.mode == "normal"

    # ---------------------------------------------------------------- gestión
    def stats(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        if not self.dir.is_dir():
            return out
        for space in sorted(p for p in self.dir.iterdir() if p.is_dir()):
            files = [f for f in space.iterdir() if f.suffix in (".json", ".bin")]
            out[space.name] = {
                "entries": len(files),
                "bytes": sum(f.stat().st_size for f in files),
                "oldest": min((f.stat().st_mtime for f in files), default=0),
            }
        return out

    def clear(self, older_than: float | None = None) -> int:
        if not self.dir.is_dir():
            return 0
        if older_than is None:
            n = sum(1 for f in self.dir.rglob("*") if f.suffix in (".json", ".bin"))
            shutil.rmtree(self.dir)
            return n
        limit = time.time() - older_than
        n = 0
        for f in self.dir.rglob("*"):
            if f.suffix in (".json", ".bin") and f.stat().st_mtime < limit:
                f.unlink(missing_ok=True)
                n += 1
        return n


_current = Cache(mode="off")


def configure(cache: Cache) -> Cache:
    global _current
    _current = cache
    return cache


def current() -> Cache:
    return _current
