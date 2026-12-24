import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

SourceKind = Literal["email", "github", "manual", "teams"]
_URL = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)


@dataclass(frozen=True)
class Source:
    kind: SourceKind
    external_key: str
    revision: int
    subject: str
    text: str
    received: datetime
    reference: str
    related_reference: str | None = None
    account_key: str = "demo"


def normalize(source: Source) -> Source:
    if source.received.utcoffset() is None or source.revision < 1:
        raise ValueError("La revisione richiede un istante e un numero positivo")

    def clean(value: str) -> str:
        value = unicodedata.normalize("NFC", value)
        value = "".join(
            c
            for c in value
            if c in "\t\n\r" or not unicodedata.category(c).startswith("C")
        )
        return _URL.sub("[URL omesso]", value)

    return replace(
        source,
        subject=" ".join(clean(source.subject).split())[:160],
        text="\n".join(
            " ".join(line.split()) for line in clean(source.text).splitlines()
        )[:1600],
    )


_GITHUB_PATH = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}"
_GITHUB_LINK = re.compile(
    rf"https://github\.com/({_GITHUB_PATH})/(?:issues|pull)/([1-9][0-9]*)"
)
_GITHUB_REFERENCE = re.compile(rf"(?<![\w/])({_GITHUB_PATH})#([1-9][0-9]*)\b")


def github_keys(value: str) -> set[str]:
    return {
        f"github:{repo.casefold()}#{number}"
        for pattern in (_GITHUB_LINK, _GITHUB_REFERENCE)
        for repo, number in pattern.findall(value)
    }


def native_github_link(account_key: str, reference: str) -> str | None:
    if account_key == "github-real" and _GITHUB_LINK.fullmatch(reference):
        return reference
    return None
