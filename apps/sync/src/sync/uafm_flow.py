"""UAFM collection: download the PDF export, parse it, map to events."""

import logging
from datetime import date, datetime
from pathlib import Path

from schedule_types import Event
from uafm_timetable import parse_pdf_tables, rows_to_events

logger = logging.getLogger(__name__)

__all__ = ["collect_uafm"]


def collect_uafm(
    semester_start: date,
    semester_end: date,
    state_dir: Path,
    now: datetime,
    fetcher=None,
) -> list[Event]:
    _ = now
    if fetcher is not None:
        return fetcher(semester_start, semester_end, state_dir)
    from uafm_timetable import fetch_timetable_pdf

    dest = state_dir / "downloads" / "uafm-timetable.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        fetch_timetable_pdf(semester_start, semester_end, dest)
    except Exception as exc:
        raise RuntimeError(f"UAFM download failed: {exc}") from exc
    try:
        rows = parse_pdf_tables(str(dest))
    except Exception as exc:
        raise RuntimeError(f"UAFM parse failed: {exc}") from exc
    events = rows_to_events(rows, provider="uafm", source_url="dziekanat-export")
    logger.info("Collected %d UAFM events", len(events))
    return events
