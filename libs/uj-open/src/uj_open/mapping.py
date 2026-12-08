"""Pure mapping from raw UJ records to canonical events.

Single-day items become one `Event` (start from `Czas rozpoczęcia`, 2 h
fallback when no end time is given). Multi-day non-recurring items are
dropped outright — their span can never fit the duration cap — as is any
single-day item with no start time at all, or any occurrence whose known
or fallback duration exceeds `max_duration_hours`.
"""

import logging
import re
from datetime import datetime, timedelta

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from .models import RawEvent

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_MAX_DURATION_HOURS",
    "FALLBACK_DURATION",
    "KIND",
    "PROVIDER",
    "event_from_raw",
    "events_from_raws",
    "normalize_text",
]

PROVIDER = "uj-open"
KIND = "open"
FALLBACK_DURATION = timedelta(hours=2)
DEFAULT_MAX_DURATION_HOURS = 3.0


def normalize_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


def _description(raw: RawEvent) -> str:
    lines: list[str] = []
    if raw.organizer:
        lines.append(f"Organizator: {raw.organizer}")
    if raw.contact:
        lines.append(f"Kontakt: {raw.contact}")
    if raw.website:
        lines.append(f"Witryna: {raw.website}")
    body = normalize_text(raw.description)
    if body:
        lines.append(body)
    return "\n".join(lines)


def event_from_raw(
    raw: RawEvent, max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS
) -> Event | None:
    title = normalize_text(raw.title)
    if not title:
        raise ValueError(f"Empty title in UJ article {raw.article_id}")
    if raw.date_start != raw.date_end:
        logger.info("Dropping multi-day UJ article %s", raw.article_id)
        return None
    if raw.start_clock is None:
        logger.info("Dropping timeless UJ article %s", raw.article_id)
        return None
    start = datetime.combine(raw.date_start, raw.start_clock, tzinfo=WARSAW)
    if raw.end_clock is not None:
        end = datetime.combine(raw.date_start, raw.end_clock, tzinfo=WARSAW)
        if end <= start:
            raise ValueError(f"End before start in UJ article {raw.article_id}")
    else:
        end = start + FALLBACK_DURATION
    if (end - start) > timedelta(hours=max_duration_hours):
        logger.info("Dropping overlong UJ article %s", raw.article_id)
        return None
    return Event(
        provider=PROVIDER,
        title=title,
        start=start,
        end=end,
        subject=title,
        kind=KIND,
        source=SourceLocator(url=raw.url, table="uj-calendar", row=raw.article_id),
        location=normalize_text(raw.venue),
        description=_description(raw),
    )


def events_from_raws(
    raws: list[RawEvent], max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS
) -> list[Event]:
    events = [
        event
        for raw in raws
        if (event := event_from_raw(raw, max_duration_hours)) is not None
    ]
    logger.info("Mapped %d UJ raw records to %d events", len(raws), len(events))
    return events
