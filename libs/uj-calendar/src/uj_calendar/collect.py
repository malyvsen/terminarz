"""Collect date-explicit Wykłady events across the semester window."""

import logging
import urllib.request
from collections.abc import Callable
from datetime import date, datetime

from providers_config import UjOpenConfig
from schedule_types import Event, SourceLocator

from .parsing import RawLecture, parse_day
from .venues import distance_km, match_venue

logger = logging.getLogger(__name__)

__all__ = ["WYKŁADY_URL", "collect_uj_open", "day_url", "fetch_day"]

WYKŁADY_URL = "https://www.uj.edu.pl/kalendarz/wyklady"
PROVIDER = "uj_open"
SUBJECT = "Wykład otwarty"
KIND = "lecture"


def day_url(day: date) -> str:
    return f"{WYKŁADY_URL}?day={day.strftime('%Y%m%d')}"


def fetch_day(day: date) -> str:
    url = day_url(day)
    request = urllib.request.Request(url, headers={"User-Agent": "terminarz/uj-open"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


def collect_uj_open(
    window_start: datetime,
    window_end: datetime,
    config: UjOpenConfig,
    fetch_fn: Callable[[date], str] | None = None,
) -> list[Event]:
    do_fetch = fetch_fn or fetch_day
    current = window_start.date()
    last = window_end.date()
    raw: dict[str, RawLecture] = {}
    day = current
    while day < last:
        try:
            lectures = parse_day(do_fetch(day), day_url(day))
        except Exception as exc:
            raise RuntimeError(
                f"UJ open fetch failed for {day.isoformat()}: {exc}"
            ) from exc
        for lecture in lectures:
            key = "|".join(
                (
                    lecture.title,
                    lecture.start.isoformat(),
                    lecture.end.isoformat(),
                    lecture.location,
                )
            )
            raw.setdefault(key, lecture)
        day = date.fromordinal(day.toordinal() + 1)
    events: list[Event] = []
    for lecture in raw.values():
        if lecture.end <= window_start or lecture.start >= window_end:
            continue
        venue = match_venue(lecture.location)
        if venue is not None:
            distance = distance_km(config.center, venue.coords)
            if distance > config.radius_km:
                logger.info("Dropping out-of-radius UJ event %r", lecture.location)
                continue
        else:
            logger.warning(
                "Unknown UJ venue, keeping event by default: %r", lecture.location
            )
        if not lecture.title:
            raise ValueError(f"Empty title in UJ event at {lecture.detail_url}")
        events.append(
            Event(
                provider=PROVIDER,
                title=lecture.title,
                start=lecture.start,
                end=lecture.end,
                subject=SUBJECT,
                kind=KIND,
                source=SourceLocator(url=lecture.detail_url or day_url(current)),
                location=lecture.location,
                description=lecture.description,
            )
        )
    events.sort(key=lambda event: (event.start, event.end, event.title))
    logger.info("Collected %d UJ open events", len(events))
    return events
