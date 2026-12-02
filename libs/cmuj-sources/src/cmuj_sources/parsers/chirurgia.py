"""Chirurgia parsing: date-explicit block tables keyed by dean group.

Real files hold one grid per teaching block: rows of teaching-week numbers,
roman months, weekday names, and day numbers, followed by subject rows whose
cells name the dean group present on that day. `Dni pracy własnej`
(own-work days) rows never produce events.
"""

import logging
from datetime import datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import dean_number

logger = logging.getLogger(__name__)

__all__ = ["parse_chirurgia_pdf", "parse_chirurgia_tables"]

MONTHS = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
    "XI": 11,
    "XII": 12,
}

SKIP_PREFIXES = ("dni pracy",)


def _norm(cell) -> str:
    return " ".join(str(cell or "").split())


def _academic_years(entry: CatalogEntry) -> tuple[int, int]:
    try:
        first, second = (int(part) for part in entry.academic_year.split("/"))
    except ValueError:
        now = datetime.now(WARSAW)
        return (now.year, now.year + 1)
    return (first, second)


def parse_chirurgia_pdf(pdf_path: str, entry: CatalogEntry) -> list[dict]:
    """Extract dated subject rows with covering dean groups."""

    import pdfplumber

    first_year, second_year = _academic_years(entry)
    rows: list[dict] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                grid = [[_norm(cell) for cell in row] for row in table]
                if len(grid) < 6:
                    continue
                months = next(
                    (row for row in grid if row and row[0] == "Miesiąc"),
                    grid[2] if len(grid) > 2 else [],
                )
                days = next(
                    (row for row in grid if row and row[0] == "Data"),
                    grid[4] if len(grid) > 4 else [],
                )
                try:
                    first_subject = (
                        next(
                            index
                            for index, row in enumerate(grid)
                            if row and row[0].startswith("IV ")
                        )
                        + 1
                    )
                except StopIteration:
                    first_subject = 6
                if not months or not days:
                    continue
                for record in grid[first_subject:]:
                    subject = record[0] if record else ""
                    lowered = subject.lower()
                    if not subject or lowered.startswith(SKIP_PREFIXES):
                        continue
                    for col in range(1, min(len(record), len(months), len(days))):
                        groups = [
                            part.strip()
                            for part in record[col].replace(",", " ").split()
                            if part.strip()
                        ]
                        if not groups:
                            continue
                        month = MONTHS.get(months[col], None)
                        try:
                            day_no = int(days[col])
                        except ValueError:
                            continue
                        if month is None:
                            continue
                        year = first_year if month >= 10 else second_year
                        rows.append(
                            {
                                "subject": subject,
                                "date": f"{year:04d}-{month:02d}-{day_no:02d}",
                                "groups": groups,
                            }
                        )
    logger.info("Extracted %d chirurgia rows", len(rows))
    return rows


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
