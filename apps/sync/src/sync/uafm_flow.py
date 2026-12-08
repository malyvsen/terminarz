"""UAFM collection: download the iCal export, parse it, map to events."""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

from providers_config import UafmConfig
from schedule_types import Event
from uafm_timetable import (
    Credentials,
    events_from_grid,
    events_from_ical,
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
    fetcher: Callable[[date, date, Path], list[Event]] | None = None,
    group_fetcher: Callable[[date, date, int], list[Event]] | None = None,
) -> list[Event]:
    if fetcher is not None:
        personal = fetcher(start, end, state_dir)
    else:
        personal = _download_personal(start, end, state_dir, uafm_config)
    if uafm_config.group_plan_id is None:
        return personal
    group_id = uafm_config.group_plan_id
    try:
        if group_fetcher is not None:
            group_events = group_fetcher(start, end, group_id)
        else:
            from uafm_timetable import fetch_group_grid

            credentials = Credentials(
                username=uafm_config.username,
                password=uafm_config.password,
                totp_secret=uafm_config.totp_secret,
                otp_device=uafm_config.otp_device,
            )
            group_events = events_from_grid(
                fetch_group_grid(start, end, group_id, credentials), group_id
            )
    except Exception as exc:
        raise RuntimeError(f"UAFM group plan fetch failed: {exc}") from exc
    merged = merge_personal_and_group(personal, group_events)
    logger.info(
        "Collected %d UAFM events (%d group-only)",
        len(merged),
        len(merged) - len(personal),
    )
    return merged


def _download_personal(
    start: date, end: date, state_dir: Path, uafm_config: UafmConfig
) -> list[Event]:
    from uafm_timetable import fetch_timetable_ical

    dest = state_dir / "downloads" / "uafm-timetable.ics"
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
    events = events_from_ical(records)
    logger.info("Collected %d UAFM events", len(events))
    return events
