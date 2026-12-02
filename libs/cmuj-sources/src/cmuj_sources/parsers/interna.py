"""Interna parsing: half-week unit grids collapsed by quoted subgroup.

Real files are dean-group grids: a title row (`SEMESTR ZIMOWY` or
`SEMESTR LETNI`), a header row of roman-numeral teaching weeks, a date-range
row, a `1-2`/`3-4` half row, then data rows keyed by dean group, exercise
group, and sub-subgroup. Roman weeks map onto the four-day teaching-week
table (winter semester from week 1, summer semester offset by 18); each half
selects two of the four teaching dates. Unit cells carry footnote prefixes
like `1.` which are stripped before catalog code resolution.
"""

import logging
import re
from datetime import date, datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import parse_subgroup
from ..weeks import TeachingWeeks

logger = logging.getLogger(__name__)

__all__ = ["parse_interna_pdf", "parse_interna_tables"]

ROMAN_VALUES = {
    "I": 1,
    "V": 5,
    "X": 10,
    "L": 50,
    "C": 100,
    "D": 500,
    "M": 1000,
}

FOOTNOTE_RE = re.compile(r"^\d+\.\s*")


def roman_to_int(text: str) -> int | None:
    text = text.strip().upper()
    if not text or any(char not in ROMAN_VALUES for char in text):
        return None
    total = 0
    previous = 0
    for char in reversed(text):
        value = ROMAN_VALUES[char]
        if value < previous:
            total -= value
        else:
            total += value
            previous = value
    return total or None


def _norm(cell) -> str:
    return " ".join(str(cell or "").split())


def parse_interna_pdf(
    pdf_path: str,
    entry: CatalogEntry,
    weeks: TeachingWeeks,
    system: str = "four_day",
) -> list[dict]:
    """Extract unit blocks from a real interna grid PDF."""

    import pdfplumber

    offset = 0
    blocks: list[dict] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                rows = [[_norm(cell) for cell in row] for row in table]
                if not rows:
                    continue
                title = " ".join(rows[0]).upper()
                if "SEMESTR LETNI" in title:
                    offset = 18
                elif "SEMESTR ZIMOWY" in title:
                    offset = 0
                header_at = next(
                    (
                        index
                        for index, row in enumerate(rows)
                        if len(row) >= 3
                        and row[0].startswith("Gr.")
                        and row[2] == "Podgrupa"
                    ),
                    None,
                )
                if header_at is None:
                    continue
                header = rows[header_at]
                halves = rows[header_at + 2] if header_at + 2 < len(rows) else []
                columns: list[tuple[int, list[date]]] = []
                current_roman = None
                for col in range(3, max(len(header), len(halves))):
                    head = header[col] if col < len(header) else ""
                    if head:
                        current_roman = roman_to_int(head)
                    half = halves[col] if col < len(halves) else ""
                    if current_roman is None or half not in ("1-2", "3-4"):
                        continue
                    week_no = offset + current_roman
                    try:
                        dates = list(weeks.dates_for(system, week_no))
                    except Exception:
                        continue
                    picked = dates[:2] if half == "1-2" else dates[2:4]
                    columns.append((col, picked))
                dean = ""
                exercise = ""
                for row in rows[header_at + 3 :]:
                    if len(row) < 3:
                        continue
                    if row[0]:
                        dean = row[0]
                    if row[1]:
                        exercise = row[1]
                    unit = row[2]
                    if not unit or not re.fullmatch(r"\d+\.\d+\.\d+", unit):
                        continue
                    for col, picked in columns:
                        code = row[col] if col < len(row) else ""
                        code = FOOTNOTE_RE.sub("", code).strip()
                        if not code:
                            continue
                        blocks.append(
                            {
                                "kind": "exercise",
                                "dean_group": dean,
                                "exercise_group": exercise.split(".")[-1],
                                "unit": unit.split(".")[-1],
                                "unit_code": code,
                                "dates": picked,
                                "start": "08:00",
                                "end": "12:00",
                            }
                        )
    logger.info("Extracted %d interna blocks", len(blocks))
    return blocks


def _moment(day: date, clock: str) -> datetime:
    hour, minute = (int(part) for part in str(clock).strip().split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=WARSAW)


def parse_interna_tables(
    tables: list[dict],
    entry: CatalogEntry,
    student_group: str,
    subgroup: str | None,
) -> list[Event]:
    dean, exercise, unit = parse_subgroup(subgroup)
    if str(student_group).strip() != dean:
        raise ValueError(f"Subgroup dean {dean} does not match group {student_group}")
    subject = entry.subject or "Choroby wewnętrzne"
    codes = entry.subject_codes
    events: list[Event] = []
    for block in tables:
        kind = str(block.get("kind") or "exercise").strip().lower()
        if kind == "seminar":
            if str(block.get("dean_group", "")).strip() != dean:
                continue
            day = block["date"]
            start = _moment(day, str(block.get("start", "08:00")))
            end = _moment(day, str(block.get("end", "10:00")))
            topic = str(block.get("topic") or subject)
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject} seminar: {topic}",
                    start=start,
                    end=end,
                    group=dean,
                    year=entry.year or "IV",
                    subject=subject,
                    kind="seminar",
                    source=SourceLocator(url=entry.url, table="interna"),
                    location="",
                    description=f"Dean group {dean}",
                )
            )
            continue
        if str(block.get("dean_group", "")).strip() != dean:
            continue
        if str(block.get("exercise_group", "")).strip() != exercise:
            continue
        if unit is not None and str(block.get("unit", "")).strip() != unit:
            continue
        unit_code = str(block.get("unit_code") or "").strip()
        resolved = codes.get(unit_code, unit_code or subject)
        for day in block.get("dates", []):
            start = _moment(day, str(block.get("start", "08:00")))
            end = _moment(day, str(block.get("end", "12:00")))
            if end <= start:
                raise ValueError(f"End before start in interna block {block!r}")
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject}: {resolved}",
                    start=start,
                    end=end,
                    group=str(subgroup),
                    year=entry.year or "IV",
                    subject=subject,
                    kind="exercise",
                    source=SourceLocator(url=entry.url, table="interna"),
                    location="",
                    description=f"Unit {resolved} for subgroup {subgroup}",
                )
            )
    return events
