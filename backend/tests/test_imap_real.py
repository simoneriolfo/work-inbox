from contextlib import nullcontext
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.imap import real_status
from app.db.engine import create_sqlite_engine
from app.db.imap import ImapSync, RealImapSync
from app.db.inbox import InboxProposal, SourceItem, SourceRevision
from app.db.models import Task
from app.imap.client import ImapError
from app.imap.fake import FakeMailbox, FakeMessage
from app.imap.import_real import account_lock, identity, import_mail


def test_import_without_total_cap_resumes_automatically(settings, migrated_database):
    now = datetime(2026, 12, 24, 10, tzinfo=UTC)
    messages = {
        uid: FakeMessage(f"Soggetto fittizio {uid}", now, ("\\Flagged",))
        for uid in range(1, 237)
    }
    messages[2].received -= timedelta(days=8)
    messages[205].received += timedelta(days=1)
    original = deepcopy(messages)
    mailbox = FakeMailbox(messages, fail_uid=114)
    account = identity("synthetic.invalid", 993, "test@example.invalid")
    engine = create_sqlite_engine(settings.database_path)
    zone = ZoneInfo("Europe/Rome")

    def launch(db):
        return import_mail(db, account, lambda: nullcontext(mailbox), zone, now)

    try:
        with Session(engine) as db:
            with pytest.raises(ImapError):
                launch(db)
            assert real_status(db)["state"] == "error"
            assert db.get(RealImapSync, account).last_uid == 100
            assert db.scalar(select(func.count()).select_from(InboxProposal)) == 99

        mailbox.fail_uid = None
        with Session(engine) as db:
            assert launch(db) == (136, 135, 135)
            assert launch(db) == (0, 0, 0)
            assert db.get(RealImapSync, account).last_uid == 236
            assert db.get(ImapSync, 1) is None
            assert db.scalar(select(func.count()).select_from(Task)) == 0
            assert db.scalar(select(func.count()).select_from(SourceRevision)) == 234
            row = db.scalars(select(InboxProposal).order_by(InboxProposal.id)).first()
            assert row.payload["action_kind"] == "request_clarification"
            assert row.payload["due_at"] is None
            assert row.revision.excerpt == ""
            assert row.revision.subject == "Soggetto fittizio 1"
            item = db.scalars(select(SourceItem).order_by(SourceItem.id)).first()
            assert "example.invalid" not in item.account_key
            assert not any("test@" in str(value) for value in real_status(db).values())
        assert mailbox.messages == original
    finally:
        engine.dispose()


def test_second_import_cannot_lock_same_account(tmp_path):
    key = identity("example.invalid", 993, "test")
    path = tmp_path / "synthetic.sqlite3"
    with account_lock(path, key):
        with pytest.raises(BlockingIOError), account_lock(path, key):
            pytest.fail("Il secondo import ha ottenuto il blocco")
