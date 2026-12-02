"""Okulistyka parsing: station rotations plus shared seminar fan-out.

Real schedule documents hold one table per dean group, each preceded by a
`Grupa N` paragraph. The header row carries day columns (`2.10` plus weekday
and annotation lines); the first column names stations. Data cells either
name a sub-subgroup plus supervisor (`1` + `Dr Strzałka`, mapped to lettered
groups `A`/`B`/`C`) or hold dean-wide day events (`ZAJĘCIA WPROWADZAJĄCE`,
`ZALICZENIE ĆWICZEŃ`); `SEMINARIA (N)` cells are scoped to that sub-subgroup.
Seminaria documents hold one two-column table per dean group with explicit
dates, times, and topics.
"""

import logging
import re
from datetime import datetime

from docx import Document
from docx.document import Document as DocxDocument
from docx.table import Table
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import dean_number, parse_subgroup

logger = logging.getLogger(__name__)

__all__ = ["parse_okulistyka_document", "parse_okulistyka_seminaria"]

GROUP_RE = re.compile(r"^\s*Grupa\s+(\d+)\s*$", re.IGNORECASE)
DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?")
SUBGROUP_CELL_RE = re.compile(r"^\s*(\d+)\s*$")
SEMINAR_SCOPE_RE = re.compile(r"\(\s*(\d+)\s*\)")

SUB_LETTERS = {"1": "A", "2": "B", "3": "C"}

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def _moment(day_text: str, clock: str, first_year: int, second_year: int) -> datetime:
    match = DATE_RE.search(day_text)
    if match is None:
        raise ValueError(f"Bad okulistyka date {day_text!r}")
    day, month, explicit_year = match.groups()
    if explicit_year:
        year = int(explicit_year)
    else:
        year = first_year if int(month) >= 10 else second_year
    hour, minute = (int(part) for part in clock.strip().split(":"))
    return datetime(year, int(month), int(day), hour, minute, tzinfo=WARSAW)


def _academic_years(entry: CatalogEntry) -> tuple[int, int]:
    try:
        first, second = (int(part) for part in entry.academic_year.split("/"))
    except ValueError:
        now = datetime.now(WARSAW)
        return (now.year, now.year + 1)
    return (first, second)


def _body_tables(doc: DocxDocument) -> list[tuple[str | None, Table]]:
    """Pair every body table with its preceding `Grupa N` paragraph."""

    body = doc.element.body
    paired: list[tuple[str | None, Table]] = []
    tables = list(doc.tables)
    table_index = 0
    current: str | None = None
    for child in body:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "p":
            text = "".join(
                node.text or "" for node in child.findall(".//w:t", namespaces=NS)
            )
            match = GROUP_RE.match(text.strip())
            if match:
                current = match.group(1)
        elif tag == "tbl":
            if table_index < len(tables):
                paired.append((current, tables[table_index]))
                table_index += 1
    return paired


def _wanted_letter(subgroup: str | None) -> str | None:
    if not subgroup:
        return None
    dean, exercise, unit = parse_subgroup(subgroup)
    _ = dean
    return SUB_LETTERS.get(unit or exercise, unit or exercise)


def parse_okulistyka_document(
    path: str,
    entry: CatalogEntry,
    student_group: str,
    subgroup: str | None = None,
) -> list[Event]:
    wanted_dean = dean_number(student_group)
    letter = _wanted_letter(subgroup)
    first_year, second_year = _academic_years(entry)
    subject = entry.subject or "Okulistyka"
    document = Document(path)
    events: list[Event] = []
    for table_index, (dean, table) in enumerate(_body_tables(document)):
        if dean is None or dean_number(dean) != wanted_dean:
            continue
        if not table.rows:
            continue
        header = [cell.text.strip() for cell in table.rows[0].cells]
        for row_index, row in enumerate(table.rows[1:]):
            cells = [cell.text.strip() for cell in row.cells]
            if not cells:
                continue
            station = " ".join(cells[0].split())
            for col in range(1, min(len(cells), len(header))):
                day_text = header[col].split()[0] if header[col] else ""
                if not DATE_RE.search(day_text):
                    continue
                try:
                    start = _moment(day_text, "08:00", first_year, second_year)
                    end = _moment(day_text, "12:00", first_year, second_year)
                except ValueError:
                    continue
                lines = [
                    line.strip() for line in cells[col].splitlines() if line.strip()
                ]
                if not lines or lines == ["-"]:
                    continue
                scope_match = SEMINAR_SCOPE_RE.search(cells[col])
                first = lines[0]
                sub_match = SUBGROUP_CELL_RE.match(first)
                if sub_match is not None:
                    sub = sub_match.group(1)
                    sub_letter = SUB_LETTERS.get(sub, f"sub{sub}")
                    if letter is not None and sub_letter != letter:
                        continue
                    supervisor = " ".join(" ".join(lines[1:]).split())
                    events.append(
                        Event(
                            provider="cmuj",
                            title=f"{subject} rotation {sub_letter}: {station}",
                            start=start,
                            end=end,
                            group=f"{dean}{sub_letter}",
                            year=entry.year or "IV",
                            subject=subject,
                            kind="rotation",
                            source=SourceLocator(
                                url=entry.url,
                                table=f"okulistyka-{table_index}",
                                row=row_index,
                            ),
                            location="",
                            description=(
                                f"Station {station}"
                                + (f", supervisor {supervisor}" if supervisor else "")
                            ),
                        )
                    )
                elif scope_match is not None:
                    sub_letter = SUB_LETTERS.get(
                        scope_match.group(1), scope_match.group(1)
                    )
                    if letter is not None and sub_letter != letter:
                        continue
                    events.append(
                        Event(
                            provider="cmuj",
                            title=f"{subject} seminar: {' '.join(lines)}",
                            start=start,
                            end=end,
                            group=f"{dean}{sub_letter}",
                            year=entry.year or "IV",
                            subject=subject,
                            kind="seminar",
                            source=SourceLocator(
                                url=entry.url,
                                table=f"okulistyka-{table_index}",
                                row=row_index,
                            ),
                            location="",
                            description=f"Dean group {dean}",
                        )
                    )
                else:
                    events.append(
                        Event(
                            provider="cmuj",
                            title=" ".join(" ".join(lines).split()),
                            start=start,
                            end=end,
                            group=dean,
                            year=entry.year or "IV",
                            subject=subject,
                            kind="clinical",
                            source=SourceLocator(
                                url=entry.url,
                                table=f"okulistyka-{table_index}",
                                row=row_index,
                            ),
                            location="",
                            description=f"Dean group {dean}"
                            + (f", station {station}" if station else ""),
                        )
                    )
    logger.info("Extracted %d okulistyka events", len(events))
    return events


def _parse_clock(raw: str) -> tuple[str, str]:
    text = " ".join(str(raw or "").split()).replace("–", "-").replace("—", "-")
    first, _, second = text.partition("-")
    return (first.strip(), second.strip())


def parse_okulistyka_seminaria(
    path: str,
    entry: CatalogEntry,
    student_group: str,
) -> list[Event]:
    wanted = dean_number(student_group)
    first_year, second_year = _academic_years(entry)
    subject = entry.subject or "Okulistyka"
    document = Document(path)
    events: list[Event] = []
    for table_index, (dean, table) in enumerate(_body_tables(document)):
        if dean is None or dean_number(dean) != wanted:
            continue
        if not table.rows:
            continue
        header = [cell.text.strip().lower() for cell in table.rows[0].cells]
        if not header or "data" not in header[0]:
            continue
        for row_index, row in enumerate(table.rows[1:]):
            cells = [cell.text.strip() for cell in row.cells]
            if len(cells) < 2 or not cells[0]:
                continue
            date_match = DATE_RE.search(cells[0])
            if date_match is None:
                continue
            start_clock, end_clock = _parse_clock(cells[0][date_match.end() :])
            try:
                start = _moment(
                    cells[0], start_clock or "10:00", first_year, second_year
                )
                end = _moment(cells[0], end_clock or "11:30", first_year, second_year)
            except ValueError:
                continue
            if end <= start:
                raise ValueError(f"End before start in seminaria row {row_index}")
            topic = " ".join(cells[1].split())
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject} seminar: {topic}"
                    if topic
                    else f"{subject} seminar",
                    start=start,
                    end=end,
                    group=dean,
                    year=entry.year or "IV",
                    subject=subject,
                    kind="seminar",
                    source=SourceLocator(
                        url=entry.url,
                        table=f"seminaria-{table_index}",
                        row=row_index,
                    ),
                    location="",
                    description=f"Dean group {dean}",
                )
            )
    logger.info("Extracted %d okulistyka seminaria", len(events))
    return events
