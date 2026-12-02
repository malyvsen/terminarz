"""Rotation-matrix parsing: week columns expanded onto teaching-week dates."""

import re
from collections.abc import Sequence
from datetime import datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..weeks import TeachingWeeks

SKIP_CELLS = frozenset(
    {
        "",
        "-",
        "sesja",
        "session",
        "egzamin",
        "holiday",
        "święta",
        "swieta",
        "przerwa",
        "wolne",
    }
)
BLOCK_START = (8, 0)
BLOCK_END = (12, 0)
SESSION_START = (13, 0)
SESSION_END = (17, 0)
LECTURE_START = (10, 0)
LECTURE_END = (12, 0)

__all__ = ["parse_matrix_tables"]


def _moment(day, hour: int, minute: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=WARSAW)


def _resolve(abbrev: str, file_legend: dict[str, str], entry: CatalogEntry) -> str:
    merged = dict(file_legend)
    merged.update(entry.subject_codes)
    return merged.get(abbrev, abbrev)


def _kind_and_subject(cell: str) -> tuple[str, str]:
    text = cell.strip()
    if text[:2].upper() == "S:":
        return ("session", text[2:].strip())
    if text[:2].upper() == "W:":
        return ("lecture", text[2:].strip())
    return ("block", text)


def parse_matrix_tables(
    tables: Sequence[Sequence[Sequence[str | None]]],
    entry: CatalogEntry,
    weeks: TeachingWeeks,
    file_legend: dict[str, str] | None = None,
    system: str = "five_day",
    fills: dict[tuple[int, int, int], str] | None = None,
) -> list[Event]:
    legend = dict(file_legend or {})
    fill_map = dict(fills or {})
    events: list[Event] = []
    for page_index, table in enumerate(tables):
        if not table:
            continue
        header = [(cell or "").strip() for cell in table[0]]
        week_numbers: list[int | None] = []
        for raw in header[1:]:
            match = re.search(r"\d+", raw)
            week_numbers.append(int(match.group()) if match else None)
        for row_index, row in enumerate(table[1:]):
            if not row:
                continue
            label = (row[0] or "").strip()
            if not label or label.upper() in ("GROUP", "GRUPA"):
                continue
            is_lecture_row = label.upper() in ("ALL", "LECTURE", "WYKŁAD", "WYKŁADY")
            for col, cell in enumerate(row[1:]):
                week = week_numbers[col] if col < len(week_numbers) else None
                if week is None:
                    continue
                text = (cell or "").strip()
                if not text:
                    text = fill_map.get((page_index, row_index, col), "").strip()
                if text.lower() in SKIP_CELLS:
                    continue
                if not text:
                    continue
                kind, abbrev = _kind_and_subject(text)
                subject = _resolve(abbrev, legend, entry)
                try:
                    days = weeks.dates_for(system, week)
                except Exception:
                    continue
                if kind == "session":
                    start_h, start_m = SESSION_START
                    end_h, end_m = SESSION_END
                elif kind == "lecture" or is_lecture_row:
                    kind = "lecture"
                    start_h, start_m = LECTURE_START
                    end_h, end_m = LECTURE_END
                else:
                    start_h, start_m = BLOCK_START
                    end_h, end_m = BLOCK_END
                for day in days:
                    events.append(
                        Event(
                            provider="cmuj",
                            title=subject,
                            start=_moment(day, start_h, start_m),
                            end=_moment(day, end_h, end_m),
                            group=label if not is_lecture_row else (entry.year or "IV"),
                            year=entry.year or "IV",
                            subject=subject,
                            kind=kind,
                            source=SourceLocator(
                                url=entry.url,
                                page=page_index,
                                table="rotation-matrix",
                                row=row_index,
                            ),
                            location="",
                            description=f"Rotation matrix week {week}",
                        )
                    )
    return events
