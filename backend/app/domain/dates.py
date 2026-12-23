from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def now_utc() -> str:
    return datetime.now(UTC).isoformat()


def local_day(value: str | None, timezone: str) -> str | None:
    if value is None or len(value) == 10:
        return value
    return (
        datetime.fromisoformat(value).astimezone(ZoneInfo(timezone)).date().isoformat()
    )


def as_storage(value: date | datetime, zone: ZoneInfo) -> str:
    if not isinstance(value, datetime):
        return value.isoformat()
    if value.tzinfo is None:
        # A local time may identify zero, one or two UTC instants at a DST change.
        instants = {
            value.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)
        }
        instants = {
            instant
            for instant in instants
            if instant.astimezone(zone).replace(tzinfo=None) == value
        }
        if len(instants) != 1:
            raise ValueError("ambiguous_local_time")
        value = instants.pop()
    instant = value.astimezone(UTC)
    instant.astimezone(
        zone
    )  # Reject instants outside the local calendar's representable range.
    return instant.isoformat(timespec="microseconds")
