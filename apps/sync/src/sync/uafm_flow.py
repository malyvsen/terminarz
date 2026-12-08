"""UAFM collection: personal iCal export merged with the year-group plan grid."""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

from providers_config import UafmConfig
from schedule_types import Event
from uafm_timetable import (
    Credentials,
    GroupGridRow,
    events_from_grid,
    events_from_ical,
    fetch_group_grid,
    fetch_timetable_ical,
    merge_personal_and_group,
    parse_ical,
)

logger = logging.getLogger(__name__)

__all__ = ["collect_uafm"]


def collect_uafm(
    start: date,
    end: date,
    state_dir: Path,
    uafm_config: UafmConfig,
    personal_fetcher: Callable[[date, date, Path], list[Event]] | None = None,
    group_fetcher: Callable[[date, date, int], list[GroupGridRow]] | None = None,
) -> list[Event]:
    if personal_fetcher is not None:
        personal = personal_fetcher(start, end, state_dir)
    else:
        personal = _download_personal(start, end, state_dir, uafm_config)
    if uafm_config.group_plan_id is None:
        return personal
    group_id = uafm_config.group_plan_id
    try:
        if group_fetcher is not None:
            rows = group_fetcher(start, end, group_id)
        else:
            rows = fetch_group_grid(start, end, group_id, _credentials(uafm_config))
    except Exception as exc:
        raise RuntimeError(f"UAFM group plan fetch failed: {exc}") from exc
    merged = merge_personal_and_group(personal, events_from_grid(rows, group_id))
    logger.info(
        "Collected %d UAFM events (%d group-only)",
        len(merged),
        len(merged) - len(personal),
    )
    return merged


def _credentials(uafm_config: UafmConfig) -> Credentials:
    return Credentials(
        username=uafm_config.username,
        password=uafm_config.password,
        totp_secret=uafm_config.totp_secret,
        otp_device=uafm_config.otp_device,
    )


def _download_personal(
    start: date, end: date, state_dir: Path, uafm_config: UafmConfig
) -> list[Event]:
    dest = state_dir / "downloads" / "uafm-timetable.ics"
    credentials = _credentials(uafm_config)
    try:
        fetch_timetable_ical(start, end, dest, credentials=credentials)
    except Exception as exc:
        raise RuntimeError(f"UAFM download failed: {exc}") from exc
    try:
        records = parse_ical(dest.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"UAFM parse failed: {exc}") from exc
    events = events_from_ical(records)
    logger.info("Collected %d UAFM events", len(events))
    return events
