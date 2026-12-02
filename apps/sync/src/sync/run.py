"""Provider orchestration: collect everything before writing anything."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from gcal_sink import SyncResult, sync_events
from schedule_types import Event, ensure_aware, now_warsaw, resolve_semester_window

from .cmuj_flow import CmujCollection, collect_cmuj
from .config import ProvidersConfig
from .uafm_flow import collect_uafm

logger = logging.getLogger(__name__)

__all__ = ["RunOptions", "run_providers"]


@dataclass(frozen=True)
class RunOptions:
    providers: tuple[str, ...] | None = None
    dry_run: bool = False
    calendar_id: str | None = None
    semester_start: date | None = None
    semester_end: date | None = None
    state_dir: Path = Path(".state")
    now: datetime | None = None


def _window(
    today: datetime,
    explicit_start: date | None,
    explicit_end: date | None,
    config_start: date | None,
    config_end: date | None,
) -> tuple[datetime, datetime]:
    start = explicit_start or config_start
    end = explicit_end or config_end
    return resolve_semester_window(today, start, end)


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

    def list_events(
        self, calendar_id: str, time_min: str, time_max: str, page_token=None
    ):
        return self._inner.list_events(calendar_id, time_min, time_max, page_token)

    def insert_event(self, calendar_id: str, body: dict) -> dict:
        return self._inner.insert_event(calendar_id, body)

    def patch_event(self, calendar_id: str, event_id: str, body: dict) -> dict:
        return self._inner.patch_event(calendar_id, event_id, body)

    def delete_event(self, calendar_id: str, event_id: str) -> None:
        return self._inner.delete_event(calendar_id, event_id)


def run_providers(
    config: ProvidersConfig,
    options: RunOptions,
    service_factory: Callable[[Path], object] | None = None,
    uafm_fetcher=None,
    cmuj_fetcher=None,
    cmuj_parser=None,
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

    collected: dict[str, tuple[str, list[Event], Callable[[dict], bool] | None]] = {}
    for provider in selected:
        if provider == "uafm":
            assert config.uafm is not None
            window = _window(
                moment,
                options.semester_start,
                options.semester_end,
                config.uafm.semester_start,
                config.uafm.semester_end,
            )
            events = collect_uafm(
                window[0].date(),
                (window[1] - timedelta(days=1)).date(),
                options.state_dir,
                moment,
                fetcher=uafm_fetcher,
            )
            collected[provider] = (config.uafm.calendar, events, None)
        elif provider == "cmuj":
            assert config.cmuj is not None
            window = _window(
                moment, options.semester_start, options.semester_end, None, None
            )
            collection = collect_cmuj(
                config.cmuj.year,
                config.cmuj.group,
                config.cmuj.subgroup,
                window[0],
                window[1],
                moment,
                options.state_dir,
                catalog_path=config.cmuj.catalog,
                fetch_fn=cmuj_fetcher,
                parse_fn=cmuj_parser,
            )
            assert isinstance(collection, CmujCollection)
            prune_dates = set(collection.covered_dates)

            def _prune(resource: dict, _dates=frozenset(prune_dates)) -> bool:
                start = (resource.get("start") or {}).get("dateTime") or ""
                try:
                    day = datetime.fromisoformat(start.replace("Z", "+00:00")).date()
                except ValueError:
                    return False
                return day in _dates

            collected[provider] = (config.cmuj.calendar, collection.events, _prune)
        else:
            raise ValueError(f"Unknown provider {provider!r}")

    make_service = service_factory
    if make_service is None:
        from gcal_sink import load_service

        make_service = load_service
    results: dict[str, SyncResult] = {}
    for provider in selected:
        calendar_name, events, prune_filter = collected[provider]
        window = _window(
            moment,
            options.semester_start,
            options.semester_end,
            config.uafm.semester_start if provider == "uafm" and config.uafm else None,
            config.uafm.semester_end if provider == "uafm" and config.uafm else None,
        )
        service = make_service(options.state_dir)
        if options.calendar_id is not None:
            service = _OverrideService(service, options.calendar_id)
        result = sync_events(
            service,
            calendar_name,
            provider,
            events,
            window[0],
            window[1],
            dry_run=options.dry_run,
            now=moment,
            prune_filter=prune_filter,
        )
        results[provider] = result
        logger.info(
            "%s: inserted %d, updated %d, deleted %d",
            provider,
            result.inserted,
            result.updated,
            result.deleted,
        )
        print(
            f"{provider}: inserted {result.inserted}, "
            f"updated {result.updated}, deleted {result.deleted}"
        )
    return results
