"""UAFM collection: download the PDF export, parse it, map to events."""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

from schedule_types import Event
from uafm_timetable import Credentials, parse_pdf_tables, rows_to_events

from .config import UafmConfig

logger = logging.getLogger(__name__)

__all__ = ["collect_uafm"]


def collect_uafm(
    semester_start: date,
    semester_end: date,
    state_dir: Path,
    uafm_config: UafmConfig,
    fetcher: Callable[[date, date, Path], list[Event]] | None = None,
) -> list[Event]:
    if fetcher is not None:
        return fetcher(semester_start, semester_end, state_dir)
    from uafm_timetable import fetch_timetable_pdf

    dest = state_dir / "downloads" / "uafm-timetable.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    credentials = Credentials(
        username=uafm_config.username,
        password=uafm_config.password,
        totp_secret=uafm_config.totp_secret,
    )
    try:
        fetch_timetable_pdf(semester_start, semester_end, dest, credentials=credentials)
    except Exception as exc:
        raise RuntimeError(f"UAFM download failed: {exc}") from exc
    try:
        rows = parse_pdf_tables(str(dest))
    except Exception as exc:
        raise RuntimeError(f"UAFM parse failed: {exc}") from exc
    events = rows_to_events(rows, provider="uafm", source_url="dziekanat-export")
    logger.info("Collected %d UAFM events", len(events))
    return events
