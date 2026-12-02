"""Chirurgia parsing: date-explicit block tables keyed by dean group."""

from datetime import datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import dean_number

__all__ = ["parse_chirurgia_tables"]


def parse_chirurgia_tables(
    rows: list[dict],
    entry: CatalogEntry,
    student_group: str,
) -> list[Event]:
    wanted = dean_number(student_group)
    subject_default = entry.subject or "Chirurgia"
    events: list[Event] = []
    for index, item in enumerate(rows):
        groups = [str(part).strip() for part in item.get("groups", [])]
        if wanted not in groups:
            continue
        day_text = str(item.get("date") or "").strip()
        day = datetime.fromisoformat(day_text).date()
        start = datetime(day.year, day.month, day.day, 8, 0, tzinfo=WARSAW)
        end = datetime(day.year, day.month, day.day, 14, 0, tzinfo=WARSAW)
        subject = str(item.get("subject") or subject_default).strip()
        events.append(
            Event(
                provider="cmuj",
                title=f"{subject} block",
                start=start,
                end=end,
                group=wanted,
                year=entry.year or "IV",
                subject=subject_default,
                kind="block",
                source=SourceLocator(url=entry.url, table="chirurgia", row=index),
                location="",
                description=f"Dean groups: {', '.join(groups)}",
            )
        )
    return events
