"""Scraped rows of the dziekanat group plan (PlanyGrup) grid and their mapping."""

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

logger = logging.getLogger(__name__)

GROUP_SOURCE_URL = "dziekanat-plany-grup"

__all__ = [
    "GROUP_SOURCE_URL",
    "GroupGridRow",
    "RawGridRow",
    "events_from_grid",
    "parse_grid_rows",
]

_CELLS_PER_ROW = 12
_HEADER_RE = re.compile(r"Data Zajęć:\s*(\d{4})\.(\d{2})\.(\d{2})")


@dataclass(frozen=True)
class RawGridRow:
    """One grid data row exactly as extracted from the DOM."""

    header: str
    cells: tuple[str, ...]


@dataclass(frozen=True)
class GroupGridRow:
    """One grid data row with its owning date; times stay raw `HH:MM` text."""

    day: date
    start: str
    end: str
    title: str
    form: str
    groups: str
    room: str
    lecturer: str
    credit: str
    notes: str


def parse_grid_rows(raw_rows: list[RawGridRow]) -> list[GroupGridRow]:
    """Attach each raw data row to its owning `Data Zajęć` header date."""

    return [_parse_row(raw, index) for index, raw in enumerate(raw_rows)]


def events_from_grid(rows: list[GroupGridRow]) -> list[Event]:
    events = [_event_from_row(row) for row in rows]
    logger.info("Mapped %d group-grid rows to events", len(events))
    return events


def _parse_row(raw: RawGridRow, index: int) -> GroupGridRow:
    label = f"grid row #{index}"
    match = _HEADER_RE.search(raw.header)
    if match is None:
        raise ValueError(f"Bad grid date header in {label}: {raw.header!r}")
    if len(raw.cells) != _CELLS_PER_ROW:
        raise ValueError(
            f"Expected {_CELLS_PER_ROW} cells in {label}, got {len(raw.cells)}"
        )
    cells = [cell.replace("\xa0", " ").strip() for cell in raw.cells]
    # Liczba godzin, Id uruch. and Toki nauki are scheduling duplicates with
    # no information beyond the times, so they are recognized but never mapped.
    return GroupGridRow(
        day=date(int(match.group(1)), int(match.group(2)), int(match.group(3))),
        start=cells[0],
        end=cells[1],
        title=cells[3],
        form=cells[4],
        groups=cells[5],
        room=cells[6],
        lecturer=cells[7],
        credit=cells[8],
        notes=cells[11],
    )


def _event_from_row(row: GroupGridRow) -> Event:
    label = f"row {row.day} {row.start}-{row.end} {row.title!r}"
    title = _normalize_text(row.title)
    if not title:
        raise ValueError(f"Empty subject in {label}")
    start = _grid_moment(row.day, row.start, "Czas od", label)
    end = _grid_moment(row.day, row.end, "Czas do", label)
    if end <= start:
        raise ValueError(f"End before start in {label}")
    description_lines: list[str] = []
    lecturer = _normalize_text(row.lecturer)
    if lecturer:
        description_lines.append(f"Prowadzący: {lecturer}")
    credit = _normalize_text(row.credit)
    if credit:
        description_lines.append(f"Forma zaliczenia: {credit}")
    _validate_groups(row.groups, label)
    notes = _normalize_text(row.notes)
    if notes.casefold() == "brak":
        notes = ""
    if notes:
        description_lines.append(f"Uwagi: {notes}")
    return Event(
        provider="uafm",
        title=title,
        start=start,
        end=end,
        subject=title,
        kind=_grid_kind(row, title, label),
        source=SourceLocator(
            url=GROUP_SOURCE_URL,
            table="grid",
            row=row.day.isoformat(),
        ),
        location=_normalize_text(row.room),
        description="\n".join(description_lines),
    )


def _grid_kind(row: GroupGridRow, subject: str, label: str) -> str:
    form = _normalize_text(row.form)
    if not form:
        # Event kinds must be non-empty, so form-less rows (e.g. trainings and
        # meetings the grid lists without a teaching form) fall back to the
        # subject instead of a literal empty kind.
        return subject
    if form.casefold() not in _FORM_TOKENS:
        raise ValueError(f"Unknown grid form {row.form!r} in {label}")
    return form


def _validate_groups(raw: str, label: str) -> None:
    if not _normalize_text(raw):
        raise ValueError(f"Empty groups in {label}")


def _grid_moment(day: date, raw: str, field: str, label: str) -> datetime:
    try:
        moment = datetime.strptime(raw.replace("\xa0", " ").strip(), "%H:%M")
    except ValueError:
        raise ValueError(f"Bad {field} {raw!r} in {label}: expected HH:MM") from None
    return moment.replace(year=day.year, month=day.month, day=day.day, tzinfo=WARSAW)


def _normalize_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


_FORM_TOKENS = {
    "war",
    "warsztat",
    "wyk",
    "wykład",
    "wyklad",
    "ćw",
    "cw",
    "ćwiczenia",
    "cwiczenia",
    "kon",
    "konwersatorium",
    "lab",
    "laboratorium",
    "sem",
    "seminarium",
    "lek",
    "lektorat",
    "proj",
    "projekt",
}
