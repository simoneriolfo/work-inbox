import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

SourceKind = Literal["email", "github", "manual"]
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
