"""Neurology schedule parsing: date rows with per-subgroup instructor columns."""

import re
from datetime import datetime

from openpyxl import load_workbook
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry

__all__ = ["parse_neurology_workbook"]


def _moment(day_text: str, clock: str) -> datetime:
    day = datetime.fromisoformat(str(day_text).strip()).date()
    hour, minute = (int(part) for part in str(clock).strip().split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=WARSAW)


def _clocks(raw: str) -> tuple[str, str]:
    text = str(raw).replace("–", "-").strip()
    first, _, second = text.partition("-")
    return (first.strip(), second.strip())


def parse_neurology_workbook(
    path: str,
    entry: CatalogEntry,
    student_group: str,
) -> list[Event]:
    workbook = load_workbook(path, data_only=True)
    sheet = workbook.active
    if sheet is None:
        return []
    header = [
        (cell.value or "") for cell in next(sheet.iter_rows(min_row=1, max_row=1))
    ]
    normalized = [str(value).strip() for value in header]
    try:
        date_idx = normalized.index("Date")
        time_idx = normalized.index("Time")
        kind_idx = normalized.index("Kind")
        topic_idx = normalized.index("Topic")
    except ValueError as exc:
        raise ValueError(f"Neurology sheet is missing columns: {exc}") from exc
    group_idx: int | None = None
    for index, name in enumerate(normalized):
        if name == str(student_group).strip():
            group_idx = index
            break
    if group_idx is None:
        return []
    subject = entry.subject or "Neurologia"
    events: list[Event] = []
    for row_number, row in enumerate(
        sheet.iter_rows(min_row=2, values_only=True), start=2
    ):
        instructor = (row[group_idx] or "") if group_idx < len(row) else ""
        if not str(instructor).strip():
            continue
        day_text = str(row[date_idx] or "").strip()
        time_text = str(row[time_idx] or "").strip()
        kind = str(row[kind_idx] or "").strip().lower() or "seminar"
        topic = str(row[topic_idx] or "").strip() or subject
        if not day_text or not time_text:
            continue
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", day_text):
            raise ValueError(f"Bad date {day_text!r} at row {row_number}")
        start_clock, end_clock = _clocks(time_text)
        start = _moment(day_text, start_clock)
        end = _moment(day_text, end_clock)
        if end <= start:
            raise ValueError(f"End before start at row {row_number}")
        events.append(
            Event(
                provider="cmuj",
                title=f"{subject} {kind}: {topic}",
                start=start,
                end=end,
                group=str(student_group),
                year=entry.year or "IV",
                subject=subject,
                kind=kind,
                source=SourceLocator(
                    url=entry.url,
                    sheet=sheet.title,
                    table="neurology",
                    row=row_number,
                ),
                location="",
                description=f"Instructor: {str(instructor).strip()}",
            )
        )
    return events
