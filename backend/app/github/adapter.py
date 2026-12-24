import http.client
import json
import re
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Protocol
from urllib.parse import parse_qs, urlencode, urlsplit

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, ValidationError

API_HOST = "api.github.com"
PAGE_SIZE = 30
MAX_PAGES = 100
MAX_RESPONSE = 4 * 1024 * 1024
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
Timestamp = Annotated[
    AwareDatetime, AfterValidator(lambda value: value.astimezone(UTC))
]
Criterion = Literal["repo", "assigned", "mentioned"]


class GithubError(Exception):
    def __init__(self, code: str, retry_at: datetime | None = None):
        super().__init__(code)
        self.code = code
        self.retry_at = retry_at


@dataclass(frozen=True)
class Scope:
    repository: str
    criterion: Criterion = "repo"
    login: str = ""

    def __post_init__(self):
        if not REPOSITORY.fullmatch(self.repository) or self.repository.split("/")[
            1
        ] in (".", ".."):
            raise ValueError("Repository non valido")
        if self.criterion not in ("repo", "assigned", "mentioned"):
            raise ValueError("Criterio non valido")
        if self.criterion != "repo" and not LOGIN.fullmatch(self.login):
            raise ValueError("È richiesto un login GitHub valido")


class User(BaseModel):
    login: str


class Issue(BaseModel):
    number: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=1024)
    state: Literal["open", "closed"]
    html_url: str = Field(max_length=512)
    updated_at: Timestamp
    body: str | None = None
    assignees: list[User] = Field(default_factory=list)
    pull_request: dict | None = None


class Comment(BaseModel):
    id: int = Field(gt=0)
    updated_at: Timestamp
    body: str | None = None


class Reader(Protocol):
    def get(self, path: str, params: dict) -> tuple[int, dict, object]: ...


class RestReader:
    def __init__(self, token: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", token):
            raise ValueError("Formato del token non valido")
        self._token = token

    def get(self, path: str, params: dict) -> tuple[int, dict, object]:
        connection = http.client.HTTPSConnection(
            API_HOST, timeout=10, context=ssl.create_default_context()
        )
        try:
            connection.request(
                "GET",
                f"{path}?{urlencode(params)}",
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": "Bearer " + self._token,
                    "User-Agent": "Work-Inbox",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            with connection.getresponse() as response:
                headers = {key.lower(): value for key, value in response.getheaders()}
                if response.status != 200:
                    if response.status == 403:
                        sample = response.read(4096).lower()
                        if b"secondary rate limit" in sample:
                            return 429, headers, None
                    return response.status, headers, None
                raw = response.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    raise GithubError("github_response_size")
                return response.status, headers, json.loads(raw)
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise GithubError("github_unavailable") from error
        finally:
            connection.close()


def retry_date(headers: dict, now: datetime) -> datetime:
    try:
        retry = headers.get("retry-after")
        if retry is not None:
            return now + timedelta(seconds=max(1, int(retry)))
        if headers.get("x-ratelimit-remaining") == "0":
            reset = datetime.fromtimestamp(int(headers["x-ratelimit-reset"]), UTC)
            return max(now + timedelta(seconds=1), reset)
    except (ValueError, KeyError, OverflowError, OSError):
        pass
    return now + timedelta(minutes=1)


def pages(reader: Reader, path: str, params: dict, now: datetime):
    for number in range(1, MAX_PAGES + 1):
        status, headers, rows = reader.get(
            path, {**params, "per_page": PAGE_SIZE, "page": number}
        )
        if status == 429 or (
            status == 403
            and (
                "retry-after" in headers or headers.get("x-ratelimit-remaining") == "0"
            )
        ):
            raise GithubError("github_rate_limit", retry_date(headers, now))
        if status in {401, 403, 404}:
            raise GithubError("github_access_denied")
        if status != 200:
            raise GithubError("github_unavailable")
        if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
            raise GithubError("github_invalid_response")
        yield from rows
        next_links = re.findall(r'<([^>]+)>\s*;\s*rel="next"', headers.get("link", ""))
        if not next_links:
            return
        try:
            target = urlsplit(next_links[0])
            next_page = parse_qs(target.query).get("page")
            if (
                len(next_links) != 1
                or target.scheme != "https"
                or target.netloc != API_HOST
                or next_page != [str(number + 1)]
            ):
                raise ValueError
        except ValueError as error:
            raise GithubError("github_invalid_pagination") from error
    raise GithubError("github_pagination_limit")


@dataclass(frozen=True)
class Entry:
    issue: Issue
    updated: datetime
    discussion: str


def native_issue_url(scope: Scope, issue: Issue) -> str:
    category = "pull" if issue.pull_request is not None else "issues"
    expected = f"/{scope.repository}/{category}/{issue.number}"
    try:
        target = urlsplit(issue.html_url)
        if (
            target.scheme != "https"
            or target.netloc != "github.com"
            or target.path.casefold() != expected.casefold()
            or target.query
            or target.fragment
        ):
            raise ValueError
    except ValueError as error:
        raise GithubError("github_invalid_link") from error
    return issue.html_url


def entries(reader: Reader, scope: Scope, since: datetime, now: datetime):
    endpoint = f"/repos/{scope.repository}/issues"
    query = {
        "state": "all",
        "sort": "updated",
        "direction": "asc",
        "since": since.isoformat(),
    }
    mention = (
        re.compile(r"(?<![\w@])@" + re.escape(scope.login) + r"(?![\w-])", re.I)
        if scope.criterion == "mentioned"
        else None
    )
    try:
        for raw in pages(reader, endpoint, query, now):
            issue = Issue.model_validate(raw)
            if not since <= issue.updated_at <= now:
                continue
            if scope.criterion == "assigned" and not any(
                user.login.casefold() == scope.login.casefold()
                for user in issue.assignees
            ):
                continue
            native_issue_url(scope, issue)
            comments = pages(
                reader,
                f"{endpoint}/{issue.number}/comments",
                {
                    "since": max(
                        now - timedelta(days=7), issue.updated_at - timedelta(days=1)
                    ).isoformat()
                },
                now,
            )
            snippets: list[tuple[datetime, int, str]] = []
            seen_mention = bool(mention and mention.search(issue.body or ""))
            updated = issue.updated_at
            for raw_comment in comments:
                comment = Comment.model_validate(raw_comment)
                if not now - timedelta(days=7) <= comment.updated_at <= now:
                    continue
                updated = max(updated, comment.updated_at)
                body = comment.body or ""
                relevant = bool(mention and mention.search(body))
                seen_mention = seen_mention or relevant
                if body:
                    snippets.append((comment.updated_at, comment.id, body[:260]))
                    snippets.sort(reverse=True)
                    del snippets[3:]
            if mention is not None and not seen_mention:
                continue
            yield Entry(issue, updated, "\n".join(chunk for _, _, chunk in snippets))
    except ValidationError as error:
        raise GithubError("github_invalid_response") from error
