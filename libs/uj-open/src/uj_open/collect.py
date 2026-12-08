"""Weekly listing sweep plus judged mapping into `Event`s."""

import logging
from datetime import date as Date
from datetime import timedelta
from pathlib import Path

from schedule_types import Event

from .judging import (
    DEFAULT_MODEL,
    JUDGMENT_CACHE_FILENAME,
    Judge,
    events_for_judged,
    load_cache,
    resolve_judgment,
    save_cache,
)
from .mapping import DEFAULT_MAX_DURATION_HOURS
from .scraping import (
    DetailFetcher,
    ListingFetcher,
    detail_url,
    extract_article_ids,
    fetch_detail_html,
    fetch_listing_html,
    parse_detail,
)

logger = logging.getLogger(__name__)

__all__ = ["collect_uj_open"]


def collect_uj_open(
    start: Date,
    end: Date,
    state_dir: Path,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
    skip_paid: bool = True,
    model: str = DEFAULT_MODEL,
    fetch_listing: ListingFetcher | None = None,
    fetch_detail: DetailFetcher | None = None,
    judge: Judge | None = None,
) -> list[Event]:
    do_list = fetch_listing or fetch_listing_html
    do_detail = fetch_detail or fetch_detail_html
    cache_path = state_dir / JUDGMENT_CACHE_FILENAME
    cache = load_cache(cache_path)
    events: list[Event] = []
    for article_id in _sweep_ids(start, end, do_list):
        raw = parse_detail(article_id, detail_url(article_id), do_detail(article_id))
        judgment = resolve_judgment(raw, cache, judge, model)
        events.extend(
            events_for_judged(raw, judgment, start, end, max_duration_hours, skip_paid)
        )
    if cache:
        save_cache(cache_path, cache)
    logger.info("Collected %d UJ Otwarty events", len(events))
    return events


def _sweep_ids(start: Date, end: Date, fetch_listing: ListingFetcher) -> list[str]:
    found: set[str] = set()
    day = start
    while day <= end:
        found |= extract_article_ids(fetch_listing(day))
        day += timedelta(days=7)
    return sorted(found)
