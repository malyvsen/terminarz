"""Weekly listing sweep plus deterministic mapping into `Event`s."""

import logging
from datetime import date as Date
from datetime import timedelta

from schedule_types import Event

from .judging import Judge, Judgment, default_judge
from .mapping import DEFAULT_MAX_DURATION_HOURS, event_from_raw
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
    max_duration_hours: float,
) -> list[Event]:
    if judgment.recurring:
        logger.warning(
            "Falling back to single occurrence for recurring UJ article %s",
            raw.article_id,
        )
    event = event_from_raw(raw, max_duration_hours)
    return [event] if event is not None else []


def collect_uj_open(
    start: Date,
    end: Date,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
    fetch_listing: ListingFetcher | None = None,
    fetch_detail: DetailFetcher | None = None,
    judge: Judge | None = None,
) -> list[Event]:
    do_list = fetch_listing or fetch_listing_html
    do_detail = fetch_detail or fetch_detail_html
    do_judge = judge or default_judge
    events: list[Event] = []
    for article_id in _sweep_ids(start, end, do_list):
        raw = parse_detail(article_id, detail_url(article_id), do_detail(article_id))
        events.extend(_judged_events(raw, do_judge(raw), max_duration_hours))
    logger.info("Collected %d UJ Otwarty events", len(events))
    return events
