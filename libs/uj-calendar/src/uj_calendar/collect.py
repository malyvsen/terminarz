"""Collect date-explicit Wykłady events across the semester window."""

import logging
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timedelta

from providers_config import UjOpenConfig
from schedule_types import Event, SourceLocator

from .parsing import RawLecture, parse_day
from .venues import distance_km, match_venue

logger = logging.getLogger(__name__)

__all__ = ["WYKŁADY_URL", "collect_events", "day_url", "fetch_day"]

WYKŁADY_URL = "https://www.uj.edu.pl/kalendarz/wyklady"
PROVIDER = "uj_open"
SUBJECT = "Wykład otwarty"
KIND = "lecture"


def collect_events(
    window_start: datetime,
    window_end: datetime,
    config: UjOpenConfig,
    fetch_fn: Callable[[date], str] | None = None,
) -> list[Event]:
    do_fetch = fetch_fn or fetch_day
    raw: dict[str, tuple[date, RawLecture]] = {}
    day = window_start.date()
    last = window_end.date()
    while day < last:
        try:
            page = do_fetch(day)
        except Exception as exc:
            raise RuntimeError(f"fetch failed for {day.isoformat()}: {exc}") from exc
        for lecture in parse_day(page, day_url(day)):
            raw.setdefault(_lecture_key(lecture), (day, lecture))
        day += timedelta(days=1)
    events: list[Event] = []
    for origin, lecture in raw.values():
        if lecture.end <= window_start or lecture.start >= window_end:
            continue
        if not lecture.title:
            raise ValueError(f"Empty title in UJ event at {lecture.detail_url}")
        venue = match_venue(lecture.location)
        if venue is not None:
            if distance_km(config.center, venue.coords) > config.radius_km:
                logger.info("Dropping out-of-radius UJ event %r", lecture.location)
                continue
        else:
            logger.warning(
                "Unknown UJ venue, keeping event by default: %r", lecture.location
            )
        events.append(
            Event(
                provider=PROVIDER,
                title=lecture.title,
                start=lecture.start,
                end=lecture.end,
                subject=SUBJECT,
                kind=KIND,
                source=SourceLocator(url=lecture.detail_url or day_url(origin)),
                location=lecture.location,
                description=lecture.description,
            )
        )
    events.sort(key=lambda event: (event.start, event.end, event.title))
    return events


def _lecture_key(lecture: RawLecture) -> str:
    return "|".join(
        (
            lecture.title,
            lecture.start.isoformat(),
            lecture.end.isoformat(),
            lecture.location,
        )
    )


def day_url(day: date) -> str:
    return f"{WYKŁADY_URL}?day={day.strftime('%Y%m%d')}"


def fetch_day(day: date) -> str:
    url = day_url(day)
    request = urllib.request.Request(url, headers={"User-Agent": "terminarz/uj-open"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")
