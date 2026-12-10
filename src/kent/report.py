"""Construye el documento Typst (contenido) a partir de los datos de un PR."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, tzinfo

from .diffhunk import context_window, lang_for
from .images import ImageStore, RepoRef
from .markdown import MdContext, md_to_typst
from .typst_syntax import Markup, call, escape_markup

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


@dataclass
class Options:
    context: int = 4  # líneas previas al código comentado (-1 = hunk completo)
    commits: bool = True
    events: bool = True
    description: bool = True
    summary: bool = True
    tz: tzinfo | None = None


def fmt_date(iso: str | None, tz: tzinfo | None) -> str:
    if not iso:
        return ""
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz)
    return f"{dt.day} {MESES[dt.month - 1]} {dt.year}, {dt:%H:%M}"


def _login(obj: dict | None) -> str:
    return ((obj or {}).get("login")) or "ghost"


def _md(text: str | None, lang: str | None = None, ctx: MdContext | None = None) -> Markup:
    return Markup(md_to_typst(text, lang, ctx))


class ReportBuilder:
    def __init__(
        self,
        pr: dict,
        opts: Options,
        code_index: dict[str, tuple[int, int]] | None = None,
        images: ImageStore | None = None,
    ):
        """`code_index`: archivos incluidos en la sección de código
        (ruta → (índice, cantidad de líneas)), para enlazar hilos y código."""
        self.pr = pr
        self.opts = opts
        self.out: list[str] = []
        self.code_index = code_index or {}
        repo = pr["repository"]["nameWithOwner"]
        owner, name = repo.split("/", 1)
        self.md_ctx = MdContext(
            repo=repo,
            images=images,
            image_repo=RepoRef(owner, name, pr.get("headRefOid")),
        )
        self.thread_count = 0
        # ruta → {línea → [número de hilo]}: líneas a marcar en el código completo.
        self.code_marks: dict[str, dict[int, list[int]]] = {}

    def d(self, iso: str | None) -> str:
        return fmt_date(iso, self.opts.tz)

    # ------------------------------------------------------------------
    def build(self) -> str:
        pr = self.pr
        threads_by_review: dict[str, list[dict]] = {}
        orphan_threads: list[dict] = []
        review_ids = {
            it["id"] for it in pr["timeline"] if it["__typename"] == "PullRequestReview"
        }
        for th in pr["threads"]:
            comments = th["comments"]["nodes"]
            rid = ((comments[0].get("pullRequestReview") or {}).get("id")) if comments else None
            if rid in review_ids:
                threads_by_review.setdefault(rid, []).append(th)
            else:
                orphan_threads.append(th)

        # Comentarios que ya se muestran dentro de un hilo (para ocultar
        # reviews vacías que solo contienen respuestas).
        review_has_root: set[str] = set(threads_by_review)

        self.out.append(
            call(
                "kent-pr-header",
                number=pr["number"],
                title=pr["title"],
                url=pr["url"],
                repo=pr["repository"]["nameWithOwner"],
                repo_url=pr["repository"]["url"],
                state=("DRAFT" if pr.get("isDraft") and pr["state"] == "OPEN" else pr["state"]),
                author=_login(pr.get("author")),
                base=pr["baseRefName"],
                head=pr["headRefName"],
                created=self.d(pr["createdAt"]),
                commits=pr["commits"]["totalCount"],
                files=pr["changedFiles"],
                additions=pr["additions"],
                deletions=pr["deletions"],
            )
        )
        if self.opts.summary:
            self.out.append(self.summary())

        if self.opts.description and (pr.get("body") or "").strip():
            self.out.append(
                call(
                    "kent-comment",
                    author=_login(pr.get("author")),
                    date=self.d(pr["createdAt"]),
                    url=pr["url"],
                    action="abrió el pull request",
                    body=_md(pr["body"], ctx=self.md_ctx),
                )
            )

        pending_commits: list[dict] = []

        def flush_commits():
            if pending_commits and self.opts.commits:
                self.out.append(self.commits(pending_commits))
            pending_commits.clear()

        for it in pr["timeline"]:
            kind = it["__typename"]
            if kind == "PullRequestCommit":
                pending_commits.append(it)
                continue
            flush_commits()
            if kind == "IssueComment":
                self.out.append(
                    call(
                        "kent-comment",
                        author=_login(it.get("author")),
                        date=self.d(it["createdAt"]),
                        url=it["url"],
                        action="comentó",
                        body=_md(it["body"], ctx=self.md_ctx),
                    )
                )
            elif kind == "PullRequestReview":
                threads = threads_by_review.get(it["id"], [])
                if not (it.get("body") or "").strip() and it["id"] not in review_has_root \
                        and it["state"] in ("COMMENTED", "PENDING"):
                    continue  # solo respuestas a hilos ya mostrados
                self.out.append(self.review(it, threads))
            elif self.opts.events:
                ev = self.event(it)
                if ev:
                    self.out.append(ev)
        flush_commits()

        if orphan_threads:
            self.out.append(
                call(
                    "kent-review",
                    author="",
                    state="ORPHAN",
                    date="",
                    url=None,
                    body=Markup(""),
                    threads=[Markup(self.thread(t)) for t in orphan_threads],
                )
            )
        return "\n\n".join(self.out) + "\n"

    # ------------------------------------------------------------------
    def summary(self) -> str:
        pr = self.pr
        last: dict[str, dict] = {}
        for it in pr["timeline"]:
            if it["__typename"] == "PullRequestReview" and it["state"] != "PENDING":
                who = _login(it.get("author"))
                if it["state"] == "COMMENTED" and who in last:
                    continue  # GitHub mantiene el último veredicto
                last[who] = it
        reviewers = [
            {"login": who, "state": r["state"], "date": self.d(r.get("submittedAt"))}
            for who, r in last.items()
        ]
        threads = pr["threads"]
        return call(
            "kent-summary",
            reviewers=reviewers,
            threads=len(threads),
            resolved=sum(1 for t in threads if t["isResolved"]),
            outdated=sum(1 for t in threads if t["isOutdated"]),
            comments=sum(len(t["comments"]["nodes"]) for t in threads)
            + sum(1 for it in pr["timeline"] if it["__typename"] == "IssueComment"),
        )

    def commits(self, items: list[dict]) -> str:
        rows = []
        for it in items:
            c = it["commit"]
            author = c.get("author") or {}
            rows.append(
                {
                    "sha": c["abbreviatedOid"],
                    "headline": c["messageHeadline"],
                    "body": c.get("messageBody") or "",
                    "author": ((author.get("user") or {}).get("login")) or author.get("name") or "",
                    "date": self.d(c.get("committedDate")),
                    "url": it.get("url"),
                    "additions": c.get("additions", 0),
                    "deletions": c.get("deletions", 0),
                }
            )
        return call("kent-commits", rows)

    def review(self, it: dict, threads: list[dict]) -> str:
        return call(
            "kent-review",
            author=_login(it.get("author")),
            state=it["state"],
            date=self.d(it.get("submittedAt") or it.get("createdAt")),
            url=it.get("url"),
            body=_md(it.get("body"), ctx=self.md_ctx),
            threads=[Markup(self.thread(t)) for t in threads],
        )

    def thread(self, th: dict) -> str:
        comments = th["comments"]["nodes"]
        first = comments[0] if comments else {}
        path = th["path"]
        lang = lang_for(path)
        lines_out = []
        hl = (0, -1)
        line_label = ""
        self.thread_count += 1
        number = self.thread_count
        code_ref = self._link_code(th, number)
        if th.get("subjectType") == "FILE":
            line_label = "comentario sobre el archivo"
        elif first.get("diffHunk"):
            # El hunk corresponde al commit original: usamos los números originales.
            line = th.get("originalLine") or th.get("line")
            start = th.get("originalStartLine") or th.get("startLine")
            window, s, e = context_window(
                first["diffHunk"], line, start, th.get("diffSide"), self.opts.context
            )
            hl = (s, e)
            lines_out = [
                {"kind": ln.kind, "old": ln.old, "new": ln.new, "text": ln.text} for ln in window
            ]
            if start and line and start != line:
                line_label = f"líneas {start} a {line}"
            elif line:
                line_label = f"línea {line}"
        return call(
            "kent-thread",
            number=number,
            code_ref=code_ref,
            path=path,
            lang=lang,
            lines=lines_out,
            hl_start=hl[0],
            hl_end=hl[1],
            line_label=line_label,
            outdated=th["isOutdated"],
            resolved=th["isResolved"],
            resolved_by=_login(th.get("resolvedBy")) if th.get("resolvedBy") else None,
            commit=(first.get("originalCommit") or {}).get("abbreviatedOid"),
            comments=[
                {
                    "author": _login(c.get("author")),
                    "date": self.d(c.get("createdAt")),
                    "url": c.get("url"),
                    "body": _md(c.get("body"), lang, self.md_ctx),
                }
                for c in comments
            ],
        ) + f"<kent-t{number}>"

    def _link_code(self, th: dict, number: int) -> str | None:
        """Registra las líneas del hilo en el código completo y devuelve el
        ancla de la primera, si el hilo se puede ubicar en el código actual."""
        info = self.code_index.get(th["path"])
        line = th.get("line")  # None si el comentario quedó desactualizado
        if (
            info is None
            or line is None
            or th.get("isOutdated")
            or th.get("subjectType") == "FILE"
            or (th.get("diffSide") or "RIGHT") != "RIGHT"
        ):
            return None
        idx, nlines = info
        start = th.get("startLine") or line
        if not (1 <= start <= line <= nlines):
            return None
        marks = self.code_marks.setdefault(th["path"], {})
        for ln in range(start, line + 1):
            marks.setdefault(ln, []).append(number)
        return f"kent-c-{idx}-{start}"

    def event(self, it: dict) -> str | None:
        kind = it["__typename"]
        actor = _login(it.get("actor"))
        date = self.d(it.get("createdAt"))
        if kind == "MergedEvent":
            sha = (it.get("commit") or {}).get("abbreviatedOid", "")
            text = f"fusionó el commit {sha} en {it.get('mergeRefName', '')}"
            icon = "merged"
        elif kind == "ClosedEvent":
            text, icon = "cerró este pull request", "closed"
        elif kind == "ReopenedEvent":
            text, icon = "reabrió este pull request", "reopened"
        elif kind == "HeadRefForcePushedEvent":
            b = (it.get("beforeCommit") or {}).get("abbreviatedOid", "?")
            a = (it.get("afterCommit") or {}).get("abbreviatedOid", "?")
            text, icon = f"hizo force-push de {b} a {a}", "push"
        elif kind == "ReadyForReviewEvent":
            text, icon = "marcó el pull request como listo para revisión", "event"
        elif kind == "ReviewRequestedEvent":
            rr = it.get("requestedReviewer") or {}
            who = rr.get("login") or rr.get("name") or "?"
            text, icon = f"solicitó revisión a {who}", "event"
        else:
            return None
        return call(
            "kent-event", actor=actor, icon=icon, date=date, body=Markup(escape_markup(text))
        )
