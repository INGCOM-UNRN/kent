"""Obtención de datos de GitHub usando el CLI `gh` (que ya tiene acceso a repos privados)."""

from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from . import cache as _cache


class GhError(RuntimeError):
    pass


def gh(*args: str, input: str | None = None) -> str:
    try:
        proc = subprocess.run(
            ["gh", *args], capture_output=True, text=True, input=input, check=False
        )
    except FileNotFoundError as e:  # pragma: no cover
        raise GhError("No se encontró el comando `gh` en el PATH") from e
    if proc.returncode != 0:
        raise GhError(proc.stderr.strip() or f"gh {' '.join(args)} falló")
    return proc.stdout


def gh_bytes(*args: str) -> bytes:
    """Como gh(), pero devuelve la salida binaria (p. ej. un tarball)."""
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, check=False)
    except FileNotFoundError as e:  # pragma: no cover
        raise GhError("No se encontró el comando `gh` en el PATH") from e
    if proc.returncode != 0:
        raise GhError(proc.stderr.decode(errors="replace").strip() or f"gh {' '.join(args)} falló")
    return proc.stdout


def graphql(query: str, **variables: Any) -> dict:
    args = ["api", "graphql", "-f", f"query={query}"]
    for k, v in variables.items():
        if v is None:
            continue
        flag = "-F" if isinstance(v, int) else "-f"
        args += [flag, f"{k}={v}"]
    data = json.loads(gh(*args))
    if data.get("errors"):
        raise GhError("; ".join(e.get("message", str(e)) for e in data["errors"]))
    return data["data"]


_URL_RE = re.compile(r"github\.com[/:]([^/]+)/([^/#?]+?)(?:\.git)?(?:/pull/(\d+))?(?:[/#?].*)?$")


def parse_target(target: str) -> tuple[str, str, int | None]:
    """Acepta `owner/repo`, `owner/repo#N`, URL del repo o URL del PR."""
    target = target.strip()
    m = _URL_RE.search(target)
    if m:
        return m.group(1), m.group(2), int(m.group(3)) if m.group(3) else None
    m = re.fullmatch(r"([^/\s]+)/([^/#\s]+)(?:#(\d+))?", target)
    if m:
        return m.group(1), m.group(2), int(m.group(3)) if m.group(3) else None
    raise GhError(f"No se reconoce el repositorio/PR: {target!r}")


# ---------------------------------------------------------------------------

_ACTOR = "actor { login }"

TIMELINE_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    url
    pullRequest(number: $number) {
      number title url state isDraft body createdAt mergedAt closedAt updatedAt headRefOid
      author { login }
      baseRefName headRefName additions deletions changedFiles
      commits { totalCount }
      files(first: 100) { nodes { path additions deletions changeType } }
      timelineItems(first: 100, after: $after, itemTypes: [
        PULL_REQUEST_COMMIT, ISSUE_COMMENT, PULL_REQUEST_REVIEW, MERGED_EVENT,
        CLOSED_EVENT, REOPENED_EVENT, HEAD_REF_FORCE_PUSHED_EVENT,
        READY_FOR_REVIEW_EVENT, REVIEW_REQUESTED_EVENT
      ]) {
        pageInfo { hasNextPage endCursor }
        nodes {
          __typename
          ... on PullRequestCommit {
            url
            commit {
              oid abbreviatedOid messageHeadline messageBody committedDate
              authoredDate additions deletions
              author { name user { login } }
            }
          }
          ... on IssueComment { id author { login } body createdAt url }
          ... on PullRequestReview { id author { login } body state submittedAt createdAt url }
          ... on MergedEvent { ACTOR createdAt mergeRefName commit { abbreviatedOid } }
          ... on ClosedEvent { ACTOR createdAt }
          ... on ReopenedEvent { ACTOR createdAt }
          ... on HeadRefForcePushedEvent {
            ACTOR createdAt
            beforeCommit { abbreviatedOid } afterCommit { abbreviatedOid }
          }
          ... on ReadyForReviewEvent { ACTOR createdAt }
          ... on ReviewRequestedEvent {
            ACTOR createdAt
            requestedReviewer { ... on User { login } ... on Team { name } }
          }
        }
      }
    }
  }
}
""".replace("ACTOR", _ACTOR)

THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 50, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated path line startLine originalLine
          originalStartLine diffSide startDiffSide subjectType
          resolvedBy { login }
          comments(first: 100) {
            nodes {
              id author { login } body createdAt url diffHunk outdated
              pullRequestReview { id }
              replyTo { id }
              commit { abbreviatedOid }
              originalCommit { abbreviatedOid }
            }
          }
        }
      }
    }
  }
}
"""

LIST_PRS_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 50, orderBy: {field: CREATED_AT, direction: ASC}) {
      nodes { number title state }
    }
  }
}
"""


# Consulta liviana para saber si un PR cambió desde que se guardó en caché.
# `updatedAt` cambia con comentarios, reviews y commits; resolver un hilo no
# siempre lo modifica, por eso se incluye también el estado de los hilos.
PR_FINGERPRINT_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      updatedAt headRefOid state
      reviewThreads(first: 100) { totalCount nodes { isResolved } }
    }
  }
}
"""


# Cambiar al modificar TIMELINE_QUERY/THREADS_QUERY, para no usar entradas viejas.
PR_CACHE_VERSION = 2


def _pr_fingerprint(pr: dict) -> list:
    threads = pr.get("reviewThreads") or {
        "totalCount": len(pr.get("threads", [])),
        "nodes": pr.get("threads", [])[:100],
    }
    return [
        pr.get("updatedAt"),
        pr.get("headRefOid"),
        pr.get("state"),
        threads["totalCount"],
        [bool(t["isResolved"]) for t in threads["nodes"]],
    ]


def list_prs(owner: str, name: str) -> list[dict]:
    c = _cache.current()
    key = [owner.lower(), name.lower()]
    cached = c.get("prs", key)
    if cached is not None:
        return cached
    data = graphql(LIST_PRS_QUERY, owner=owner, name=name)
    repo = data.get("repository") or {}
    prs = repo.get("pullRequests", {}).get("nodes", [])
    c.put("prs", key, prs)
    return prs


def fetch_pr(owner: str, name: str, number: int) -> dict:
    """Devuelve el PR con `timeline` y `threads` completos, usando la caché.

    Si la entrada venció, se revalida con una consulta liviana y solo se
    descarga de nuevo si el PR cambió.
    """
    c = _cache.current()
    key = [PR_CACHE_VERSION, owner.lower(), name.lower(), number]
    entry = c.read("pr", key)
    if c.fresh(entry):
        c.hits += 1
        return entry.data
    if c.offline:
        raise _cache.CacheMiss(f"{owner}/{name}#{number} no está en la caché (modo offline)")
    if entry is not None and c.can_revalidate:
        data = graphql(PR_FINGERPRINT_QUERY, owner=owner, name=name, number=number)
        live = ((data.get("repository") or {}).get("pullRequest")) or {}
        if live and _pr_fingerprint(live) == entry.fingerprint:
            c.touch("pr", key, entry)
            return entry.data
    pr = _fetch_pr_live(owner, name, number)
    c.put("pr", key, pr, fingerprint=_pr_fingerprint(pr))
    return pr


def _fetch_pr_live(owner: str, name: str, number: int) -> dict:
    pr: dict | None = None
    repo_info: dict = {}
    timeline: list[dict] = []
    after = None
    while True:
        data = graphql(TIMELINE_QUERY, owner=owner, name=name, number=number, after=after)
        repo = data["repository"]
        if repo is None or repo.get("pullRequest") is None:
            raise GhError(f"No se encontró el PR #{number} en {owner}/{name}")
        page = repo["pullRequest"]
        if pr is None:
            pr = {k: v for k, v in page.items() if k != "timelineItems"}
            repo_info = {"nameWithOwner": repo["nameWithOwner"], "url": repo["url"]}
        timeline += page["timelineItems"]["nodes"]
        info = page["timelineItems"]["pageInfo"]
        if not info["hasNextPage"]:
            break
        after = info["endCursor"]

    threads: list[dict] = []
    after = None
    while True:
        data = graphql(THREADS_QUERY, owner=owner, name=name, number=number, after=after)
        rt = data["repository"]["pullRequest"]["reviewThreads"]
        threads += rt["nodes"]
        if not rt["pageInfo"]["hasNextPage"]:
            break
        after = rt["pageInfo"]["endCursor"]

    assert pr is not None
    pr["repository"] = repo_info
    pr["timeline"] = timeline
    pr["threads"] = threads
    return pr


def pr_changed_files(pr: dict) -> set[str]:
    """Rutas modificadas en el PR (el GraphQL trae hasta 100; si hay más, se pagina por REST)."""
    paths = {f["path"] for f in (pr.get("files") or {}).get("nodes", [])}
    total = pr.get("changedFiles") or 0
    if total <= len(paths):
        return paths
    owner, name = pr["repository"]["nameWithOwner"].split("/", 1)
    c = _cache.current()
    key = [owner.lower(), name.lower(), pr["number"], pr.get("headRefOid"), pr.get("updatedAt")]
    cached = c.get("prfiles", key)
    if cached is None:
        out = gh(
            "api", "--paginate", f"repos/{owner}/{name}/pulls/{pr['number']}/files?per_page=100",
            "--jq", ".[].filename",
        )
        cached = sorted({line for line in out.splitlines() if line})
        c.put("prfiles", key, cached)
    return paths | set(cached)


def fetch_repo_file(owner: str, name: str, path: str, ref: str | None = None) -> str:
    c = _cache.current()
    key = [owner.lower(), name.lower(), path, ref]
    cached = c.get("file", key)
    if cached is not None:
        return cached
    endpoint = f"repos/{owner}/{name}/contents/{path}"
    if ref:
        endpoint += f"?ref={ref}"
    text = gh("api", endpoint, "-H", "Accept: application/vnd.github.raw")
    c.put("file", key, text)
    return text
