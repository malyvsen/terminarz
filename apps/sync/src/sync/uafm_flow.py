"""UAFM collection: download the iCal export, parse it, map to events."""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

from providers_config import UafmConfig
from schedule_types import Event
from uafm_timetable import Credentials, events_from_ical, parse_ical

logger = logging.getLogger(__name__)

__all__ = ["collect_uafm"]


def collect_uafm(
    start: date,
    end: date,
    state_dir: Path,
    uafm_config: UafmConfig,
    fetcher: Callable[[date, date, Path], list[Event]] | None = None,
) -> list[Event]:
    if fetcher is not None:
        return fetcher(start, end, state_dir)
    from uafm_timetable import fetch_timetable_ical

    dest = state_dir / "downloads" / "uafm-timetable.ics"
    dest.parent.mkdir(parents=True, exist_ok=True)
    credentials = Credentials(
        username=uafm_config.username,
        password=uafm_config.password,
        totp_secret=uafm_config.totp_secret,
        otp_device=uafm_config.otp_device,
    )
    try:
        fetch_timetable_ical(start, end, dest, credentials=credentials)
    except Exception as exc:
        raise RuntimeError(f"UAFM download failed: {exc}") from exc
    try:
        records = parse_ical(dest.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"UAFM parse failed: {exc}") from exc
    events = events_from_ical(records, provider="uafm", source_url="dziekanat-export")
    logger.info("Collected %d UAFM events", len(events))
    return events
