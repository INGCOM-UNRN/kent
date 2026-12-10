"""Listado de repositorios de una organización con métricas de su PR de corrección."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from . import cache as _cache
from .github import GhError, graphql

LIST_REPOS_QUERY = """
query($login: String!, $after: String) {
  repositoryOwner(login: $login) {
    repositories(first: 100, after: $after, orderBy: {field: NAME, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes { name isArchived }
    }
  }
}
"""

# Fragmento por repositorio; se piden varios por consulta usando alias.
REPO_FRAGMENT = """
fragment RepoStats on Repository {
  name nameWithOwner url isArchived pushedAt
  defaultBranchRef { target { ... on Commit { history { totalCount } } } }
  pullRequests(first: 5, orderBy: {field: CREATED_AT, direction: ASC}) {
    totalCount
    nodes {
      number title state url createdAt updatedAt
      author { login }
      commits(first: 100) { totalCount nodes { commit { author { name user { login } } } } }
      comments(first: 100) { totalCount nodes { author { login } } }
      reviews(first: 100) { nodes { author { login } body state } }
      reviewThreads(first: 100) {
        nodes { comments(first: 50) { nodes { author { login } } } }
      }
    }
  }
}
"""


def choose_pr(prs: list[dict]) -> dict | None:
    """El PR de corrección: el llamado "Feedback" (Classroom), si no el primero abierto."""
    if not prs:
        return None
    fb = [p for p in prs if p["title"].strip().lower() == "feedback"]
    open_ = [p for p in prs if p["state"] == "OPEN"]
    return (fb or open_ or prs)[0]


@dataclass
class RepoStats:
    owner: str
    name: str
    url: str
    archived: bool
    pushed_at: str | None
    branch_commits: int
    pr_count: int
    pr: int | None = None
    pr_title: str | None = None
    pr_state: str | None = None
    pr_commits: int = 0
    reviews: int = 0
    comments: Counter = field(default_factory=Counter)  # login -> comentarios
    participants: set[str] = field(default_factory=set)
    last_review: dict[str, str] = field(default_factory=dict)  # login -> estado

    @property
    def target(self) -> str:
        return f"{self.owner}/{self.name}" + (f"#{self.pr}" if self.pr else "")

    @property
    def commits(self) -> int:
        """Commits de la entrega: los del PR si existe, si no los de la rama principal."""
        return self.pr_commits if self.pr else self.branch_commits

    @property
    def total_comments(self) -> int:
        return sum(self.comments.values())

    @property
    def verdict(self) -> str:
        states = set(self.last_review.values())
        if "CHANGES_REQUESTED" in states:
            return "CHANGES_REQUESTED"
        if "APPROVED" in states:
            return "APPROVED"
        if states:
            return "COMMENTED"
        return ""

    def as_dict(self) -> dict:
        return {
            "repo": f"{self.owner}/{self.name}",
            "url": self.url,
            "pr": self.pr,
            "pr_title": self.pr_title,
            "pr_state": self.pr_state,
            "commits": self.commits,
            "pr_commits": self.pr_commits,
            "branch_commits": self.branch_commits,
            "reviews": self.reviews,
            "verdict": self.verdict,
            "total_comments": self.total_comments,
            "comments": dict(self.comments.most_common()),
            "participants": sorted(self.participants),
            "pushed_at": self.pushed_at,
            "archived": self.archived,
        }


def _login(o: dict | None) -> str | None:
    return (o or {}).get("login")


def _stats_from(owner: str, repo: dict) -> RepoStats:
    target = ((repo.get("defaultBranchRef") or {}).get("target")) or {}
    prs = repo["pullRequests"]["nodes"]
    st = RepoStats(
        owner=owner,
        name=repo["name"],
        url=repo["url"],
        archived=repo["isArchived"],
        pushed_at=repo.get("pushedAt"),
        branch_commits=(target.get("history") or {}).get("totalCount", 0),
        pr_count=repo["pullRequests"]["totalCount"],
    )
    pr = choose_pr(prs)
    if not pr:
        return st
    st.pr, st.pr_title, st.pr_state = pr["number"], pr["title"], pr["state"]
    st.pr_commits = pr["commits"]["totalCount"]

    if a := _login(pr.get("author")):
        st.participants.add(a)
    for c in pr["commits"]["nodes"]:
        au = c["commit"].get("author") or {}
        if who := _login(au.get("user")):
            st.participants.add(who)
    # Comentarios generales
    for c in pr["comments"]["nodes"]:
        if who := _login(c.get("author")):
            st.comments[who] += 1
    # Reviews: cuentan como comentario si tienen texto
    for r in pr["reviews"]["nodes"]:
        who = _login(r.get("author"))
        if not who:
            continue
        st.participants.add(who)
        if r["state"] != "PENDING":
            st.reviews += 1
            if r["state"] != "COMMENTED" or who not in st.last_review:
                st.last_review[who] = r["state"]
        if (r.get("body") or "").strip():
            st.comments[who] += 1
    # Comentarios en el código (incluye respuestas)
    for th in pr["reviewThreads"]["nodes"]:
        for c in th["comments"]["nodes"]:
            if who := _login(c.get("author")):
                st.comments[who] += 1
    st.participants |= set(st.comments)
    return st


SEARCH_REPOS_QUERY = """
query($q: String!, $after: String) {
  search(query: $q, type: REPOSITORY, first: 100, after: $after) {
    repositoryCount
    pageInfo { hasNextPage endCursor }
    nodes { ... on Repository { name isArchived owner { login } } }
  }
}
"""

SEARCH_LIMIT = 1000  # la búsqueda de GitHub no devuelve más resultados


def literal_hint(pattern: str | None) -> str | None:
    """Texto fijo más largo que toda coincidencia de la regex debe contener.

    Se usa para prefiltrar con la búsqueda de GitHub; ante cualquier duda
    (alternativas) devuelve None y se listan todos los repos.
    """
    if not pattern or "|" in pattern:
        return None
    p = re.sub(r"\\.", " ", pattern)  # escapes
    p = re.sub(r"\[[^\]]*\]", " ", p)  # clases
    while re.search(r"\([^()]*\)", p):  # grupos (pueden ser opcionales)
        p = re.sub(r"\([^()]*\)", " ", p)
    p = re.sub(r".(\?|\*|\{[^}]*\})", " ", p)  # caracteres opcionales/repetidos
    runs = re.findall(r"[A-Za-z0-9_-]{3,}", p)
    return max(runs, key=len) if runs else None


def _search_repo_names_live(owner: str, term: str, include_archived: bool) -> list[str] | None:
    """Busca por nombre. Devuelve None si hay demasiados resultados para la búsqueda."""
    q = f"org:{owner} {term} in:name fork:true"
    if include_archived is False:
        q += " archived:false"
    names: list[str] = []
    after = None
    while True:
        try:
            data = graphql(SEARCH_REPOS_QUERY, q=q, after=after)
        except GhError:
            return None
        page = data["search"]
        if page["repositoryCount"] >= SEARCH_LIMIT:
            return None
        names += [
            n["name"] for n in page["nodes"]
            if n and n["owner"]["login"].lower() == owner.lower() and term.lower() in n["name"].lower()
        ]
        if not page["pageInfo"]["hasNextPage"]:
            return sorted(set(names))
        after = page["pageInfo"]["endCursor"]


def _list_repo_names_live(owner: str, include_archived: bool) -> list[str]:
    names: list[str] = []
    after = None
    while True:
        data = graphql(LIST_REPOS_QUERY, login=owner, after=after)
        ro = data.get("repositoryOwner")
        if ro is None:
            raise GhError(f"No se encontró la organización/usuario {owner!r}")
        page = ro["repositories"]
        names += [n["name"] for n in page["nodes"] if include_archived or not n["isArchived"]]
        if not page["pageInfo"]["hasNextPage"]:
            return names
        after = page["pageInfo"]["endCursor"]


def search_repo_names(owner: str, term: str, include_archived: bool = False) -> list[str] | None:
    """Busca por nombre (con caché). None si hay demasiados resultados."""
    c = _cache.current()
    key = [owner.lower(), term.lower(), include_archived]
    cached = c.get("search", key, ttl=c.list_ttl)
    if cached is not None:
        return cached["names"]
    names = _search_repo_names_live(owner, term, include_archived)
    c.put("search", key, {"names": names})
    return names


def list_repo_names(owner: str, include_archived: bool = False) -> list[str]:
    """Todos los repositorios de la organización (con caché)."""
    c = _cache.current()
    key = [owner.lower(), include_archived]
    cached = c.get("repolist", key, ttl=c.list_ttl)
    if cached is not None:
        return cached
    names = _list_repo_names_live(owner, include_archived)
    c.put("repolist", key, names)
    return names


# Huella liviana de un repo: cambia con un push o con actividad en sus PRs.
REPO_FINGERPRINT_FRAGMENT = """
fragment RepoFp on Repository {
  pushedAt
  pullRequests(first: 5, orderBy: {field: CREATED_AT, direction: ASC}) {
    totalCount nodes { number updatedAt }
  }
}
"""


def _repo_fingerprint(repo: dict) -> list:
    prs = repo["pullRequests"]
    return [
        repo.get("pushedAt"),
        prs["totalCount"],
        [[p["number"], p.get("updatedAt")] for p in prs["nodes"]],
    ]


def _valid_names(names: list[str]) -> list[str]:
    return [n for n in names if re.fullmatch(r"[A-Za-z0-9._-]+", n)]


def _aliased(owner_var: str, names: list[str], fragment_name: str) -> str:
    return "\n".join(
        f'  r{j}: repository(owner: ${owner_var}, name: "{n}") {{ ...{fragment_name} }}'
        for j, n in enumerate(names)
    )


def _fetch_batch(owner: str, chunk: list[str]) -> dict[str, dict]:
    chunk = _valid_names(chunk)
    query = f"query($owner: String!) {{\n{_aliased('owner', chunk, 'RepoStats')}\n}}\n{REPO_FRAGMENT}"
    data = graphql(query, owner=owner)
    return {chunk[j]: data[f"r{j}"] for j in range(len(chunk)) if data.get(f"r{j}")}


def _fingerprint_batch(owner: str, chunk: list[str]) -> dict[str, list]:
    chunk = _valid_names(chunk)
    query = (
        f"query($owner: String!) {{\n{_aliased('owner', chunk, 'RepoFp')}\n}}\n"
        f"{REPO_FINGERPRINT_FRAGMENT}"
    )
    data = graphql(query, owner=owner)
    return {chunk[j]: _repo_fingerprint(data[f"r{j}"]) for j in range(len(chunk)) if data.get(f"r{j}")}


def fetch_stats(
    owner: str,
    names: list[str],
    batch: int = 10,
    check_batch: int = 50,
    workers: int = 4,
    progress=None,
) -> list[RepoStats]:
    """Métricas de cada repo. Usa la caché por repositorio:

    - entrada fresca: se usa tal cual;
    - entrada vencida: se revalida con una consulta liviana (50 repos por
      consulta) y solo se descargan de nuevo los que cambiaron;
    - sin entrada: se descarga (10 repos por consulta).
    """
    from concurrent.futures import ThreadPoolExecutor

    c = _cache.current()
    key = lambda n: [owner.lower(), n.lower()]  # noqa: E731
    raw: dict[str, dict] = {}
    stale: dict[str, _cache.Entry] = {}
    missing: list[str] = []
    for n in names:
        e = c.read("stats", key(n))
        if c.fresh(e):
            raw[n] = e.data
            c.hits += 1
        elif e is not None and c.can_revalidate:
            stale[n] = e
        else:
            missing.append(n)

    if c.offline and missing:
        raise _cache.CacheMiss(
            f"{len(missing)} repositorios no están en la caché (modo offline): "
            + ", ".join(missing[:5])
            + ("…" if len(missing) > 5 else "")
        )

    def chunks(seq, size):
        return [seq[i : i + size] for i in range(0, len(seq), size)]

    with ThreadPoolExecutor(max_workers=workers) as ex:
        if stale:
            stale_names = list(stale)
            for fps in ex.map(lambda ch: _fingerprint_batch(owner, ch), chunks(stale_names, check_batch)):
                for n, fp in fps.items():
                    if fp == stale[n].fingerprint:
                        c.touch("stats", key(n), stale[n])
                        raw[n] = stale[n].data
            missing += [n for n in stale_names if n not in raw]

        done = len(names) - len(missing)
        if progress and missing:
            progress(done, len(names))
        for got in ex.map(lambda ch: _fetch_batch(owner, ch), chunks(missing, batch)):
            for n, repo in got.items():
                c.put("stats", key(n), repo, fingerprint=_repo_fingerprint(repo))
                raw[n] = repo
            done += batch
            if progress:
                progress(min(done, len(names)), len(names))

    return [_stats_from(owner, raw[n]) for n in names if n in raw]


# --------------------------------------------------------------- filtros


@dataclass
class CountFilter:
    """Filtro de comentarios: `N` (total) o `usuario=N`."""

    user: str | None
    value: int

    @classmethod
    def parse(cls, spec: str) -> "CountFilter":
        if "=" in spec:
            u, v = spec.split("=", 1)
            return cls(u.strip().lstrip("@"), int(v))
        return cls(None, int(spec))

    def count(self, st: RepoStats) -> int:
        return st.total_comments if self.user is None else st.comments.get(self.user, 0)


@dataclass
class Filters:
    match: str | None = None
    min_commits: int | None = None
    max_commits: int | None = None
    with_users: list[str] = field(default_factory=list)
    without_users: list[str] = field(default_factory=list)
    min_comments: list[CountFilter] = field(default_factory=list)
    max_comments: list[CountFilter] = field(default_factory=list)
    with_pr: bool | None = None
    verdict: list[str] = field(default_factory=list)

    def name_ok(self, name: str) -> bool:
        return self.match is None or re.search(self.match, name) is not None

    def ok(self, st: RepoStats) -> bool:
        if self.with_pr is True and st.pr is None:
            return False
        if self.with_pr is False and st.pr is not None:
            return False
        if self.min_commits is not None and st.commits < self.min_commits:
            return False
        if self.max_commits is not None and st.commits > self.max_commits:
            return False
        if any(u not in st.participants for u in self.with_users):
            return False
        if any(u in st.participants for u in self.without_users):
            return False
        if any(f.count(st) < f.value for f in self.min_comments):
            return False
        if any(f.count(st) > f.value for f in self.max_comments):
            return False
        if self.verdict and (st.verdict or "NONE") not in self.verdict:
            return False
        return True
