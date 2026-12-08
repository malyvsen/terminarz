"""UJ open lectures collection with the venue radius gate."""

import logging
from collections.abc import Callable
from datetime import date, datetime

from providers_config import UjOpenConfig
from schedule_types import Event
from uj_calendar import collect_uj_open as _lib_collect

logger = logging.getLogger(__name__)

__all__ = ["collect_uj_open"]


def collect_uj_open(
    config: UjOpenConfig,
    window_start: datetime,
    window_end: datetime,
    fetch_fn: Callable[[date], str] | None = None,
) -> list[Event]:
    try:
        events = _lib_collect(window_start, window_end, config, fetch_fn=fetch_fn)
    except RuntimeError as exc:
        raise RuntimeError(f"UJ open collection failed: {exc}") from exc
    except ValueError as exc:
        raise RuntimeError(f"UJ open parse failed: {exc}") from exc
    logger.info("Collected %d UJ open events", len(events))
    return events
