"""Scraped rows of the dziekanat group plan (PlanyGrup) grid and their mapping."""

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from .mapping import FORM_TOKENS, normalize_text

logger = logging.getLogger(__name__)

GROUP_SOURCE_URL = "dziekanat-plany-grup"

__all__ = [
    "GROUP_SOURCE_URL",
    "GroupGridRow",
    "RawGridRow",
    "events_from_grid",
    "merge_personal_and_group",
    "parse_grid_rows",
]

_CELLS_PER_ROW = 12
_HEADER_RE = re.compile(r"Data Zajęć:\s*(\d{4})\.(\d{2})\.(\d{2})")


def events_from_grid(
    rows: list[GroupGridRow], group_id: int, provider: str = "uafm"
) -> list[Event]:
    events = [_event_from_row(row, group_id, provider) for row in rows]
    logger.info("Mapped %d group-grid rows to events", len(events))
    return events


def merge_personal_and_group(personal: list[Event], group: list[Event]) -> list[Event]:
    """Union personal and group-grid events, preferring the personal record.

    Shared classes appear in both sources under different per-export GUIDs, so
    identity is content-based; group-only classes survive exactly once.
    """

    seen = {_dedup_key(event) for event in personal}
    merged = list(personal)
    for event in group:
        key = _dedup_key(event)
        if key not in seen:
            seen.add(key)
            merged.append(event)
    logger.info(
        "Merged %d personal and %d group events into %d",
        len(personal),
        len(group),
        len(merged),
    )
    return merged


def parse_grid_rows(raw_rows: list[RawGridRow]) -> list[GroupGridRow]:
    """Attach each raw data row to its owning `Data Zajęć` header date."""

    return [_parse_row(raw, index) for index, raw in enumerate(raw_rows)]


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


def _event_from_row(row: GroupGridRow, group_id: int, provider: str) -> Event:
    label = f"group {group_id} row {row.day} {row.start}-{row.end} {row.title!r}"
    title = normalize_text(row.title)
    if not title:
        raise ValueError(f"Empty subject in {label}")
    start = _grid_moment(row.day, row.start, "Czas od", label)
    end = _grid_moment(row.day, row.end, "Czas do", label)
    if end <= start:
        raise ValueError(f"End before start in {label}")
    description_lines: list[str] = []
    lecturer = normalize_text(row.lecturer)
    if lecturer:
        description_lines.append(f"Prowadzący: {lecturer}")
    credit = normalize_text(row.credit)
    if credit:
        description_lines.append(f"Forma zaliczenia: {credit}")
    groups = _normalize_groups(row.groups, label)
    if groups:
        description_lines.append(f"Grupy: {groups}")
    notes = normalize_text(row.notes)
    if notes:
        description_lines.append(f"Uwagi: {notes}")
    return Event(
        provider=provider,
        title=title,
        start=start,
        end=end,
        subject=title,
        kind=_grid_kind(row, title, label),
        source=SourceLocator(
            url=GROUP_SOURCE_URL,
            table="grid",
            row=f"{group_id}:{row.day.isoformat()}",
        ),
        location=normalize_text(row.room),
        description="\n".join(description_lines),
    )


def _dedup_key(event: Event) -> tuple[datetime, datetime, str]:
    return (event.start, event.end, normalize_text(event.subject).casefold())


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


def _grid_kind(row: GroupGridRow, subject: str, label: str) -> str:
    form = normalize_text(row.form)
    if not form:
        # Event kinds must be non-empty, so form-less rows (e.g. trainings and
        # meetings the grid lists without a teaching form) fall back to the
        # subject instead of a literal empty kind.
        return subject
    if form.lower() not in FORM_TOKENS:
        raise ValueError(f"Unknown grid form {row.form!r} in {label}")
    return form


def _normalize_groups(raw: str, label: str) -> str:
    groups = re.sub(r"\s*,\s*", ", ", normalize_text(raw))
    if not groups:
        raise ValueError(f"Empty groups in {label}")
    return groups


def _grid_moment(day: date, raw: str, field: str, label: str) -> datetime:
    try:
        moment = datetime.strptime(raw.replace("\xa0", " ").strip(), "%H:%M")
    except ValueError:
        raise ValueError(f"Bad {field} {raw!r} in {label}: expected HH:MM") from None
    return moment.replace(year=day.year, month=day.month, day=day.day, tzinfo=WARSAW)
