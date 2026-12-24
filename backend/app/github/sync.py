from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.github import GithubSync
from app.db.inbox import SourceItem, SourceRevision
from app.github.adapter import GithubError, Scope, entries, native_issue_url
from app.github.fake import FakeReader
from app.imap.import_real import account_lock
from app.inbox.classifier import Output, Proposal
from app.inbox.ingest import digest, ingest
from app.inbox.source import Source, normalize
from app.services.task_register import begin_write


class GithubReview:
    label = "github-local"

    def available(self) -> bool:
        return True

    def classify(self, source, zone) -> str:
        closed = source.text.startswith("Stato GitHub: closed\n")
        return Output(
            schema_version=1,
            classification="update" if closed else "action_required",
            proposals=[
                Proposal(
                    title=source.subject,
                    action_kind="update_task" if closed else "create_task",
                    confidence="medium" if closed else "low",
                    evidence=(
                        "GitHub segnala una chiusura. Verifica l’attività associata."
                        if closed
                        else "Verifica la richiesta nella fonte GitHub."
                    ),
                    requires_review=True,
                )
            ],
        ).model_dump_json()


def view(row: GithubSync) -> dict:
    return {
        "mode": row.mode,
        "repository": row.repository,
        "criterion": row.criterion,
        "last_attempt": row.last_attempt,
        "last_success": row.cursor,
        "retry_at": row.retry_at,
        "error": row.error,
        "scanned": row.scanned,
        "proposals": row.proposals,
    }


def latest(db, source):
    return db.scalar(
        select(SourceRevision)
        .join(SourceItem)
        .where(
            SourceItem.kind == "github",
            SourceItem.account_key == source.account_key,
            SourceItem.external_key == source.external_key,
        )
        .order_by(SourceRevision.revision.desc())
        .limit(1)
    )


def sync_repository(
    engine,
    zone,
    scope: Scope,
    *,
    now=None,
    reader=None,
    scenario="normal",
):
    now = (now or datetime.now(UTC)).astimezone(UTC)
    mode = "mock" if reader is None else "real"
    repo = scope.repository.casefold()
    key = digest((mode, repo, scope.criterion, scope.login.casefold()))
    # Keep one worker per repository, including scans with different criteria.
    lock_key = "github:" + digest((mode, repo))
    database = Path(engine.url.database)
    try:
        with account_lock(database, lock_key), Session(engine) as db:
            begin_write(db)
            row = db.get(GithubSync, key)
            if row is None:
                row = GithubSync(
                    key=key, mode=mode, repository=repo, criterion=scope.criterion
                )
                row.last_attempt = now.isoformat()
                db.add(row)
            retry_at = db.scalar(
                select(func.max(GithubSync.retry_at)).where(
                    GithubSync.mode == mode,
                    GithubSync.repository == repo,
                )
            )
            if retry_at and now < datetime.fromisoformat(retry_at):
                raise GithubError("github_backoff", datetime.fromisoformat(retry_at))
            row.last_attempt = now.isoformat()
            row.scanned = row.proposals = 0
            if mode == "mock":
                seed, closed = db.execute(
                    select(
                        func.min(GithubSync.demo_seed),
                        func.max(GithubSync.demo_closed),
                    ).where(GithubSync.mode == mode, GithubSync.repository == repo)
                ).one()
                row.demo_seed = seed or now.isoformat()
                row.demo_closed = closed or (
                    now.isoformat() if scenario == "closed" else None
                )
                reader = FakeReader(
                    datetime.fromisoformat(row.demo_seed),
                    datetime.fromisoformat(row.demo_closed)
                    if row.demo_closed
                    else None,
                    scenario,
                )
            since = now - timedelta(days=7)
            if row.cursor:
                since = max(
                    since, datetime.fromisoformat(row.cursor) - timedelta(minutes=5)
                )
            db.commit()
            try:
                for entry in entries(reader, scope, since, now):
                    issue = entry.issue
                    link = native_issue_url(scope, issue)
                    category = "pull" if issue.pull_request is not None else "issues"
                    source = normalize(
                        Source(
                            kind="github",
                            external_key=f"{repo}/{category}/{issue.number}",
                            account_key="github-" + mode,
                            revision=1,
                            subject=(
                                f"Valutare chiusura · {issue.title}"
                                if issue.state == "closed"
                                else issue.title
                            ),
                            text=(
                                f"Stato GitHub: {issue.state}\n"
                                f"{entry.discussion}\n{(issue.body or '')[:720]}"
                            ),
                            received=entry.updated,
                            reference=link
                            if mode == "real"
                            else f"GitHub sintetico · {repo}#{issue.number}",
                            related_reference=f"github:{repo}#{issue.number}",
                        )
                    )
                    begin_write(db)
                    row = db.get(GithubSync, key)
                    row.scanned += 1
                    previous = latest(db, source)
                    if previous is None or (
                        source.received.isoformat() >= previous.source_date
                        and previous.content_hash
                        != digest(
                            (source.subject, source.text, source.received.isoformat())
                        )
                    ):
                        if previous is not None:
                            source = replace(source, revision=previous.revision + 1)
                        _, proposals = ingest(
                            db, source, GithubReview(), zone, atomic=True
                        )
                        row.proposals += proposals
                    db.commit()
            except GithubError as error:
                db.rollback()
                begin_write(db)
                row = db.get(GithubSync, key)
                row.error = error.code
                row.retry_at = error.retry_at.isoformat() if error.retry_at else None
                db.commit()
                raise
            begin_write(db)
            row = db.get(GithubSync, key)
            row.cursor = now.isoformat()
            row.error = row.retry_at = None
            result = view(row)
            db.commit()
            return result
    except BlockingIOError as error:
        raise GithubError("github_busy") from error
