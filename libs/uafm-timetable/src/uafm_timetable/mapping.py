"""Mapping from parsed UAFM rows to canonical events."""

import logging
import re
from datetime import datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from .tables import UafmRow

logger = logging.getLogger(__name__)

ACADEMIC_YEAR_RE = re.compile(r"(\d{4}/\d{4})")

__all__ = ["rows_to_events"]


def _academic_year(tracks: str) -> str:
    match = ACADEMIC_YEAR_RE.search(tracks)
    return match.group(1) if match else "UAFM"


def _moment(day, clock: str) -> datetime:
    hour, minute = (int(part) for part in clock.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=WARSAW)


def rows_to_events(
    rows: list[UafmRow],
    provider: str = "uafm",
    source_url: str = "dziekanat-export",
) -> list[Event]:
    events: list[Event] = []
    for item in rows:
        start = _moment(item.day, item.start)
        end = _moment(item.day, item.end)
        if end <= start:
            raise ValueError(f"End before start on {item.day} {item.start}-{item.end}")
        description_lines: list[str] = []
        if item.form:
            description_lines.append(f"Form: {item.form}")
        if item.groups:
            description_lines.append(f"Groups: {item.groups}")
        if item.lecturer:
            description_lines.append(f"Lecturer: {item.lecturer}")
        if item.credit_form:
            description_lines.append(f"Credit: {item.credit_form}")
        if item.tracks:
            description_lines.append(f"Tracks: {item.tracks}")
        if item.notes:
            description_lines.append(f"Notes: {item.notes}")
        events.append(
            Event(
                provider=provider,
                title=item.subject,
                start=start,
                end=end,
                group=item.groups or "UAFM",
                year=_academic_year(item.tracks),
                subject=item.subject,
                kind=item.form or "class",
                source=SourceLocator(
                    url=source_url,
                    page=item.page,
                    table="timetable",
                    row=item.row,
                ),
                location=item.room,
                description="\n".join(description_lines),
            )
        )
    logger.info("Mapped %d UAFM rows to events", len(events))
    return events
