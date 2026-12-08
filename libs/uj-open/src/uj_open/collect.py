"""Weekly listing sweep plus judged mapping into `Event`s."""

import logging
from datetime import date as Date
from datetime import timedelta
from pathlib import Path

from schedule_types import Event

from .judging import (
    DEFAULT_MODEL,
    Judge,
    Judgment,
    default_cache_path,
    events_for_judged,
    load_cache,
    resolve_judgment,
)
from .mapping import DEFAULT_MAX_DURATION_HOURS
from .models import RawEvent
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


def _sweep_ids(start: Date, end: Date, fetch_listing: ListingFetcher) -> list[str]:
    found: set[str] = set()
    day = start
    while day <= end:
        found |= extract_article_ids(fetch_listing(day))
        day += timedelta(days=7)
    return sorted(found)


def _judged_events(
    raw: RawEvent,
    judgment: Judgment,
    window_start: Date,
    window_end: Date,
    max_duration_hours: float,
    skip_paid: bool,
) -> list[Event]:
    try:
        return events_for_judged(
            raw, judgment, window_start, window_end, max_duration_hours, skip_paid
        )
    except ValueError:
        logger.warning(
            "Falling back to single occurrence for UJ article %s", raw.article_id
        )
        from .mapping import event_from_raw

        event = event_from_raw(raw, max_duration_hours)
        return [event] if event is not None else []


def collect_uj_open(
    start: Date,
    end: Date,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
    skip_paid: bool = True,
    model: str = DEFAULT_MODEL,
    state_dir: Path | str | None = None,
    fetch_listing: ListingFetcher | None = None,
    fetch_detail: DetailFetcher | None = None,
    judge: Judge | None = None,
) -> list[Event]:
    do_list = fetch_listing or fetch_listing_html
    do_detail = fetch_detail or fetch_detail_html
    cache_path = default_cache_path(state_dir) if state_dir is not None else None
    cache = load_cache(cache_path) if cache_path is not None else {}
    events: list[Event] = []
    for article_id in _sweep_ids(start, end, do_list):
        raw = parse_detail(article_id, detail_url(article_id), do_detail(article_id))
        judgment = resolve_judgment(raw, model, cache, cache_path, judge)
        events.extend(
            _judged_events(raw, judgment, start, end, max_duration_hours, skip_paid)
        )
    logger.info("Collected %d UJ Otwarty events", len(events))
    return events
