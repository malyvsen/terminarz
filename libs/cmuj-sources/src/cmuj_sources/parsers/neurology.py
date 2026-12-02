"""Neurology schedule parsing: date rows with per-subgroup instructor columns.

Real workbooks carry a header row with the year, a `Miejsce` location
column, and one column per subgroup (for example `8A`). Data rows hold the
date (carried down through merged cells), the time range, the class kind,
and the location, followed by one instructor cell per subgroup. A non-empty
instructor cell marks attendance for that subgroup. Workbooks with two
side-by-side blocks (for example WL1/WL2 direct sends) are handled by
treating every contiguous subgroup run as a block with its own kind and
location columns to its left.
"""

import re
from datetime import datetime

from openpyxl import load_workbook
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry

__all__ = ["parse_neurology_workbook"]

SUBGROUP_RE = re.compile(r"^\d{1,2}[A-C]$")
DATE_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?")


def _kind_of(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if "seminarium" in text:
        return "seminar"
    if "ćwiczen" in text or "cwiczen" in text:
        return "exercise"
    return text or "seminar"


def _clocks(raw: str) -> tuple[str, str]:
    text = str(raw or "").replace(".", ":").replace("–", "-").strip()
    first, _, second = text.partition("-")
    return (first.strip(), second.strip())


def _moment(year: int, day_text: str, clock: str) -> datetime:
    match = DATE_RE.match(str(day_text).strip().split()[0])
    if match is None:
        raise ValueError(f"Bad neurology date {day_text!r}")
    day, month, explicit_year = match.groups()
    resolved_year = int(explicit_year) if explicit_year else year
    hour, minute = (int(part) for part in clock.strip().split(":"))
    return datetime(resolved_year, int(month), int(day), hour, minute, tzinfo=WARSAW)


def _academic_year(entry: CatalogEntry, month: int) -> int:
    try:
        first, second = (int(part) for part in entry.academic_year.split("/"))
    except ValueError:
        return datetime.now(WARSAW).year
    return first if month >= 10 else second


def parse_neurology_workbook(
    path: str,
    entry: CatalogEntry,
    student_group: str,
) -> list[Event]:
    workbook = load_workbook(path, data_only=True)
    sheet = workbook.active
    if sheet is None:
        return []
    grid = [[cell.value for cell in row] for row in sheet.iter_rows()]
    header_row = None
    for row in grid:
        texts = [(str(cell).strip() if cell is not None else "") for cell in row]
        subgroups = [
            index for index, text in enumerate(texts) if SUBGROUP_RE.match(text)
        ]
        if subgroups and any("Miejsce" in text for text in texts):
            header_row = (row, texts, subgroups)
            break
    if header_row is None:
        raise ValueError("Neurology sheet has no instructor header row")
    _, header_texts, subgroup_cols = header_row
    year = None
    for text in header_texts:
        match = re.fullmatch(r"(19|20)\d{2}", text.strip())
        if match:
            year = int(match.group())
            break
    runs: list[tuple[int, list[int]]] = []
    current: list[int] = []
    for column in subgroup_cols:
        if current and column != current[-1] + 1:
            runs.append((current[0], current))
            current = []
        current.append(column)
    if current:
        runs.append((current[0], current))
    subject = entry.subject or "Neurologia"
    student_code = str(student_group).strip()
    student_col = None
    student_kind_col = 0
    student_loc_col = 0
    for run_start, columns in runs:
        for column in columns:
            if header_texts[column] == student_code:
                student_col = column
                student_kind_col = run_start - 2
                student_loc_col = run_start - 1
    if student_col is None:
        return []
    events: list[Event] = []
    current_day = ""
    header_seen = False
    for row in grid:
        texts = [(str(cell).strip() if cell is not None else "") for cell in row]
        if not header_seen:
            if any(SUBGROUP_RE.match(text) for text in texts) and any(
                "Miejsce" in text for text in texts
            ):
                header_seen = True
            continue
        day_text = texts[0].split()[0] if texts and texts[0] else ""
        if day_text:
            current_day = day_text
        if not current_day:
            continue
        clock = texts[1] if len(texts) > 1 else ""
        if not clock or student_col >= len(texts):
            continue
        instructor = texts[student_col]
        if not instructor:
            continue
        kind_raw = texts[student_kind_col] if 0 <= student_kind_col < len(texts) else ""
        loc_raw = texts[student_loc_col] if 0 <= student_loc_col < len(texts) else ""
        if not kind_raw and not loc_raw:
            continue
        kind = _kind_of(kind_raw)
        start_clock, end_clock = _clocks(clock)
        month_match = DATE_RE.match(current_day.split()[0])
        if month_match is None:
            raise ValueError(f"Bad neurology date {current_day!r}")
        month = int(month_match.group(2))
        resolved_year = year if year is not None else _academic_year(entry, month)
        start = _moment(resolved_year, current_day, start_clock)
        end = _moment(resolved_year, current_day, end_clock)
        if end <= start:
            raise ValueError(f"End before start in neurology row {row!r}")
        topic = (
            f" {kind_raw.strip()}"
            if kind_raw.strip().lower() not in ("seminarium", "")
            else ""
        )
        events.append(
            Event(
                provider="cmuj",
                title=f"{subject}{topic}: {loc_raw.strip()}"
                if loc_raw.strip()
                else f"{subject}{topic}",
                start=start,
                end=end,
                group=str(student_group),
                year=entry.year or "IV",
                subject=subject,
                kind=kind,
                source=SourceLocator(
                    url=entry.url,
                    sheet=sheet.title if sheet.title else None,
                    table="neurology",
                    row=None,
                ),
                location=loc_raw.strip(),
                description=f"Instructor: {instructor}",
            )
        )
    return events
