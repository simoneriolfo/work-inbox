from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from html.parser import HTMLParser
from typing import Literal, Protocol
from urllib.parse import parse_qs, quote, unquote, urlsplit

from pydantic import AwareDatetime, BaseModel, Field, ValidationError

GRAPH = "graph.microsoft.com"
MAX_PAGES = 100


class TeamsError(Exception):
    def __init__(self, code: str, retry_at: datetime | None = None):
        super().__init__(code)
        self.code = code
        self.retry_at = retry_at


@dataclass(frozen=True)
class Scope:
    name: str
    kind: Literal["chat", "channel"]
    thread_id: str
    team_id: str = ""

    @property
    def path(self) -> str:
        # Only the internally allowlisted synthetic scopes use this adapter.
        ident = quote(self.thread_id, safe="")
        if self.kind == "chat":
            return f"/v1.0/chats/{ident}/messages"
        return f"/v1.0/teams/{quote(self.team_id, safe='')}/channels/{ident}/messages"


class Reader(Protocol):
    def get(self, path: str, params: dict) -> tuple[int, dict, object]: ...


class Body(BaseModel):
    contentType: Literal["text", "html"]
    content: str = Field(max_length=100_000)


class Message(BaseModel):
    id: str = Field(pattern=r"^[0-9]{1,30}$")
    replyToId: str | None = None
    createdDateTime: AwareDatetime
    lastModifiedDateTime: AwareDatetime | None = None
    deletedDateTime: AwareDatetime | None = None
    messageType: str = "message"
    body: Body | None = None

    @property
    def updated(self) -> datetime:
        return self.lastModifiedDateTime or self.createdDateTime


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, _attrs):
        if tag in {"script", "style", "blockquote"}:
            self.skip += 1
        if not self.skip and tag in {"div", "p", "br", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.skip and tag in {"script", "style", "blockquote"}:
            self.skip -= 1
        if not self.skip and tag in {"div", "p", "li"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def text_of(message: Message) -> str:
    if message.body is None:
        return ""
    if message.body.contentType == "text":
        return message.body.content[:1600]
    parser = PlainText()
    parser.feed(message.body.content)
    parser.close()
    return "".join(parser.parts)[:1600]


def pages(reader: Reader, path: str, params: dict, now: datetime):
    tokens: set[str] = set()
    for _ in range(MAX_PAGES):
        status, headers, body = reader.get(path, params)
        if status in {401, 403, 404}:
            raise TeamsError("teams_unavailable")
        if status == 429:
            try:
                delay = timedelta(seconds=max(1, int(headers.get("retry-after", "60"))))
                until = now + delay
            except (TypeError, ValueError, OverflowError):
                until = now + timedelta(minutes=1)
            raise TeamsError("teams_throttled", until)
        if status >= 500:
            raise TeamsError("teams_unavailable", now + timedelta(minutes=1))
        if status != 200 or not isinstance(body, dict):
            raise TeamsError("teams_invalid_response")
        rows = body.get("value")
        if not isinstance(rows, list) or len(rows) > 50:
            raise TeamsError("teams_invalid_response")
        yield from rows
        link = body.get("@odata.nextLink")
        if link is None:
            return
        try:
            if not isinstance(link, str):
                raise ValueError
            target = urlsplit(link)
            values = parse_qs(target.query).get("$skiptoken", [])
            if (
                target.scheme != "https"
                or target.netloc != GRAPH
                or unquote(target.path) != unquote(path)
                or target.fragment
                or len(values) != 1
                or len(values[0]) > 4096
                or values[0] in tokens
            ):
                raise ValueError
        except ValueError as error:
            raise TeamsError("teams_invalid_pagination") from error
        tokens.add(values[0])
        params = {**params, "$skiptoken": values[0]}
    raise TeamsError("teams_pagination_limit")


def messages(
    reader: Reader,
    scope: Scope,
    since: datetime,
    now: datetime,
) -> Iterator[tuple[str, Message]]:
    cutoff = now - timedelta(days=7)
    params = {"$top": 30}
    if scope.kind == "chat":
        after = (since - timedelta(microseconds=1)).isoformat()
        before = (now + timedelta(microseconds=1)).isoformat()
        params.update(
            {
                "$orderby": "lastModifiedDateTime desc",
                "$filter": (
                    f"lastModifiedDateTime gt {after}"
                    f" and lastModifiedDateTime lt {before}"
                ),
            }
        )

    def eligible(msg):
        return (
            msg.messageType == "message"
            and msg.deletedDateTime is None
            and cutoff <= msg.createdDateTime <= now
            and since <= msg.updated <= now
        )

    try:
        for raw in pages(reader, scope.path, params, now):
            root = Message.model_validate(raw)
            if eligible(root):
                yield root.id, root
            if (
                scope.kind != "channel"
                or root.deletedDateTime
                or root.messageType != "message"
            ):
                continue
            endpoint = f"{scope.path}/{root.id}/replies"
            for raw_reply in pages(reader, endpoint, {"$top": 30}, now):
                reply = Message.model_validate(raw_reply)
                if reply.replyToId != root.id:
                    raise TeamsError("teams_invalid_thread")
                if eligible(reply):
                    yield root.id, reply
    except ValidationError as error:
        raise TeamsError("teams_invalid_response") from error
