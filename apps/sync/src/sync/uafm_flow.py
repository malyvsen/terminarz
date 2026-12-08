"""UAFM collection from the group-plan grid."""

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
    fetch_group_grid,
)

logger = logging.getLogger(__name__)

__all__ = ["collect_uafm"]


def collect_uafm(
    start: date,
    end: date,
    state_dir: Path,
    uafm_config: UafmConfig,
    group_fetcher: Callable[[date, date], list[GroupGridRow]] | None = None,
) -> list[Event]:
    _ = state_dir
    try:
        if group_fetcher is not None:
            rows = group_fetcher(start, end)
        else:
            rows = fetch_group_grid(start, end, _credentials(uafm_config))
    except Exception as exc:
        raise RuntimeError(f"UAFM group plan fetch failed: {exc}") from exc
    events = events_from_grid(rows)
    logger.info("Collected %d UAFM events", len(events))
    return events


def _credentials(uafm_config: UafmConfig) -> Credentials:
    return Credentials(
        username=uafm_config.username,
        password=uafm_config.password,
        totp_secret=uafm_config.totp_secret,
        otp_device=uafm_config.otp_device,
    )
