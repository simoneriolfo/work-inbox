from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from app.imap.client import FETCH_FIELDS, MONTHS


@dataclass
class FakeMessage:
    subject: str
    received: datetime
    flags: tuple[str, ...] = ()
    body: str = "Corpo sintetico non richiesto"


@dataclass
class FakeMailbox:
    messages: dict[int, FakeMessage]
    validity: int = 170
    fail_uid: int | None = None
    commands: list[tuple] = field(default_factory=list)

    def select(self, mailbox, readonly):
        self.commands.append(("EXAMINE" if readonly else "SELECT", mailbox))
        assert mailbox == "INBOX" and readonly
        return "OK", [str(len(self.messages)).encode()]

    def response(self, code):
        assert code == "UIDVALIDITY"
        return code, [str(self.validity).encode()]

    def uid(self, command, *args):
        self.commands.append(("UID", command, *args))
        if command == "SEARCH":
            assert args[1] == "UID" and args[3] == "SINCE"
            lower = int(args[2].split(":")[0])
            return "OK", [
                " ".join(str(uid) for uid in self.messages if uid >= lower).encode()
            ]
        assert command == "FETCH" and args[1] == FETCH_FIELDS
        uid = int(args[0])
        if uid == self.fail_uid:
            return "NO", [b"synthetic error"]
        item = self.messages[uid]
        date = item.received.astimezone(UTC)
        formatted = (
            f"{date.day:02}-{MONTHS[date.month - 1]}-{date.year} {date:%H:%M:%S} +0000"
        )
        meta = f'1 (UID {uid} INTERNALDATE "{formatted}"'.encode()
        message = EmailMessage()
        message["Subject"] = item.subject
        return "OK", [(meta, message.as_bytes()), b")"]


def demo_mailbox(seed: datetime) -> FakeMailbox:
    # Stable timestamp for the day so retries use the same normalized source.
    day = seed.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return FakeMailbox(
        {
            3: FakeMessage(
                "Messaggio sintetico fuori finestra", day - timedelta(days=9)
            ),
            9: FakeMessage("Richiesta: Controllare il grafico di prova", day),
            14: FakeMessage(
                "Richiesta: Aggiornare la legenda sintetica", day, ("\\Seen",)
            ),
        }
    )
