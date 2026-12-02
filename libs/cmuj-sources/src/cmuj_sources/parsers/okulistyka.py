"""Okulistyka parsing: station rotations plus shared seminar fan-out."""

from datetime import datetime

from docx import Document
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import dean_number

__all__ = ["parse_okulistyka_document", "parse_okulistyka_seminaria"]


def _moment(day_text: str, clock: str) -> datetime:
    day = datetime.fromisoformat(day_text.strip()).date()
    hour, minute = (int(part) for part in clock.strip().split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=WARSAW)


def parse_okulistyka_document(
    path: str,
    entry: CatalogEntry,
    student_group: str,
) -> list[Event]:
    wanted = dean_number(student_group)
    subject = entry.subject or "Okulistyka"
    document = Document(path)
    events: list[Event] = []
    current_dean: str | None = None
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text.lower().startswith("group "):
            current_dean = text.split()[-1].strip()
    if current_dean is None:
        for table in document.tables:
            current_dean = _dean_from_table(table)
            if current_dean is not None:
                break
    for table_index, table in enumerate(document.tables):
        header = [cell.text.strip() for cell in table.rows[0].cells]
        if len(header) < 2 or header[0].lower() != "day":
            continue
        table_dean = _dean_from_table(table) or current_dean
        if table_dean is None or dean_number(table_dean) != wanted:
            continue
        for row_index, row in enumerate(table.rows[1:]):
            cells = [cell.text.strip() for cell in row.cells]
            if not cells or not cells[0]:
                continue
            day_text = cells[0]
            for station_index, station in enumerate(cells[1:]):
                if not station:
                    continue
                start = _moment(day_text, "08:00")
                end = _moment(day_text, "12:00")
                letter = chr(ord("A") + station_index)
                events.append(
                    Event(
                        provider="cmuj",
                        title=f"{subject} rotation {letter}: {station}",
                        start=start,
                        end=end,
                        group=wanted,
                        year=entry.year or "IV",
                        subject=subject,
                        kind="rotation",
                        source=SourceLocator(
                            url=entry.url,
                            table=f"okulistyka-{table_index}",
                            row=row_index,
                        ),
                        location="",
                        description=f"Station {station}",
                    )
                )
    return events


def _dean_from_table(table) -> str | None:
    for row in table.rows:
        for cell in row.cells:
            text = cell.text.strip()
            if text.lower().startswith("group "):
                return text.split()[-1].strip()
    return None


def parse_okulistyka_seminaria(
    path: str,
    entry: CatalogEntry,
    student_group: str,
) -> list[Event]:
    wanted = str(student_group).strip()
    if (
        entry.groups
        and wanted not in entry.groups
        and dean_number(wanted) not in [dean_number(item) for item in entry.groups]
    ):
        return []
    subject = entry.subject or "Okulistyka"
    document = Document(path)
    events: list[Event] = []
    for table_index, table in enumerate(document.tables):
        header = [cell.text.strip().lower() for cell in table.rows[0].cells]
        if header[:3] != ["date", "time", "topic"]:
            continue
        for row_index, row in enumerate(table.rows[1:]):
            cells = [cell.text.strip() for cell in row.cells]
            if len(cells) < 3 or not cells[0]:
                continue
            start_clock, _, end_clock = cells[1].replace("–", "-").partition("-")
            start = _moment(cells[0], start_clock.strip() or "10:00")
            end = _moment(cells[0], end_clock.strip() or "11:30")
            if end <= start:
                raise ValueError(f"End before start in seminaria row {row_index}")
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject} seminar: {cells[2]}",
                    start=start,
                    end=end,
                    group=wanted,
                    year=entry.year or "IV",
                    subject=subject,
                    kind="seminar",
                    source=SourceLocator(
                        url=entry.url,
                        table=f"seminaria-{table_index}",
                        row=row_index,
                    ),
                    location="",
                    description=f"Shared seminar for group {wanted}",
                )
            )
    return events
