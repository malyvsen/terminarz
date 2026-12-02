"""Canonical schedule event model with stable identity and content hashes."""

import hashlib
from dataclasses import dataclass
from datetime import datetime

from .time import ensure_aware, to_warsaw

STABLE_ID_LENGTH = 16
CONTENT_HASH_LENGTH = 16

__all__ = [
    "CONTENT_HASH_LENGTH",
    "STABLE_ID_LENGTH",
    "Event",
    "SourceLocator",
    "content_hash",
    "is_current",
    "stable_id",
]


@dataclass(frozen=True)
class SourceLocator:
    url: str
    sheet: str | None = None
    page: int | None = None
    table: str | None = None
    row: int | str | None = None


@dataclass(frozen=True)
class Event:
    provider: str
    title: str
    start: datetime
    end: datetime
    group: str
    year: str
    subject: str
    kind: str
    source: SourceLocator
    location: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        for field_name in ("provider", "title", "group", "year", "subject", "kind"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        ensure_aware(self.start)
        ensure_aware(self.end)
        if self.end <= self.start:
            raise ValueError("end must be strictly after start")


def _hash_truncated(parts: list[str], length: int) -> str:
    digest = hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
    return digest[:length]


def stable_id(event: Event) -> str:
    """Identity over provider + date + start + end + subject + kind + group.

    Display fields (title, location, description) and grouping metadata
    (year, source locator) never affect identity, so room or teacher edits
    keep the same event while time moves force delete plus insert.
    """

    day = to_warsaw(event.start).date().isoformat()
    return _hash_truncated(
        [
            event.provider,
            day,
            event.start.isoformat(),
            event.end.isoformat(),
            event.subject,
            event.kind,
            event.group,
        ],
        STABLE_ID_LENGTH,
    )


def content_hash(event: Event) -> str:
    """Content fingerprint over title + times + display + grouping fields."""

    return _hash_truncated(
        [
            event.title,
            event.start.isoformat(),
            event.end.isoformat(),
            event.location,
            event.description,
            event.group,
            event.year,
            event.subject,
        ],
        CONTENT_HASH_LENGTH,
    )


def is_current(event: Event, now: datetime) -> bool:
    """Whether the event has not yet ended at `now`."""

    ensure_aware(now)
    return event.end > now
