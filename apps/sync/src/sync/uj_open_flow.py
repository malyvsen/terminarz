"""UJ Otwarty collection: the public UJ calendar judged by the local LLM."""

import logging
from datetime import date
from pathlib import Path

from providers_config import UjOpenConfig
from schedule_types import Event
from uj_open import DetailFetcher, Judge, ListingFetcher
from uj_open import collect_uj_open as collect_from_library

logger = logging.getLogger(__name__)

__all__ = ["collect_uj_open"]


def collect_uj_open(
    start: date,
    end: date,
    state_dir: Path,
    config: UjOpenConfig,
    fetch_listing: ListingFetcher | None = None,
    fetch_detail: DetailFetcher | None = None,
    judge: Judge | None = None,
) -> list[Event]:
    events = collect_from_library(
        start,
        end,
        state_dir,
        max_duration_hours=config.max_duration_hours,
        skip_paid=config.skip_paid,
        model=config.model,
        fetch_listing=fetch_listing,
        fetch_detail=fetch_detail,
        judge=judge,
    )
    logger.info("Collected %d UJ Otwarty events", len(events))
    return events
