"""Update-in-place sync with coverage-scoped prune and dry-run preview."""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from schedule_types import Event, content_hash, ensure_aware, now_warsaw, stable_id

from .auth import ensure_calendar
from .mapping import (
    TIME_ZONE,
    is_owned,
    owned_provider,
    owned_stable_id,
    to_resource,
)

logger = logging.getLogger(__name__)

__all__ = ["SyncResult", "sync_events"]


@dataclass(frozen=True)
class SyncResult:
    inserted: int
    updated: int
    deleted: int


def _parse_moment(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _resource_start(resource: dict) -> str | None:
    start = resource.get("start", {}).get("dateTime")
    return start if isinstance(start, str) else None


def _resource_hash(resource: dict) -> str | None:
    hashed = (
        resource.get("extendedProperties", {})
        .get("private", {})
        .get("terminarz_content_hash")
    )
    return hashed if isinstance(hashed, str) else None


def _resource_end(resource: dict) -> datetime | None:
    end = resource.get("end", {})
    raw = end.get("dateTime")
    if isinstance(raw, str):
        return _parse_moment(raw)
    return None


def _format_moment(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M")


def _format_moment_string(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    return _format_moment(parsed)


def _describe(event: Event) -> str:
    return f"{_format_moment(event.start)}: {event.title}"


def _describe_resource(resource: dict) -> str:
    fallback = owned_stable_id(resource) or "unknown"
    start = _resource_start(resource)
    summary = resource.get("summary")
    start_part = _format_moment_string(start) if start is not None else fallback
    summary_part = summary if isinstance(summary, str) and summary else fallback
    return f"{start_part}: {summary_part}"


def _log_change(dry_run: bool, past: str, would: str, detail: str) -> None:
    if dry_run:
        logger.info("Would %s on %s", would, detail)
    else:
        logger.info("%s on %s", past, detail)


def _list_all(service, calendar_id: str, time_min: str, time_max: str) -> list[dict]:
    items: list[dict] = []
    page_token: str | None = None
    while True:
        batch, page_token = service.list_events(
            calendar_id, time_min, time_max, page_token
        )
        items.extend(batch)
        if not page_token:
            return items


def sync_events(
    service,
    calendar_name: str,
    provider: str,
    wanted: Iterable[Event],
    window_start: datetime,
    window_end: datetime,
    dry_run: bool = False,
    now: datetime | None = None,
    prune: bool = True,
    prune_filter: Callable[[dict], bool] | None = None,
) -> SyncResult:
    wanted_events = list(wanted)
    for event in wanted_events:
        if event.provider != provider:
            raise ValueError(f"event provider {event.provider} != {provider}")
    wanted_by_stable: dict[str, Event] = {}
    for event in wanted_events:
        wanted_by_stable.setdefault(stable_id(event), event)
    wanted_events = list(wanted_by_stable.values())
    moment = ensure_aware(now) if now is not None else now_warsaw()
    ensure_aware(window_start)
    ensure_aware(window_end)

    calendar_id = ensure_calendar(service, calendar_name, TIME_ZONE, dry_run)
    if calendar_id is None:
        total = len(wanted_events)
        logger.info("Dry run: would insert %d events", total)
        return SyncResult(inserted=total, updated=0, deleted=0)

    list_start = min([window_start, *(e.start for e in wanted_events)])
    list_end = max([window_end, *(e.end for e in wanted_events)])
    time_min = list_start.isoformat()
    time_max = list_end.isoformat()
    owned = [
        r for r in _list_all(service, calendar_id, time_min, time_max) if is_owned(r)
    ]

    owned_by_stable: dict[str, dict] = {}
    duplicate_extra_ids: set[str] = set()
    owned_by_start_hash: dict[tuple[str, str], dict] = {}
    for resource in owned:
        sid = owned_stable_id(resource)
        if sid is not None:
            if sid in owned_by_stable:
                resource_id = resource.get("id")
                if isinstance(resource_id, str):
                    duplicate_extra_ids.add(resource_id)
            else:
                owned_by_stable[sid] = resource
        start = _resource_start(resource)
        hashed = _resource_hash(resource)
        if start is not None and hashed is not None:
            owned_by_start_hash.setdefault((start, hashed), resource)

    inserted = 0
    updated = 0
    matched_ids: set[str] = set()
    wanted_sids: set[str] = set()

    for event in wanted_events:
        sid = stable_id(event)
        hashed = content_hash(event)
        wanted_sids.add(sid)
        existing = owned_by_stable.get(sid)
        if existing is not None:
            if _resource_hash(existing) != hashed:
                if not dry_run:
                    service.patch_event(calendar_id, existing["id"], to_resource(event))
                updated += 1
                _log_change(dry_run, "Patched", "patch", _describe(event))
            resource_id = existing.get("id")
            if isinstance(resource_id, str):
                matched_ids.add(resource_id)
            continue
        fallback = owned_by_start_hash.get((event.start.isoformat(), hashed))
        if fallback is not None and owned_provider(fallback) == provider:
            fallback_id = fallback.get("id")
            if isinstance(fallback_id, str):
                matched_ids.add(fallback_id)
                if not dry_run:
                    service.patch_event(calendar_id, fallback_id, to_resource(event))
                updated += 1
                _log_change(
                    dry_run,
                    "Migrated identity",
                    "migrate identity",
                    _describe(event),
                )
                continue
        if not dry_run:
            service.insert_event(calendar_id, to_resource(event))
        inserted += 1
        _log_change(dry_run, "Inserted", "insert", _describe(event))

    deleted = 0
    if prune:
        for resource in owned:
            if owned_provider(resource) != provider:
                continue
            resource_id = resource.get("id")
            if isinstance(resource_id, str) and resource_id in matched_ids:
                continue
            is_duplicate_extra = (
                isinstance(resource_id, str) and resource_id in duplicate_extra_ids
            )
            if owned_stable_id(resource) in wanted_sids and not is_duplicate_extra:
                continue
            if prune_filter is not None and not prune_filter(resource):
                continue
            end = _resource_end(resource)
            if end is None or end <= moment:
                continue
            if not dry_run and isinstance(resource_id, str):
                service.delete_event(calendar_id, resource_id)
            deleted += 1
            _log_change(dry_run, "Deleted", "delete", _describe_resource(resource))

    return SyncResult(inserted=inserted, updated=updated, deleted=deleted)
