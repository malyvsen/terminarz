"""Provider orchestration: collect everything before writing anything."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from cmuj_sources import Catalog, CatalogEntry, TeachingWeeks
from gcal_sink import SyncResult, sync_events
from providers_config import ProvidersConfig
from schedule_types import (
    Event,
    OverrideRule,
    apply_overrides,
    ensure_aware,
    now_warsaw,
    resolve_semester_window,
    to_warsaw,
)

from .cmuj_flow import collect_cmuj
from .uafm_flow import collect_uafm
from .uj_open_flow import collect_uj_open

logger = logging.getLogger(__name__)

__all__ = ["RunOptions", "run_providers"]


@dataclass(frozen=True)
class RunOptions:
    providers: tuple[str, ...] | None = None
    dry_run: bool = False
    calendar_id: str | None = None
    state_dir: Path = Path(".state")
    now: datetime | None = None


@dataclass(frozen=True)
class _Collected:
    calendar: str
    events: list[Event]
    window_start: datetime
    window_end: datetime
    prune_filter: Callable[[dict], bool] | None = None


def _prune_to_dates(dates: frozenset[date]) -> Callable[[dict], bool]:
    def _covered(resource: dict) -> bool:
        start = (resource.get("start") or {}).get("dateTime") or ""
        try:
            day = datetime.fromisoformat(start.replace("Z", "+00:00")).date()
        except ValueError:
            return False
        return day in dates

    return _covered


def _with_overrides(
    provider: str, wanted: _Collected, rules: tuple[OverrideRule, ...]
) -> _Collected:
    if not rules:
        return wanted
    before = len(wanted.events)
    events = apply_overrides(wanted.events, rules, provider)
    prune_filter = wanted.prune_filter
    if provider == "cmuj":
        prune_filter = _prune_to_dates(
            frozenset(to_warsaw(event.start).date() for event in events)
        )
    logger.info(
        "%s: applied %d overrides (%d -> %d events)",
        provider,
        len(rules),
        before,
        len(events),
    )
    return _Collected(
        wanted.calendar,
        events,
        wanted.window_start,
        wanted.window_end,
        prune_filter,
    )


class _OverrideService:
    """Route calendar provisioning to a fixed ID without extra writes."""

    def __init__(self, inner, calendar_id: str) -> None:
        self._inner = inner
        self._calendar_id = calendar_id

    def find_calendar(self, name: str) -> str | None:
        _ = name
        return self._calendar_id

    def create_calendar(self, name: str, time_zone: str) -> str:
        _ = name, time_zone
        return self._calendar_id

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


def _log_provider_section(provider: str) -> None:
    logger.info("")
    logger.info("--- %s ---", provider)


def run_providers(
    config: ProvidersConfig,
    options: RunOptions,
    service_factory: Callable[[Path], object] | None = None,
    uafm_fetcher: Callable[[date, date, Path], list[Event]] | None = None,
    cmuj_fetcher: Callable[[CatalogEntry], Path] | None = None,
    cmuj_parser: Callable[
        [str, CatalogEntry, TeachingWeeks, str, str | None, datetime], list[Event]
    ]
    | None = None,
    cmuj_catalog: Catalog | None = None,
    uj_open_fetcher: Callable[[date, date, Path], list[Event]] | None = None,
) -> dict[str, SyncResult]:
    selected = list(options.providers) if options.providers else config.ids()
    known = config.ids()
    for provider in selected:
        if provider not in known:
            raise ValueError(
                f"Unknown provider {provider!r}; configured providers: "
                + ", ".join(known)
            )
    moment = ensure_aware(options.now) if options.now is not None else now_warsaw()
    window_start, window_end = resolve_semester_window(moment)

    collected: dict[str, _Collected] = {}
    for provider in selected:
        _log_provider_section(provider)
        if provider == "uafm":
            assert config.uafm is not None
            if uafm_fetcher is not None:
                events = uafm_fetcher(
                    window_start.date(),
                    (window_end - timedelta(days=1)).date(),
                    options.state_dir,
                )
            else:
                events = collect_uafm(
                    window_start.date(),
                    (window_end - timedelta(days=1)).date(),
                    options.state_dir,
                    config.uafm,
                )
            collected[provider] = _Collected(
                config.uafm.calendar, events, window_start, window_end
            )
        elif provider == "cmuj":
            assert config.cmuj is not None
            collection = collect_cmuj(
                config.cmuj.year,
                config.cmuj.subgroup,
                window_start,
                window_end,
                moment,
                options.state_dir,
                catalog=cmuj_catalog,
                fetch_fn=cmuj_fetcher,
                parse_fn=cmuj_parser,
            )
            collected[provider] = _Collected(
                config.cmuj.calendar,
                collection.events,
                window_start,
                window_end,
                _prune_to_dates(frozenset(collection.covered_dates)),
            )
        elif provider == "uj-open":
            assert config.uj_open is not None
            if uj_open_fetcher is not None:
                events = uj_open_fetcher(
                    window_start.date(),
                    (window_end - timedelta(days=1)).date(),
                    options.state_dir,
                )
            else:
                events = collect_uj_open(
                    window_start.date(),
                    (window_end - timedelta(days=1)).date(),
                    options.state_dir,
                    config.uj_open,
                )
            collected[provider] = _Collected(
                config.uj_open.calendar, events, window_start, window_end
            )
        else:
            raise ValueError(f"Unknown provider {provider!r}")

    make_service = service_factory
    if make_service is None:
        from gcal_sink import load_service

        make_service = load_service
    for provider, wanted in collected.items():
        collected[provider] = _with_overrides(
            provider, wanted, config.overrides_for(provider)
        )
    results: dict[str, SyncResult] = {}
    for provider in selected:
        _log_provider_section(provider)
        wanted = collected[provider]
        service = make_service(options.state_dir)
        if options.calendar_id is not None:
            service = _OverrideService(service, options.calendar_id)
        result = sync_events(
            service,
            wanted.calendar,
            provider,
            wanted.events,
            wanted.window_start,
            wanted.window_end,
            dry_run=options.dry_run,
            now=moment,
            prune_filter=wanted.prune_filter,
        )
        results[provider] = result
        insert, update, delete = (
            ("would insert", "would update", "would delete")
            if options.dry_run
            else ("inserted", "updated", "deleted")
        )
        logger.info(
            "%s: %s %d, %s %d, %s %d",
            provider,
            insert,
            result.inserted,
            update,
            result.updated,
            delete,
            result.deleted,
        )
    return results
