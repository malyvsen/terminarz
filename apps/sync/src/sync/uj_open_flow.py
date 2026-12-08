"""UJ Otwarty collection: the public UJ calendar judged by the local LLM."""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from providers_config import UjOpenConfig
from schedule_types import Event
from uj_open import Judge
from uj_open import collect_uj_open as collect_library

logger = logging.getLogger(__name__)

__all__ = ["collect_ujopen"]


def collect_ujopen(
    config: UjOpenConfig,
    window_start: datetime,
    window_end: datetime,
    state_dir: Path,
    fetch_listing: Callable[[date], str] | None = None,
    fetch_detail: Callable[[str], str] | None = None,
    judge: Judge | None = None,
) -> list[Event]:
    events = collect_library(
        window_start.date(),
        (window_end - timedelta(days=1)).date(),
        max_duration_hours=config.max_duration_hours,
        skip_paid=config.skip_paid,
        model=config.model,
        state_dir=state_dir,
        fetch_listing=fetch_listing,
        fetch_detail=fetch_detail,
        judge=judge,
    )
    logger.info("Collected %d UJ Otwarty events", len(events))
    return events
