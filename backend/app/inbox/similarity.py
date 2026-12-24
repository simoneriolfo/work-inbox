import re
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.inbox import InboxProposal, SourceRevision, TaskSource
from app.db.models import Task
from app.inbox.source import github_keys

ALIASES = {
    "verificare": "verifica",
    "controllare": "verifica",
    "controllo": "verifica",
    "cartografia": "mappa",
    "cartografica": "mappa",
    "campione": "prova",
    "esempio": "prova",
    "sintetico": "prova",
}
STOP_WORDS = {
    "il",
    "la",
    "lo",
    "gli",
    "le",
    "del",
    "della",
    "di",
    "da",
    "in",
    "per",
    "un",
    "una",
}


def terms(value: str) -> set[str]:
    return {
        ALIASES.get(token, token)
        for token in re.findall(r"[^\W_]+", value.casefold())
        if len(token) > 2 and token not in STOP_WORDS
    }


def suggestions(db: Session, page: list[InboxProposal]) -> dict[int, list[dict]]:
    pending = [row for row in page if row.status == "pending"]
    if not pending:
        return {}

    refs_by_task = defaultdict(set)
    for link in db.scalars(
        select(TaskSource).options(
            joinedload(TaskSource.item), joinedload(TaskSource.revision)
        )
    ):
        if link.item.kind == "email":
            refs_by_task[link.task_id].update(github_keys(link.revision.subject))
        refs_by_task[link.task_id].add(
            link.item.related_reference or link.item.reference
        )
    tasks = db.execute(
        select(Task.id, Task.title).where(Task.deleted_at.is_(None))
    ).all()
    peers = list(
        db.scalars(
            select(InboxProposal)
            .options(joinedload(InboxProposal.revision).joinedload(SourceRevision.item))
            .where(InboxProposal.status == "pending")
        )
    )
    candidates = [
        ("task", task_id, title, refs_by_task[task_id], None, terms(title))
        for task_id, title in tasks
    ] + [
        (
            "proposal",
            peer.id,
            peer.payload["title"],
            {peer.revision.item.related_reference or peer.revision.item.reference}
            | (
                github_keys(peer.revision.subject)
                if peer.revision.item.kind == "email"
                else set()
            ),
            peer.revision.source_item_id,
            terms(peer.payload["title"]),
        )
        for peer in peers
        if peer.payload["action_kind"] != "request_clarification"
    ]

    result = {}
    for row in pending:
        keys = {row.revision.item.related_reference or row.revision.item.reference}
        if row.revision.item.kind == "email":
            keys.update(github_keys(row.revision.subject))
        source_id = row.revision.source_item_id
        words = terms(row.payload["title"])
        found = []
        for kind, row_id, title, references, candidate_source, tokens in candidates:
            if source_id == candidate_source:
                continue
            overlap = words & tokens
            score = len(overlap) / max(1, len(words | tokens))
            exact = bool(keys & references)
            if exact or (score >= 0.5 and len(overlap) >= 2):
                found.append((exact, score, kind, row_id, title))
        found.sort(key=lambda hit: (not hit[0], -hit[1], hit[2], hit[3]))
        result[row.id] = [
            {
                "kind": kind,
                "id": row_id,
                "title": title,
                "match": "reference" if exact else "similar",
            }
            for exact, _, kind, row_id, title in found[:5]
        ]
    return result
