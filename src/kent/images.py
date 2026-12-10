"""Descarga de imágenes referenciadas en el Markdown, para incrustarlas en el PDF.

Las URLs vienen de texto escrito por terceros (comentarios, README de la
entrega), así que se aplican restricciones:

- solo `https`;
- no se aceptan hosts locales ni direcciones IP privadas;
- tamaño máximo y verificación del formato por su contenido (no por la URL);
- el token de `gh` solo se envía a hosts de GitHub (para adjuntos de repos privados).

Las rutas relativas (p. ej. `img/diagrama.png` en el README de la entrega) se
resuelven contra el repositorio con la API de contenidos.
"""

from __future__ import annotations

import hashlib
import ipaddress
import posixpath
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import cache as _cache
from .github import GhError, gh_bytes

MAX_BYTES = 10 * 1024 * 1024
TIMEOUT = 15

GITHUB_HOSTS = ("github.com", "githubusercontent.com", "githubassets.com")


def sniff(data: bytes) -> str | None:
    """Extensión según el contenido, si Typst la puede mostrar."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    head = data[:1024].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in data[:4096].lower()):
        return "svg"
    return None


def _is_github(host: str) -> bool:
    host = host.lower()
    return any(host == h or host.endswith("." + h) for h in GITHUB_HOSTS)


def _public_host(host: str) -> bool:
    if not host or host.lower() in ("localhost",) or host.lower().endswith(".local"):
        return False
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


_token: str | None = None


def _gh_token() -> str | None:
    global _token
    if _token is None:
        try:
            _token = subprocess.run(
                ["gh", "auth", "token"], capture_output=True, text=True, check=False
            ).stdout.strip()
        except OSError:
            _token = ""
    return _token or None


class _NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Al redirigir fuera de GitHub (p. ej. a S3 firmado), no reenviar el token."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            host = urllib.parse.urlparse(newurl).hostname or ""
            if not _is_github(host):
                new.headers.pop("Authorization", None)
                new.unredirected_hdrs.pop("Authorization", None)
            if urllib.parse.urlparse(newurl).scheme != "https" or not _public_host(host):
                raise urllib.error.HTTPError(newurl, code, "redirección no permitida", headers, fp)
        return new


def _download(url: str) -> bytes:
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or not _public_host(u.hostname or ""):
        raise ValueError("solo se descargan imágenes https de hosts públicos")
    req = urllib.request.Request(url, headers={"User-Agent": "kent"})
    if _is_github(u.hostname or "") and (tok := _gh_token()):
        req.add_header("Authorization", f"token {tok}")
    opener = urllib.request.build_opener(_NoAuthOnRedirect)
    with opener.open(req, timeout=TIMEOUT) as resp:
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("imagen demasiado grande")
    return data


@dataclass
class RepoRef:
    """Repositorio y commit contra los que se resuelven rutas relativas."""

    owner: str
    name: str
    ref: str | None = None
    base_dir: str = ""  # carpeta del documento dentro del repo


@dataclass
class ImageStore:
    """Junta las imágenes del documento: `resolve()` devuelve la ruta Typst
    (`/assets/img/<hash>.<ext>`) o None si no se pudo obtener."""

    enabled: bool = True
    files: dict[str, bytes] = field(default_factory=dict)  # nombre → contenido
    failed: dict[str, str] = field(default_factory=dict)  # url → motivo

    def resolve(
        self, src: str, repo: RepoRef | None = None, local_dir: Path | None = None
    ) -> str | None:
        if not self.enabled or not src:
            return None
        src = src.strip()
        try:
            data = self._local(src, local_dir) if local_dir else None
            if data is None:
                data = self._fetch(src, repo)
        except (OSError, ValueError, GhError, urllib.error.URLError, _cache.CacheMiss) as e:
            self.failed[src] = str(e)
            return None
        ext = sniff(data)
        if ext is None:
            self.failed[src] = "formato no soportado"
            return None
        name = hashlib.sha256(data).hexdigest()[:20] + "." + ext
        self.files[name] = data
        return f"/assets/img/{name}"

    @staticmethod
    def _local(src: str, base: Path) -> bytes | None:
        """Imagen relativa a un documento local (solo dentro de su carpeta)."""
        if urllib.parse.urlparse(src).scheme:
            return None
        p = (base / urllib.parse.unquote(src)).resolve()
        if not p.is_relative_to(base.resolve()) or not p.is_file():
            return None
        if p.stat().st_size > MAX_BYTES:
            raise ValueError("imagen demasiado grande")
        return p.read_bytes()

    def _fetch(self, src: str, repo: RepoRef | None) -> bytes:
        parsed = urllib.parse.urlparse(src)
        c = _cache.current()
        if parsed.scheme in ("http", "https"):
            key = ["url", src]
            data = c.read_bytes("img", key)
            if data is not None:
                return data
            if c.offline:
                raise _cache.CacheMiss("imagen no guardada en la caché")
            data = _download(src)
            c.put_bytes("img", key, data)
            return data
        if parsed.scheme or src.startswith("//") or repo is None:
            raise ValueError("ruta de imagen no soportada")
        # Ruta relativa al documento dentro del repositorio
        path = urllib.parse.unquote(parsed.path)
        joined = posixpath.normpath("/" + posixpath.join(repo.base_dir, path)).lstrip("/")
        key = ["repo", repo.owner.lower(), repo.name.lower(), repo.ref, joined]
        data = c.read_bytes("img", key)
        if data is not None:
            return data
        if c.offline:
            raise _cache.CacheMiss("imagen no guardada en la caché")
        endpoint = f"repos/{repo.owner}/{repo.name}/contents/{urllib.parse.quote(joined)}"
        if repo.ref:
            endpoint += f"?ref={urllib.parse.quote(repo.ref)}"
        data = gh_bytes("api", endpoint, "-H", "Accept: application/vnd.github.raw")
        if len(data) > MAX_BYTES:
            raise ValueError("imagen demasiado grande")
        c.put_bytes("img", key, data)
        return data
