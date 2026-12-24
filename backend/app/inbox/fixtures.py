import json
from datetime import datetime
from pathlib import Path

from app.inbox.source import Source, normalize

DATASET = Path(__file__).resolve().parents[1] / "fixtures" / "inbox_demo.json"


def demo_batch(preset: str) -> list[Source]:
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    return [
        normalize(
            Source(**{**row, "received": datetime.fromisoformat(row["received"])})
        )
        for row in data[preset]
    ]
