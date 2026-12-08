"""UJ open lectures collection from the central UJ calendar."""

import logging
from collections.abc import Callable
from datetime import date, datetime

from providers_config import UjOpenConfig
from schedule_types import Event
from uj_calendar import collect_events

logger = logging.getLogger(__name__)

__all__ = ["collect_uj_open"]


def collect_uj_open(
    config: UjOpenConfig,
    window_start: datetime,
    window_end: datetime,
    fetch_fn: Callable[[date], str] | None = None,
) -> list[Event]:
    try:
        events = collect_events(window_start, window_end, config, fetch_fn=fetch_fn)
    except ValueError as exc:
        raise RuntimeError(f"UJ open parse failed: {exc}") from exc
    except Exception as exc:
        raise RuntimeError(f"UJ open collection failed: {exc}") from exc
    logger.info("Collected %d UJ open events", len(events))
    return events
