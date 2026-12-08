"""Parse okulistyka DOCX schedules (each table follows its `Grupa N` paragraph)."""

import logging
import re
from datetime import date, datetime

from docx import Document
from docx.document import Document as DocxDocument
from docx.table import Table
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import SUB_LETTERS, exercise_letter

logger = logging.getLogger(__name__)

__all__ = ["parse_okulistyka_document", "parse_okulistyka_seminaria"]

GROUP_RE = re.compile(r"^\s*Grupa\s+(\d+)\s*$", re.IGNORECASE)
HOURS_RE = re.compile(
    r"godz\.\s*(\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})", re.IGNORECASE
)
DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?")
SUBGROUP_CELL_RE = re.compile(r"^\s*(\d+)\s*$")
SEMINAR_SCOPE_RE = re.compile(r"\(\s*(\d+)\s*\)")
SEMINARIA_MARKER_RE = re.compile(r"^\s*SEMINARIA\s*(\([^)]*\))?\s*$", re.IGNORECASE)

# Dash glyphs the department uses for empty harmonogram cells.
_DASH_CHARS = frozenset({"-", "–", "—", "‐", "‑", "‒", "−"})
_NON_CLASS_FILLER = frozenset({" ", "\t", "\n", "\r", "·", ".", "/"})

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

# Per-table hours when the document omits its `Zajęcia odbywają się w godz.` line.
FALLBACK_START = "8:30"
FALLBACK_END = "11:45"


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


def _is_non_class_cell(text: str) -> bool:
    """Dash-only cells and whole-day seminar markers hold no class.

    The seminaria file describes `SEMINARIA (N)` / `SEMINARIA (N-M)` days,
    so the harmonogram markers would only duplicate as phantom events.
    """

    if SEMINARIA_MARKER_RE.match(text):
        return True
    stripped = text.strip()
    return (
        bool(stripped)
        and any(char in _DASH_CHARS for char in stripped)
        and all(char in _DASH_CHARS or char in _NON_CLASS_FILLER for char in stripped)
    )


def _body_tables(
    doc: DocxDocument,
) -> list[tuple[str | None, tuple[str, str] | None, Table]]:
    """Pair every body table with its `Grupa N` label and hours line.

    The department places `Zajęcia odbywają się w godz. H:MM – H:MM`
    after its table, so each hours paragraph is attributed to the most
    recent table that has none yet.
    """

    body = doc.element.body
    paired: list[tuple[str | None, tuple[str, str] | None, Table]] = []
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
                continue
            hours = HOURS_RE.search(text)
            if hours is not None and paired and paired[-1][1] is None:
                dean, _, table = paired[-1]
                paired[-1] = (dean, (hours.group(1), hours.group(2)), table)
        elif tag == "tbl":
            if table_index < len(tables):
                paired.append((current, None, tables[table_index]))
                table_index += 1
    return paired


def parse_okulistyka_document(
    path: str,
    entry: CatalogEntry,
    dean_group: str,
    subgroup: str,
) -> list[Event]:
    wanted_dean = dean_group.strip()
    letter = exercise_letter(subgroup)
    first_year, second_year = _academic_years(entry)
    subject = entry.subject or "Okulistyka"
    document = Document(path)
    events: list[Event] = []
    for table_index, (dean, hours, table) in enumerate(_body_tables(document)):
        if dean is None or dean.strip() != wanted_dean:
            continue
        if hours is None:
            logger.warning(
                "Missing hours line for okulistyka table %d (dean %s); using %s-%s",
                table_index,
                dean,
                FALLBACK_START,
                FALLBACK_END,
            )
            start_clock, end_clock = FALLBACK_START, FALLBACK_END
        else:
            start_clock, end_clock = hours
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
                    start = _moment(day_text, start_clock, first_year, second_year)
                    end = _moment(day_text, end_clock, first_year, second_year)
                except ValueError:
                    continue
                if _is_non_class_cell(cells[col]):
                    continue
                lines = [
                    line.strip() for line in cells[col].splitlines() if line.strip()
                ]
                if not lines:
                    continue
                scope_match = SEMINAR_SCOPE_RE.search(cells[col])
                first = lines[0]
                sub_match = SUBGROUP_CELL_RE.match(first)
                if sub_match is not None:
                    sub_letter = SUB_LETTERS.get(sub_match.group(1), sub_match.group(1))
                    if sub_letter != letter:
                        continue
                    supervisor = " ".join(" ".join(lines[1:]).split())
                    events.append(
                        Event(
                            provider="cmuj",
                            title=f"{subject} rotation {sub_letter}: {station}",
                            start=start,
                            end=end,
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
                    if sub_letter != letter:
                        continue
                    events.append(
                        Event(
                            provider="cmuj",
                            title=f"{subject} seminar: {' '.join(lines)}",
                            start=start,
                            end=end,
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
    deduped: list[Event] = []
    seen: set[tuple[datetime, datetime, str]] = set()
    for event in events:
        key = (event.start, event.end, event.title)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(event)
    logger.info("Extracted %d okulistyka events", len(deduped))
    return deduped


def _parse_clock(raw: str) -> tuple[str, str]:
    text = " ".join(str(raw or "").split()).replace("–", "-").replace("—", "-")
    first, _, second = text.partition("-")
    return (first.strip(), second.strip())


def _harmonogram_sem_dates(path: str, entry: CatalogEntry) -> dict[str, set[date]]:
    """Map each dean group to its SEM-marked harmonogram column dates."""

    first_year, second_year = _academic_years(entry)
    sem_dates: dict[str, set[date]] = {}
    document = Document(path)
    for dean, _, table in _body_tables(document):
        if dean is None or not table.rows:
            continue
        header = [cell.text.strip() for cell in table.rows[0].cells]
        days: set[date] = set()
        for cell_text in header[1:]:
            if "SEM" not in cell_text.upper():
                continue
            day_text = cell_text.split()[0] if cell_text else ""
            match = DATE_RE.search(day_text)
            if match is None:
                continue
            day, month, explicit_year = match.groups()
            year = (
                int(explicit_year)
                if explicit_year
                else (first_year if int(month) >= 10 else second_year)
            )
            try:
                days.add(date(year, int(month), int(day)))
            except ValueError:
                continue
        sem_dates[dean.strip()] = days
    return sem_dates


def _attribute_seminar_table(
    table_index: int,
    label: str | None,
    table_dates: set[date],
    sem_by_dean: dict[str, set[date]],
) -> str | None:
    """Attribute a seminaria table via SEM-date correspondence.

    Falls back to label proximity (loudly) when the harmonogram is missing
    or no single dean group owns exactly the table's dates.
    """

    matches = sorted(dean for dean, days in sem_by_dean.items() if days == table_dates)
    if len(matches) == 1:
        if label is None or label.strip() != matches[0]:
            logger.warning(
                "Okulistyka seminaria table %d label %r disagrees with SEM-date"
                " dean group %r; trusting SEM dates",
                table_index,
                label,
                matches[0],
            )
        return matches[0]
    name = label.strip() if label is not None else None
    logger.warning(
        "Okulistyka seminaria table %d dates %s match %d dean groups;"
        " falling back to label proximity (%r)",
        table_index,
        sorted(str(day) for day in table_dates),
        len(matches),
        name,
    )
    return name


def parse_okulistyka_seminaria(
    path: str,
    entry: CatalogEntry,
    dean_group: str,
    harmonogram_path: str | None = None,
) -> list[Event]:
    wanted = dean_group.strip()
    first_year, second_year = _academic_years(entry)
    subject = entry.subject or "Okulistyka"
    document = Document(path)
    sem_by_dean = (
        _harmonogram_sem_dates(harmonogram_path, entry) if harmonogram_path else {}
    )
    events: list[Event] = []
    for table_index, (dean, _, table) in enumerate(_body_tables(document)):
        if not table.rows:
            continue
        header = [cell.text.strip().lower() for cell in table.rows[0].cells]
        if not header or "data" not in header[0]:
            continue
        dated: list[tuple[datetime, datetime, str, int]] = []
        table_dates: set[date] = set()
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
            dated.append((start, end, topic, row_index))
            table_dates.add(start.date())
        if not dated:
            continue
        attributed = _attribute_seminar_table(
            table_index, dean, table_dates, sem_by_dean
        )
        if attributed is None or attributed != wanted:
            continue
        for start, end, topic, row_index in dated:
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject} seminar: {topic}"
                    if topic
                    else f"{subject} seminar",
                    start=start,
                    end=end,
                    subject=subject,
                    kind="seminar",
                    source=SourceLocator(
                        url=entry.url,
                        table=f"seminaria-{table_index}",
                        row=row_index,
                    ),
                    location="",
                    description=f"Dean group {attributed}",
                )
            )
    logger.info("Extracted %d okulistyka seminaria", len(events))
    return events
