import os
from collections.abc import Callable
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.health import REQUIRED_REVISION
from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.db.imap import RealImapSync
from app.imap.client import ImapError, Mailbox, connect, read_pages
from app.imap.terminal import arguments, credentials
from app.inbox.classifier import Output, Proposal
from app.inbox.ingest import RevisionConflict, ingest
from app.inbox.source import Source
from app.services.task_register import begin_write


class HeaderReview:
    label = "headers-local"

    def available(self) -> bool:
        return True

    def classify(self, source: Source, zone: ZoneInfo) -> str:
        return Output(
            schema_version=1,
            classification="uncertain",
            proposals=[
                Proposal(
                    action_kind="request_clarification",
                    title=source.subject,
                    confidence="low",
                    evidence="È disponibile soltanto l’oggetto dell’email.",
                    requires_review=True,
                )
            ],
        ).model_dump_json()


def identity(host: str, port: int, username: str) -> str:
    value = f"{host.casefold().rstrip('.')}\0{port}\0{username}"
    return "imap-real:" + sha256(value.encode()).hexdigest()


@contextmanager
def account_lock(path: Path, key: str):
    lock = path.resolve().with_name(f".{path.name}.{key.split(':')[1]}.lock")
    fd = os.open(lock, os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    try:
        flock(fd, LOCK_EX | LOCK_NB)
        yield
    finally:
        os.close(fd)


def import_mail(
    db: Session,
    key: str,
    open_mailbox: Callable[[], AbstractContextManager[Mailbox]],
    zone: ZoneInfo,
    now: datetime,
) -> tuple[int, int, int]:
    begin_write(db)
    row = db.get(RealImapSync, key)
    if row is None:
        row = RealImapSync(account_key=key)
        db.add(row)
    row.last_attempt = now.astimezone(UTC).isoformat()
    row.state = "running"
    row.scanned = row.imported = row.proposals = 0
    db.commit()

    provider = HeaderReview()
    try:
        validity, cursor = row.validity, row.last_uid
        db.rollback()
        with open_mailbox() as mailbox:
            for page in read_pages(mailbox, validity, cursor, now):
                begin_write(db)
                row = db.get(RealImapSync, key)
                for source in page.sources:
                    source = replace(
                        source,
                        account_key=key,
                        reference=f"IMAP aziendale · {source.reference}",
                        related_reference=f"{key}/{source.external_key}",
                        text="",
                    )
                    kind, added = ingest(db, source, provider, zone, atomic=True)
                    row.imported += kind != "replay"
                    row.proposals += added
                row.scanned += page.scanned
                row.validity, row.last_uid = page.validity, page.uid
                db.commit()
        begin_write(db)
        row = db.get(RealImapSync, key)
        row.state = "ok"
        row.last_success = datetime.now(UTC).isoformat()
        result = row.scanned, row.imported, row.proposals
        db.commit()
        return result
    except (ImapError, RevisionConflict, SQLAlchemyError, KeyboardInterrupt):
        db.rollback()
        begin_write(db)
        row = db.get(RealImapSync, key)
        row.state = "error"
        db.commit()
        raise


def main() -> int:
    args = arguments("Importazione di oggetti IMAP in SQLite. Nessun tetto totale.")
    settings = Settings()
    if not settings.database_path.is_file():
        print("Prepara il database locale con alembic upgrade head.")
        return 1
    engine = create_sqlite_engine(settings.database_path)
    try:
        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
        if revision != REQUIRED_REVISION:
            print("Aggiorna il database locale con alembic upgrade head.")
            return 1
        login = credentials("IMPORTA")
        if login is None:
            return 1

        key = identity(args.host, args.port, login[0])
        with account_lock(settings.database_path, key), Session(engine) as db:
            scanned, imported, proposals = import_mail(
                db,
                key,
                lambda: connect(args.host, args.port, *login),
                ZoneInfo(settings.timezone),
                datetime.now(UTC),
            )
        print(
            f"Esaminate {scanned} intestazioni · {imported} nuove fonti"
            f" · {proposals} proposte."
        )
    except BlockingIOError:
        print("Importazione già in corso per questa casella.")
        return 1
    except (ImapError, RevisionConflict, SQLAlchemyError, OSError, KeyboardInterrupt):
        print(
            "Importazione interrotta. "
            "Il prossimo tentativo riparte dall’ultimo blocco salvato."
        )
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
