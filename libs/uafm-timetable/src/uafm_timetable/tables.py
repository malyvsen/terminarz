"""Table parsing: date rows plus class rows with carry-over across pages."""

import re
from dataclasses import dataclass
from datetime import date

from .texts import (
    canonicalize_room,
    clean_subject,
    normalize_groups,
    normalize_text,
)

DATE_RE = re.compile(r"Data Zajęć:\s*(\d{4})\.(\d{2})\.(\d{2})")
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
COLUMN_COUNT = 12

__all__ = ["UafmRow", "parse_pdf_tables", "parse_tables"]


@dataclass(frozen=True)
class UafmRow:
    day: date
    start: str
    end: str
    subject: str
    form: str
    groups: str
    room: str
    lecturer: str
    credit_form: str
    tracks: str
    notes: str
    page: int
    row: int


def _is_header(cells: list[str]) -> bool:
    joined = " ".join(cells).lower()
    return ("czas" in joined and "zajęcia" in joined) or (
        "czas" in joined and "zajecia" in joined
    )


def _parse_time(raw: str | None, page: int, row: int, label: str) -> str:
    text = normalize_text(raw)
    if not TIME_RE.match(text):
        raise ValueError(f"Invalid {label} time {raw!r} at page {page} row {row}")
    hour, minute = text.split(":")
    return f"{int(hour):02d}:{minute}"


def parse_tables(pages: list[list[list[str | None]]]) -> list[UafmRow]:
    rows: list[UafmRow] = []
    current: date | None = None
    for page_index, table in enumerate(pages):
        for row_index, raw_row in enumerate(table):
            cells = [normalize_text(cell) for cell in raw_row]
            while len(cells) < COLUMN_COUNT:
                cells.append("")
            first = cells[0]
            date_match = DATE_RE.search(first)
            if date_match:
                year, month, day = (int(part) for part in date_match.groups())
                current = date(year, month, day)
                continue
            if _is_header(cells):
                continue
            if all(not cell for cell in cells):
                continue
            if current is None:
                raise ValueError(
                    f"Class row before any date at page {page_index} row {row_index}"
                )
            start = _parse_time(
                raw_row[1] if len(raw_row) > 1 else "", page_index, row_index, "start"
            )
            end = _parse_time(
                raw_row[2] if len(raw_row) > 2 else "", page_index, row_index, "end"
            )
            form = normalize_text(raw_row[5] if len(raw_row) > 5 else "")
            subject = clean_subject(raw_row[4] if len(raw_row) > 4 else "", form)
            if not subject:
                raise ValueError(f"Empty subject at page {page_index} row {row_index}")
            rows.append(
                UafmRow(
                    day=current,
                    start=start,
                    end=end,
                    subject=subject,
                    form=form,
                    groups=normalize_groups(raw_row[6] if len(raw_row) > 6 else ""),
                    room=canonicalize_room(raw_row[7] if len(raw_row) > 7 else ""),
                    lecturer=normalize_text(raw_row[8] if len(raw_row) > 8 else ""),
                    credit_form=normalize_text(raw_row[9] if len(raw_row) > 9 else ""),
                    tracks=normalize_text(raw_row[10] if len(raw_row) > 10 else ""),
                    notes=normalize_text(raw_row[11] if len(raw_row) > 11 else ""),
                    page=page_index,
                    row=row_index,
                )
            )
    return rows


def parse_pdf_tables(pdf_path: str) -> list[UafmRow]:
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        pages = [page.extract_tables() or [] for page in pdf.pages]
    flattened: list[list[list[str | None]]] = []
    for tables in pages:
        merged: list[list[str | None]] = []
        for table in tables:
            merged.extend(table)
        flattened.append(merged)
    return parse_tables(flattened)
