"""CMUJ collection with the relevance gate and placeholder suppression."""

import logging
import re
from datetime import date, datetime
from pathlib import Path

from cmuj_sources import (
    covers,
    load_catalog,
    load_weeks,
    parse_source_file,
    suppress_placeholders,
)
from cmuj_sources.catalog import CatalogEntry
from schedule_types import Event

logger = logging.getLogger(__name__)

__all__ = ["CmujCollection", "collect_cmuj", "is_known_past"]


class CmujCollection:
    def __init__(self, events: list[Event], covered_dates: set[date]) -> None:
        self.events = events
        self.covered_dates = covered_dates


def _academic_bounds(academic_year: str) -> tuple[date, date]:
    first, second = (int(part) for part in academic_year.split("/"))
    return (date(first, 10, 1), date(second, 9, 30))


def is_known_past(entry: CatalogEntry, window_start: datetime) -> bool:
    try:
        _, academic_end = _academic_bounds(entry.academic_year)
    except ValueError:
        return False
    return academic_end < window_start.date()


def _is_known_future(entry: CatalogEntry, window_end: datetime) -> bool:
    try:
        academic_start, _ = _academic_bounds(entry.academic_year)
    except ValueError:
        return False
    return academic_start > window_end.date()


def _adapt_chirurgia_pdf(path: str) -> list[dict]:
    import pdfplumber

    rows: list[dict] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                if not table:
                    continue
                header = [(cell or "").strip().lower() for cell in table[0]]
                if not any("subject" in cell or "przedmiot" in cell for cell in header):
                    continue
                for record in table[1:]:
                    cells = [(cell or "").strip() for cell in record]
                    if len(cells) < 2 or not cells[0] or not cells[1]:
                        continue
                    day = _parse_day(cells[1])
                    if day is None:
                        continue
                    groups = re.split(r"[\s,;]+", " ".join(cells[2:]).strip())
                    rows.append(
                        {
                            "subject": cells[0],
                            "date": day.isoformat(),
                            "groups": [part for part in groups if part],
                        }
                    )
    return rows


def _parse_day(raw: str) -> date | None:
    text = raw.strip()
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    match = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$", text)
    if match:
        day, month, year = (int(part) for part in match.groups())
        return date(year, month, day)
    return None


def _cell(cells: list[str], index: dict[str, int], name: str) -> str:
    position = index[name]
    return cells[position] if position < len(cells) else ""


def _adapt_interna_pdf(path: str) -> list[dict]:
    import pdfplumber

    blocks: list[dict] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                if not table:
                    continue
                header = [(cell or "").strip().lower() for cell in table[0]]
                if "dean_group" not in header:
                    continue
                index = {name: position for position, name in enumerate(header)}
                for record in table[1:]:
                    cells = [(cell or "").strip() for cell in record]
                    if not any(cells):
                        continue
                    kind_text = _cell(cells, index, "kind")
                    date_text = _cell(cells, index, "date")
                    dates_text = _cell(cells, index, "dates")
                    block: dict = {
                        "kind": "seminar" if kind_text == "seminar" else "exercise",
                        "dean_group": _cell(cells, index, "dean_group"),
                        "exercise_group": _cell(cells, index, "exercise_group"),
                        "unit": _cell(cells, index, "unit"),
                        "unit_code": _cell(cells, index, "unit_code"),
                        "topic": _cell(cells, index, "topic"),
                        "start": _cell(cells, index, "start") or "08:00",
                        "end": _cell(cells, index, "end") or "12:00",
                    }
                    dates = [
                        parsed
                        for raw in dates_text.split(",")
                        if (parsed := _parse_day(raw))
                    ]
                    if date_text and (parsed := _parse_day(date_text)):
                        dates.append(parsed)
                    block["dates"] = dates
                    if date_text and not dates:
                        continue
                    block["date"] = dates[0] if dates else None
                    blocks.append(block)
    return blocks


def collect_cmuj(
    year: str,
    group: str,
    subgroup: str | None,
    window_start: datetime,
    window_end: datetime,
    now: datetime,
    state_dir: Path,
    repo_root: Path | None = None,
    catalog_path: str | None = None,
    fetch_fn=None,
    parse_fn=None,
) -> CmujCollection:
    from cmuj_sources import fetch
    from cmuj_sources.downloading import MissingLocalFileError

    catalog = load_catalog(catalog_path) if catalog_path else load_catalog()
    weeks = load_weeks()
    candidates = [
        entry
        for entry in catalog.entries
        if entry.current and entry.kind not in ("master-index", "kalendarz")
    ]
    selected = [
        entry
        for entry in candidates
        if (entry.year is None or entry.year == year) and covers(entry.groups, group)
    ]
    if not selected:
        known_groups = sorted({item for entry in candidates for item in entry.groups})
        known_years = sorted({entry.year for entry in candidates if entry.year})
        raise ValueError(
            f"Unknown group {group!r} for year {year!r}; "
            f"known groups: {', '.join(known_groups)}; "
            f"known years: {', '.join(known_years)}"
        )
    root = repo_root or Path.cwd()
    cache_dir = state_dir / "downloads"
    do_fetch = fetch_fn or (lambda entry: fetch(entry, cache_dir, root))
    do_parse = parse_fn or parse_source_file
    events: list[Event] = []
    covered_dates: set[date] = set()
    for entry in selected:
        if _is_known_future(entry, window_end):
            logger.info("Skipping future source %s", entry.key)
            continue
        try:
            path = do_fetch(entry)
            local = str(path)
        except MissingLocalFileError as exc:
            if is_known_past(entry, window_start):
                logger.warning("Skipping past source %s: %s", entry.key, exc)
                continue
            raise RuntimeError(f"CMUJ fetch failed for {entry.key}: {exc}") from exc
        except Exception as exc:
            if is_known_past(entry, window_start):
                logger.warning("Skipping past source %s: %s", entry.key, exc)
                continue
            raise RuntimeError(f"CMUJ fetch failed for {entry.key}: {exc}") from exc
        try:
            if entry.kind == "interna":
                tables = _adapt_interna_pdf(local)
                parsed = do_parse(
                    local, entry, weeks, year, group, subgroup, now, tables=tables
                )
            elif entry.kind == "chirurgia":
                rows = _adapt_chirurgia_pdf(local)
                parsed = do_parse(
                    local, entry, weeks, year, group, subgroup, now, tables=rows
                )
            else:
                parsed = do_parse(local, entry, weeks, year, group, subgroup, now)
        except Exception as exc:
            if is_known_past(entry, window_start):
                logger.warning("Skipping past source %s: %s", entry.key, exc)
                continue
            raise RuntimeError(f"CMUJ parse failed for {entry.key}: {exc}") from exc
        events.extend(parsed)
        covered_dates.update(event.start.date() for event in parsed)
    placeholders = [
        event
        for event in events
        if event.source.table == "rotation-matrix" and event.kind == "block"
    ]
    details = [event for event in events if event not in placeholders]
    merged = suppress_placeholders(placeholders, details) + details
    logger.info("Collected %d CMUJ events", len(merged))
    return CmujCollection(merged, covered_dates)
