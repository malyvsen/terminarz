from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml
from sync import RunOptions, load_providers, run_providers
from sync.config import CmujConfig, ProvidersConfig, UafmConfig

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=ZoneInfo("Europe/Warsaw"))


def _uafm_config() -> UafmConfig:
    return UafmConfig(
        username="student1", password="secret", totp_secret="JBSWY3DPEHPK3PXP"
    )


def _event(
    title="E1",
    day="2026-12-02",
    start="08:30",
    end="10:00",
    provider="cmuj",
    group="8B",
):
    from schedule_types import Event, SourceLocator

    def moment(clock):
        hour, minute = (int(part) for part in clock.split(":"))
        year, month, day_no = (int(part) for part in day.split("-"))
        return datetime(year, month, day_no, hour, minute, tzinfo=NOW.tzinfo)

    return Event(
        provider=provider,
        title=title,
        start=moment(start),
        end=moment(end),
        group=group,
        year="IV",
        subject="Neurologia",
        kind="seminar",
        source=SourceLocator(url="https://example.test/x"),
    )


class FakeService:
    def __init__(self):
        self.calendars: dict[str, str] = {}
        self.events: dict[str, list[dict]] = {}
        self.writes = 0
        self._next = 1

    def find_calendar(self, name):
        return self.calendars.get(name)

    def create_calendar(self, name, time_zone):
        self.writes += 1
        calendar_id = f"cal{self._next}"
        self._next += 1
        self.calendars[name] = calendar_id
        self.events[calendar_id] = []
        return calendar_id

    def list_events(self, calendar_id, time_min, time_max, page_token=None):
        matching = [
            dict(item)
            for item in self.events.get(calendar_id, [])
            if item["start"]["dateTime"] < time_max
            and item["end"]["dateTime"] > time_min
        ]
        return (matching, None)

    def insert_event(self, calendar_id, body):
        self.writes += 1
        stored = dict(body)
        stored["id"] = f"ev{self._next}"
        self._next += 1
        self.events.setdefault(calendar_id, []).append(stored)
        return dict(stored)

    def patch_event(self, calendar_id, event_id, body):
        self.writes += 1
        for index, item in enumerate(self.events.get(calendar_id, [])):
            if item.get("id") == event_id:
                updated = dict(body)
                updated["id"] = event_id
                self.events[calendar_id][index] = updated
                return dict(updated)
        raise ValueError("unknown")

    def delete_event(self, calendar_id, event_id):
        self.writes += 1
        self.events[calendar_id] = [
            item for item in self.events[calendar_id] if item.get("id") != event_id
        ]


def _write_catalog(path: Path, sources: list[dict]) -> str:
    path.write_text(yaml.safe_dump({"sources": sources}), encoding="utf-8")
    return str(path)


def _source(key, academic="2026/2027", groups=("8B",), kind="neurology-rozpis"):
    return {
        "key": key,
        "url": "https://example.test/file.xlsx",
        "kind": kind,
        "academic_year": academic,
        "year": "IV",
        "subject": "Neurologia",
        "current": True,
        "groups": list(groups),
    }


def test_missing_providers_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="providers.yml"):
        load_providers(tmp_path / "missing")


def test_invalid_providers_file(tmp_path):
    path = tmp_path / "providers.yml"
    path.write_text("uafm: [unclosed\n", encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        load_providers(tmp_path)


def test_unknown_provider_error(tmp_path):
    config = ProvidersConfig(uafm=_uafm_config())
    options = RunOptions(providers=("nope",), state_dir=tmp_path, now=NOW)
    with pytest.raises(ValueError, match="uafm"):
        run_providers(config, options, service_factory=lambda d: FakeService())


def test_unknown_group_lists_known_groups(tmp_path):
    catalog = tmp_path / "catalog.yml"
    _write_catalog(catalog, [_source("a", groups=["1"])])
    config = ProvidersConfig(
        cmuj=CmujConfig(year="IV", group="99", catalog=str(catalog))
    )
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW)
    with pytest.raises(ValueError, match="known groups"):
        run_providers(
            config,
            options,
            service_factory=lambda d: FakeService(),
            cmuj_fetcher=lambda entry: tmp_path / "f.xlsx",
        )


def test_relevant_failure_aborts_before_write(tmp_path):
    catalog = tmp_path / "catalog.yml"
    _write_catalog(catalog, [_source("rel")])
    config = ProvidersConfig(
        cmuj=CmujConfig(year="IV", group="8B", catalog=str(catalog))
    )
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW)
    service = FakeService()

    def _fail(entry):
        raise OSError("network down")

    with pytest.raises(RuntimeError, match="rel"):
        run_providers(
            config,
            options,
            service_factory=lambda d: service,
            cmuj_fetcher=_fail,
        )
    assert service.writes == 0


def test_past_failure_warns_and_narrows_prune(tmp_path, caplog):
    import logging

    catalog = tmp_path / "catalog.yml"
    _write_catalog(
        catalog,
        [
            _source("good", groups=["8B"]),
            _source("old", academic="2024/2025", groups=["8B"]),
        ],
    )
    config = ProvidersConfig(
        cmuj=CmujConfig(year="IV", group="8B", catalog=str(catalog))
    )
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW)
    service = FakeService()

    def _fetch(entry):
        if entry.key == "old":
            raise OSError("gone")
        return tmp_path / "f.xlsx"

    wanted = _event(day="2026-12-02")

    def _parse(path, entry, weeks, group, subgroup, now, **kwargs):
        if entry.key == "good":
            return [wanted]
        return []

    with caplog.at_level(logging.WARNING):
        results = run_providers(
            config,
            options,
            service_factory=lambda d: service,
            cmuj_fetcher=_fetch,
            cmuj_parser=_parse,
        )
    assert any("old" in record.message for record in caplog.records)
    assert results["cmuj"].inserted == 1

    from gcal_sink.mapping import to_resource

    calendar_id = service.calendars["CMUJ"]
    stale_covered = to_resource(
        _event(title="Stale", day="2026-12-02", start="14:00", end="15:30", group="8B")
    )
    stale_covered["id"] = "ev-stale"
    stale_outside = to_resource(_event(title="Past", day="2026-11-21", group="8B"))
    stale_outside["id"] = "ev-past"
    service.events[calendar_id].extend([stale_covered, stale_outside])
    service.writes = 0
    again = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        cmuj_fetcher=_fetch,
        cmuj_parser=_parse,
    )
    assert again["cmuj"].deleted == 1
    remaining = {item["id"] for item in service.events[calendar_id]}
    assert "ev-past" in remaining
    assert "ev-stale" not in remaining


def test_dry_run_performs_no_writes(tmp_path):
    catalog = tmp_path / "catalog.yml"
    _write_catalog(catalog, [_source("rel")])
    config = ProvidersConfig(
        cmuj=CmujConfig(year="IV", group="8B", catalog=str(catalog))
    )
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW, dry_run=True)
    service = FakeService()
    results = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        cmuj_fetcher=lambda entry: tmp_path / "f.xlsx",
        cmuj_parser=lambda *a, **k: [_event()],
    )
    assert results["cmuj"].inserted == 1
    assert service.writes == 0


def test_uafm_failure_aborts(tmp_path):
    config = ProvidersConfig(uafm=_uafm_config())
    options = RunOptions(providers=("uafm",), state_dir=tmp_path, now=NOW)
    service = FakeService()

    def _fail(start, end, state_dir):
        raise RuntimeError("UAFM download failed: no network")

    with pytest.raises(RuntimeError, match="UAFM"):
        run_providers(
            config,
            options,
            service_factory=lambda d: service,
            uafm_fetcher=_fail,
        )
    assert service.writes == 0
