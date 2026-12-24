import imaplib
import re
import ssl
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesHeaderParser
from email.utils import parsedate_to_datetime
from typing import Protocol

from app.inbox.source import Source

HEADER_LIMIT = 2048
BATCH_LIMIT = 100
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FETCH_FIELDS = (
    f"(UID INTERNALDATE BODY.PEEK[HEADER.FIELDS (SUBJECT)]<0.{HEADER_LIMIT}>)"
)


class ImapError(Exception):
    """Sanitized errors. Server responses are never exposed."""


class Mailbox(Protocol):
    def select(self, mailbox: str, readonly: bool): ...
    def response(self, code: str): ...
    def uid(self, command: str, *args): ...


class BoundedSSL(imaplib.IMAP4_SSL):
    def read(self, size):
        if size > HEADER_LIMIT:
            raise ImapError("oversized_header")
        return super().read(size)


@contextmanager
def connect(host: str, port: int, username: str, password: str):
    if any(ord(char) < 32 or ord(char) == 127 for char in username + password):
        raise ImapError("invalid_credentials_format")
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    mail = None
    try:
        mail = BoundedSSL(host, port, ssl_context=context, timeout=8)
        quoted_user = '"' + username.replace("\\", "\\\\").replace('"', '\\"') + '"'
        mail.login(quoted_user, password)
        yield mail
    except (OSError, imaplib.IMAP4.error, UnicodeError) as error:
        raise ImapError("connection_failed") from error
    finally:
        if mail is not None:
            with suppress(OSError, imaplib.IMAP4.error, ImapError):
                mail.logout()


def number(value: bytes) -> int:
    if not re.fullmatch(rb"[0-9]{1,10}", value) or not 1 <= int(value) <= 4294967295:
        raise ImapError("invalid_uid")
    return int(value)


def checked(result):
    status, data = result
    if status != "OK" or not data:
        raise ImapError("read_failed")
    return data


@dataclass(frozen=True)
class Page:
    validity: int
    uid: int
    sources: list[Source]
    scanned: int
    more: bool


def fetch_header(
    mail: Mailbox, uid: int, validity: int, cutoff: datetime
) -> Source | None:
    data = checked(mail.uid("FETCH", str(uid), FETCH_FIELDS))
    rows = [part for part in data if isinstance(part, tuple)]
    if not rows and data == [None]:
        return None  # The message disappeared between SEARCH and FETCH.
    if len(rows) != 1:
        raise ImapError("invalid_header")
    meta, raw = rows[0]
    # Some servers return UID after the literal.
    metadata = b" ".join([meta, *(item for item in data if isinstance(item, bytes))])
    uid_match = re.search(rb"\bUID ([0-9]+)\b", metadata)
    timestamp = re.search(rb'\bINTERNALDATE "([^"]+)"', metadata)
    if (
        not uid_match
        or number(uid_match[1]) != uid
        or not timestamp
        or len(raw) > HEADER_LIMIT
    ):
        raise ImapError("invalid_header")
    try:
        date_part, rest = timestamp[1].decode("ascii").strip().split(" ", 1)
        received = parsedate_to_datetime(date_part.replace("-", " ") + " " + rest)
        if received.utcoffset() is None:
            raise ValueError
        subject = str(
            BytesHeaderParser(policy=policy.default).parsebytes(raw).get("Subject", "")
        )
    except (ValueError, TypeError, UnicodeError) as error:
        raise ImapError("invalid_header") from error
    if received < cutoff:
        return None
    return Source(
        kind="email",
        account_key="imap-simulation",
        external_key=f"INBOX:{validity}:{uid}",
        revision=1,
        subject=subject or "Oggetto assente",
        text=subject,
        received=received.astimezone(UTC),
        reference=f"INBOX · UID {uid} · validità {validity}",
    )


def read_pages(
    mail: Mailbox,
    previous_validity: int | None,
    previous_uid: int,
    now: datetime,
    limit: int = BATCH_LIMIT,
) -> Iterator[Page]:
    if not 1 <= limit <= BATCH_LIMIT or now.utcoffset() is None:
        raise ValueError("Invalid acquisition limit or clock")
    checked(mail.select("INBOX", readonly=True))
    _, values = mail.response("UIDVALIDITY")
    if len(values) != 1 or not isinstance(values[0], bytes):
        raise ImapError("missing_uidvalidity")
    validity = number(values[0])
    cursor = previous_uid if validity == previous_validity else 0
    cutoff = now - timedelta(days=7)
    if cursor == 4294967295:
        yield Page(validity, cursor, [], 0, False)
        return
    # Search by calendar day and enforce the precise time window after FETCH.
    day = cutoff.astimezone(UTC).date() - timedelta(days=1)
    since = f"{day.day:02}-{MONTHS[day.month - 1]}-{day.year}"
    values = checked(mail.uid("SEARCH", None, "UID", f"{cursor + 1}:*", "SINCE", since))
    if len(values) != 1 or not isinstance(values[0], bytes):
        raise ImapError("invalid_search")
    uids = sorted({number(uid) for uid in values[0].split()})
    uids = [
        uid for uid in uids if uid > cursor
    ]  # n:* may include the current last UID.
    if not uids:
        yield Page(validity, cursor, [], 0, False)
        return
    for start in range(0, len(uids), limit):
        batch = uids[start : start + limit]
        sources = []
        for uid in batch:
            source = fetch_header(mail, uid, validity, cutoff)
            if source is not None and source.received <= now:
                sources.append(source)
        yield Page(validity, batch[-1], sources, len(batch), start + limit < len(uids))


def read_page(
    mail: Mailbox,
    previous_validity: int | None,
    previous_uid: int,
    now: datetime,
    limit: int = BATCH_LIMIT,
) -> Page:
    return next(read_pages(mail, previous_validity, previous_uid, now, limit))
