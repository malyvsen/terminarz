"""CMUJ collection with the relevance gate and placeholder suppression."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

from cmuj_sources import (
    Catalog,
    CatalogEntry,
    fetch,
    get_catalog,
    get_weeks,
    parse_source_file,
    parse_subgroup,
    suppress_placeholders,
)
from schedule_types import Event

logger = logging.getLogger(__name__)

__all__ = ["CmujCollection", "collect_cmuj"]


@dataclass
class CmujCollection:
    events: list[Event]
    covered_dates: set[date]


def _academic_bounds(academic_year: str) -> tuple[date, date]:
    first, second = (int(part) for part in academic_year.split("/"))
    return (date(first, 10, 1), date(second, 9, 30))


def _is_known_past(entry: CatalogEntry, window_start: datetime) -> bool:
    try:
        _, academic_end = _academic_bounds(entry.academic_year)
    except ValueError:
        return False
    return academic_end < window_start.date()


def _is_known_future(entry: CatalogEntry, window_end: datetime) -> bool:
    try:
        academic_start, _ = _academic_bounds(entry.academic_year)
    except ValueError:
        return False
    return academic_start > window_end.date()


def _trim_sem_day_starts(events: list[Event]) -> list[Event]:
    """Start SEM-day rotations when the same-day seminar ends.

    On days with both a seminar and a listed rotation the department runs
    the seminar first inside the class window, so the rotation's overlapped
    head is trimmed, never extended.
    """

    seminars = [
        event
        for event in events
        if event.kind == "seminar" and event.subject == "Okulistyka"
    ]
    by_day: dict[date, list[Event]] = {}
    for seminar in seminars:
        by_day.setdefault(seminar.start.date(), []).append(seminar)
    if not by_day:
        return events
    trimmed: list[Event] = []
    for event in events:
        candidate: Event | None = event
        if event.kind in ("rotation", "clinical") and event.subject == "Okulistyka":
            for seminar in by_day.get(event.start.date(), []):
                if (
                    seminar.start >= event.start
                    and seminar.end <= event.end
                    and seminar.end > event.start
                ):
                    candidate = (
                        replace(event, start=seminar.end)
                        if seminar.end < event.end
                        else None
                    )
                    break
        if candidate is not None:
            trimmed.append(candidate)
    return trimmed


def collect_cmuj(
    year: str,
    subgroup: str,
    window_start: datetime,
    window_end: datetime,
    now: datetime,
    state_dir: Path,
    repo_root: Path | None = None,
    catalog: Catalog | None = None,
    fetch_fn: Callable[[CatalogEntry], Path] | None = None,
    parse_fn: Callable[..., list[Event]] | None = None,
) -> CmujCollection:
    dean_group, _, _ = parse_subgroup(subgroup)
    catalog = catalog if catalog is not None else get_catalog()
    weeks = get_weeks()
    selected = catalog.current_for_group(year, dean_group)
    if not selected:
        known_groups = sorted(
            {
                item
                for entry in catalog.entries
                if entry.current
                for item in entry.groups
            }
        )
        known_years = sorted(
            {entry.year for entry in catalog.entries if entry.current and entry.year}
        )
        raise ValueError(
            f"Unknown dean group {dean_group!r} for year {year!r}; "
            f"known groups: {', '.join(known_groups)}; "
            f"known years: {', '.join(known_years)}"
        )
    root = repo_root or Path.cwd()
    cache_dir = state_dir / "downloads"
    do_fetch = fetch_fn or (lambda entry: fetch(entry, cache_dir, root))
    do_parse = parse_fn or parse_source_file
    harmonogram_entry = next(
        (item for item in selected if item.kind == "okulistyka"), None
    )
    harmonogram_local: str | None = None
    if harmonogram_entry is not None and any(
        item.kind == "okulistyka-seminaria" for item in selected
    ):
        try:
            harmonogram_local = str(do_fetch(harmonogram_entry))
        except Exception as exc:
            logger.warning(
                "Seminaria will fall back to label proximity: %s prefetch failed: %s",
                harmonogram_entry.key,
                exc,
            )
    events: list[Event] = []
    covered_dates: set[date] = set()
    for entry in selected:
        if _is_known_future(entry, window_end):
            logger.info("Skipping future source %s", entry.key)
            continue
        try:
            if harmonogram_entry is not None and entry.key == harmonogram_entry.key:
                local = harmonogram_local or str(do_fetch(entry))
            else:
                local = str(do_fetch(entry))
        except Exception as exc:
            if _is_known_past(entry, window_start):
                logger.warning("Skipping past source %s: %s", entry.key, exc)
                continue
            raise RuntimeError(f"CMUJ fetch failed for {entry.key}: {exc}") from exc
        try:
            if entry.kind == "okulistyka-seminaria" and harmonogram_local is not None:
                parsed = do_parse(
                    local,
                    entry,
                    weeks,
                    dean_group,
                    subgroup,
                    now,
                    okulistyka_harmonogram_path=harmonogram_local,
                )
            else:
                parsed = do_parse(local, entry, weeks, dean_group, subgroup, now)
        except Exception as exc:
            if _is_known_past(entry, window_start):
                logger.warning("Skipping past source %s: %s", entry.key, exc)
                continue
            raise RuntimeError(f"CMUJ parse failed for {entry.key}: {exc}") from exc
        events.extend(parsed)
        covered_dates.update(event.start.date() for event in parsed)
    placeholders = [
        event
        for event in events
        if event.source.table == "rotation-matrix" and event.kind == "block"
    ]
    details = [event for event in events if event not in placeholders]
    details = _trim_sem_day_starts(details)
    merged = suppress_placeholders(placeholders, details) + details
    logger.info("Collected %d CMUJ events", len(merged))
    return CmujCollection(merged, covered_dates)
