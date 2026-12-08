"""Mirror the Jagiellonian University public calendar as open events."""

from .collect import collect_uj_open
from .judging import Judge, Judgment, default_judge
from .mapping import (
    DEFAULT_MAX_DURATION_HOURS,
    KIND,
    PROVIDER,
    event_from_raw,
    events_from_raws,
    normalize_text,
)
from .models import RawEvent
from .scraping import (
    detail_url,
    extract_article_ids,
    listing_url,
    parse_detail,
)

__all__ = [
    "DEFAULT_MAX_DURATION_HOURS",
    "KIND",
    "PROVIDER",
    "Judge",
    "Judgment",
    "RawEvent",
    "collect_uj_open",
    "default_judge",
    "detail_url",
    "event_from_raw",
    "events_from_raws",
    "extract_article_ids",
    "listing_url",
    "normalize_text",
    "parse_detail",
]
