from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.imap import ImapSync
from app.imap.client import FETCH_FIELDS, ImapError, connect, read_page
from app.imap.fake import FakeMailbox, FakeMessage
from app.main import create_app

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
HEADERS = {"X-Work-Inbox": "1", "Origin": "http://127.0.0.1:4200"}


def test_readonly_scope_window_and_resume():
    mailbox = FakeMailbox(
        {
            3: FakeMessage("Vecchio", NOW - timedelta(days=8)),
            9: FakeMessage("Richiesta: Verifica fittizia", NOW, ("\\Flagged",)),
            12: FakeMessage("Secondo", NOW, ("\\Seen",)),
        }
    )
    original = deepcopy(mailbox.messages)
    first = read_page(mailbox, None, 0, NOW, limit=2)
    assert (first.validity, first.uid, first.scanned, first.more) == (170, 9, 2, True)
    assert len(first.sources) == 1
    assert first.sources[0].text == "Richiesta: Verifica fittizia"
    second = read_page(mailbox, first.validity, first.uid, NOW)
    assert second.uid == 12 and len(second.sources) == 1
    assert read_page(mailbox, second.validity, second.uid, NOW).sources == []
    mailbox.validity = 171
    reset = read_page(mailbox, second.validity, second.uid, NOW)
    assert reset.sources[0].external_key == "INBOX:171:9"
    assert mailbox.messages == original
    assert all(
        cmd == ("EXAMINE", "INBOX")
        or (cmd[:2] == ("UID", "SEARCH") and "SINCE" in cmd)
        or (cmd[:2] == ("UID", "FETCH") and cmd[-1] == FETCH_FIELDS)
        for cmd in mailbox.commands
    )
    assert any(
        cmd[:2] == ("UID", "FETCH") and "BODY.PEEK" in cmd[-1]
        for cmd in mailbox.commands
    )


def test_limit_and_invalid_uidvalidity():
    mailbox = FakeMailbox({uid: FakeMessage("Soggetto", NOW) for uid in range(1, 105)})
    page = read_page(mailbox, None, 0, NOW)
    assert (page.uid, len(page.sources), page.more) == (100, 100, True)
    with pytest.raises(ValueError):
        read_page(mailbox, None, 0, NOW, 101)
    mailbox.validity = 0
    with pytest.raises(ImapError):
        read_page(mailbox, None, 0, NOW)


def test_tls_context_and_logout(monkeypatch):
    from ssl import CERT_REQUIRED

    calls = []

    class Stub:
        def __init__(self, _host, _port, *, ssl_context, timeout):
            assert ssl_context.verify_mode == CERT_REQUIRED
            assert ssl_context.check_hostname
            assert timeout == 8

        def login(self, _user, _password):
            calls.append("LOGIN")

        def logout(self):
            calls.append("LOGOUT")

    monkeypatch.setattr("app.imap.client.BoundedSSL", Stub)
    with connect("synthetic.invalid", 993, "fittizio", "password-fittizia"):
        pass
    assert calls == ["LOGIN", "LOGOUT"]


@pytest.mark.anyio
async def test_sync_disabled_failure_backoff_resume_and_validity(
    settings, migrated_database, monkeypatch
):
    app = create_app(settings)
    current = datetime.now(UTC)
    fake = FakeMailbox(
        {
            4: FakeMessage("Richiesta: Verificare un dato sintetico", current),
            8: FakeMessage("Richiesta: Preparare il grafico fittizio", current),
        },
        fail_uid=8,
    )
    original = deepcopy(fake.messages)
    app.state.imap_simulator = lambda _: fake
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:4200",
            headers=HEADERS,
        ) as client,
    ):
        status = "/api/sources/imap"
        sync = status + "/sync"
        assert not (await client.get(status)).json()["enabled"]
        assert (await client.post(sync, json={})).status_code == 409
        assert fake.commands == []
        assert (await client.patch(status, json={"enabled": True})).status_code == 200
        assert (await client.post(sync, json={})).status_code == 503
        failed = (await client.get(status)).json()
        assert failed["retry_at"] and failed["last_success"] is None
        assert (await client.post(sync, json={})).status_code == 429
        assert (await client.get("/api/inbox")).json()["total"] == 0
        with Session(app.state.engine) as db:
            assert db.get(ImapSync, 1).last_uid == 0
            db.execute(update(ImapSync).values(retry_at=None))
            db.commit()
        fake.fail_uid = None
        from app.api import imap as route
        from app.inbox.ingest import RevisionConflict

        actual_ingest = route.ingest

        def fail_second(db, source, provider, zone, **kwargs):
            if source.external_key.endswith(":8"):
                raise RevisionConflict
            return actual_ingest(db, source, provider, zone, **kwargs)

        with monkeypatch.context() as override:
            override.setattr(route, "ingest", fail_second)
            assert (await client.post(sync, json={})).status_code == 503
        assert (await client.get("/api/inbox")).json()["total"] == 0
        with Session(app.state.engine) as db:
            assert db.get(ImapSync, 1).last_uid == 0
            db.execute(update(ImapSync).values(retry_at=None))
            db.commit()
        success = (await client.post(sync, json={})).json()
        assert (
            success["imported"] == success["proposals"] == 2 and success["last_success"]
        )
        assert (await client.post(sync, json={})).json()["imported"] == 0
        assert (await client.get("/api/inbox")).json()["total"] == 2
        with Session(app.state.engine) as db:
            row = db.get(ImapSync, 1)
            assert (row.validity, row.last_uid) == (170, 8)
        fake.validity += 1
        assert (await client.post(sync, json={})).json()["imported"] == 2
        assert fake.messages == original
        assert (await client.get("/api/tasks")).json()["total"] == 0


def test_stdlib_wire_commands_do_not_change_flags():
    import imaplib
    import socket
    from threading import Thread

    left, right = socket.socketpair()
    left.settimeout(4)
    right.settimeout(4)
    transcript = []
    flags = {2: ("\\Flagged",)}
    before = deepcopy(flags)

    class WireClient(imaplib.IMAP4):
        def open(self, host, port, timeout=None):
            self.sock = left
            self.file = left.makefile("rb")

    def serve():
        with right, right.makefile("rb") as stream:
            right.sendall(b"* OK Synthetic IMAP server\r\n")
            for line in stream:
                tag, command = line.rstrip().split(b" ", 1)
                transcript.append(command)
                if command == b"CAPABILITY":
                    right.sendall(b"* CAPABILITY IMAP4rev1\r\n")
                elif command == b"EXAMINE INBOX":
                    right.sendall(b"* 1 EXISTS\r\n* OK [UIDVALIDITY 30] Stable\r\n")
                elif command.startswith(b"UID SEARCH UID"):
                    right.sendall(b"* SEARCH 2\r\n")
                elif command == f"UID FETCH 2 {FETCH_FIELDS}".encode():
                    data = b"Subject: Richiesta: Controllo sintetico\r\n\r\n"
                    head = (
                        b'* 1 FETCH (UID 2 INTERNALDATE "24-Dec-2026 10:00:00 +0000" '
                    )
                    head += b"BODY[HEADER.FIELDS (SUBJECT)]<0> "
                    right.sendall(head + b"{%d}\r\n" % len(data) + data + b")\r\n")
                elif command == b"LOGOUT":
                    right.sendall(b"* BYE\r\n" + tag + b" OK done\r\n")
                    return
                else:
                    right.sendall(tag + b" BAD unexpected\r\n")
                    continue
                right.sendall(tag + b" OK done\r\n")

    worker = Thread(target=serve, daemon=True)
    worker.start()
    client = WireClient()
    client.state = "AUTH"
    try:
        page = read_page(client, None, 0, NOW)
        assert (
            page.uid == 2
            and page.sources[0].subject == "Richiesta: Controllo sintetico"
        )
    finally:
        client.logout()
        worker.join(timeout=4)
    assert flags == before
    assert transcript == [
        b"CAPABILITY",
        b"EXAMINE INBOX",
        b"UID SEARCH UID 1:* SINCE 16-Dec-2026",
        f"UID FETCH 2 {FETCH_FIELDS}".encode(),
        b"LOGOUT",
    ]
