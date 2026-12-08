import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from cmuj_sources import Catalog, CatalogEntry, Kind, get_catalog
from providers_config import (
    CmujConfig,
    ProvidersConfig,
    UafmConfig,
    UjOpenConfig,
    load_providers,
)
from schedule_types import Event, SourceLocator
from sync import RunOptions, run_providers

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
    subject="Neurologia",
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
        subject=subject,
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


def _catalog_entry(
    key: str,
    academic: str = "2026/2027",
    groups: tuple[str, ...] = ("8",),
    kind: Kind = "neurology-rozpis",
) -> CatalogEntry:
    return CatalogEntry(
        key=key,
        url="https://example.test/file.xlsx",
        kind=kind,
        academic_year=academic,
        subject="Neurologia",
        current=True,
        groups=groups,
    )


def _run_cmuj(tmp_path, dry_run: bool, service: FakeService):
    catalog = Catalog(entries=(_catalog_entry("rel"),))
    config = ProvidersConfig(cmuj=CmujConfig(year="IV", subgroup="8.2"))
    options = RunOptions(
        providers=("cmuj",), state_dir=tmp_path, now=NOW, dry_run=dry_run
    )
    results = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        cmuj_fetcher=lambda entry: tmp_path / "f.xlsx",
        cmuj_parser=lambda *a, **k: [_event()],
        cmuj_catalog=catalog,
    )
    return results


def test_missing_providers_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="providers.yml"):
        load_providers(tmp_path / "missing")


def test_invalid_providers_file(tmp_path):
    path = tmp_path / "providers.yml"
    path.write_text("[]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping"):
        load_providers(tmp_path)


def test_unknown_provider_error(tmp_path):
    config = ProvidersConfig(uafm=_uafm_config())
    options = RunOptions(providers=("nope",), state_dir=tmp_path, now=NOW)
    with pytest.raises(ValueError, match="uafm"):
        run_providers(config, options, service_factory=lambda d: FakeService())


def test_unknown_group_lists_known_groups(tmp_path):
    config = ProvidersConfig(cmuj=CmujConfig(year="I", subgroup="99.1"))
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW)
    with pytest.raises(ValueError, match="known groups"):
        run_providers(
            config,
            options,
            service_factory=lambda d: FakeService(),
            cmuj_fetcher=lambda entry: tmp_path / "f.xlsx",
            cmuj_catalog=get_catalog(),
        )


def test_relevant_failure_aborts_before_write(tmp_path):
    catalog = Catalog(entries=(_catalog_entry("rel"),))
    config = ProvidersConfig(cmuj=CmujConfig(year="IV", subgroup="8.2"))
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
            cmuj_catalog=catalog,
        )
    assert service.writes == 0


def test_past_failure_warns_and_narrows_prune(tmp_path, caplog):
    catalog = Catalog(
        entries=(
            _catalog_entry("good", groups=("8",)),
            _catalog_entry("old", academic="2024/2025", groups=("8",)),
        )
    )
    config = ProvidersConfig(cmuj=CmujConfig(year="IV", subgroup="8.2"))
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW)
    service = FakeService()

    def _fetch(entry):
        if entry.key == "old":
            raise OSError("gone")
        return tmp_path / "f.xlsx"

    wanted = _event(day="2026-12-02")

    def _parse(path, entry, weeks, dean_group, subgroup, now, **kwargs):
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
            cmuj_catalog=catalog,
        )
    assert any("old" in record.message for record in caplog.records)
    assert results["cmuj"].inserted == 1

    from gcal_sink.mapping import to_resource

    calendar_id = service.calendars["CMUJ"]
    stale_covered = to_resource(
        _event(title="Stale", day="2026-12-02", start="14:00", end="15:30")
    )
    stale_covered["id"] = "ev-stale"
    stale_outside = to_resource(_event(title="Past", day="2026-11-21"))
    stale_outside["id"] = "ev-past"
    service.events[calendar_id].extend([stale_covered, stale_outside])
    service.writes = 0
    again = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        cmuj_fetcher=_fetch,
        cmuj_parser=_parse,
        cmuj_catalog=catalog,
    )
    assert again["cmuj"].deleted == 1
    remaining = {item["id"] for item in service.events[calendar_id]}
    assert "ev-past" in remaining
    assert "ev-stale" not in remaining


def test_dry_run_performs_no_writes(tmp_path):
    service = FakeService()
    results = _run_cmuj(tmp_path, dry_run=True, service=service)
    assert results["cmuj"].inserted == 1
    assert service.writes == 0


def test_dry_run_summary_says_would_insert(tmp_path, caplog):
    service = FakeService()
    with caplog.at_level(logging.INFO):
        results = _run_cmuj(tmp_path, dry_run=True, service=service)
    assert results["cmuj"].inserted == 1
    assert service.writes == 0
    messages = [record.getMessage() for record in caplog.records]
    summaries = [
        message
        for message in messages
        if message.startswith("cmuj:") and "would insert" in message.lower()
    ]
    assert len(summaries) == 1
    assert "inserted" not in summaries[0].lower()
    assert not any(message.startswith("Sync cmuj:") for message in messages)


def test_real_run_summary_appears_once(tmp_path, caplog):
    service = FakeService()
    with caplog.at_level(logging.INFO):
        results = _run_cmuj(tmp_path, dry_run=False, service=service)
    assert results["cmuj"].inserted == 1
    assert service.writes > 0
    messages = [record.getMessage() for record in caplog.records]
    summaries = [
        message
        for message in messages
        if message.startswith("cmuj:") and "inserted" in message
    ]
    assert len(summaries) == 1
    assert not any("Sync cmuj:" in message for message in messages)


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


_UJ_OPEN_HTML = (
    '<div class="post-excerpt--calendar">'
    '<a href="/gen/event.ics?start=20261211T180000&end=20261211T193000'
    "&summary=Wyk%C5%82ad%20o%20Krakowie"
    "&location=Collegium%20Novum%20UJ%2C%20sala%20nr%2030"
    '&description=Ciekawe&email=">iCal</a></div>'
)


def test_uj_open_unknown_provider_error(tmp_path):
    config = ProvidersConfig(uj_open=UjOpenConfig())
    options = RunOptions(providers=("nope",), state_dir=tmp_path, now=NOW)
    with pytest.raises(ValueError, match="uj_open"):
        run_providers(config, options, service_factory=lambda d: FakeService())


def test_uj_open_dry_run_performs_no_writes(tmp_path):
    config = ProvidersConfig(uj_open=UjOpenConfig())
    options = RunOptions(
        providers=("uj_open",), state_dir=tmp_path, now=NOW, dry_run=True
    )
    service = FakeService()
    results = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        uj_open_fetcher=lambda day: _UJ_OPEN_HTML,
    )
    assert results["uj_open"].inserted == 1
    assert service.writes == 0


def test_uj_open_failure_aborts(tmp_path):
    config = ProvidersConfig(uj_open=UjOpenConfig())
    options = RunOptions(providers=("uj_open",), state_dir=tmp_path, now=NOW)
    service = FakeService()

    def _fail(day):
        raise OSError("network down")

    with pytest.raises(RuntimeError, match="UJ open"):
        run_providers(
            config,
            options,
            service_factory=lambda d: service,
            uj_open_fetcher=_fail,
        )
    assert service.writes == 0


def test_sem_day_rotation_starts_after_seminar(tmp_path):
    from sync.cmuj_flow import collect_cmuj

    catalog = Catalog(
        entries=(
            _catalog_entry("harm", kind="okulistyka"),
            _catalog_entry("sem", kind="okulistyka-seminaria"),
        )
    )

    def _oku_event(day, start, end, kind):
        return Event(
            provider="cmuj",
            title=f"Okulistyka {kind}",
            start=datetime(
                int(day[:4]),
                int(day[5:7]),
                int(day[8:10]),
                int(start[:2]),
                int(start[3:5]),
                tzinfo=NOW.tzinfo,
            ),
            end=datetime(
                int(day[:4]),
                int(day[5:7]),
                int(day[8:10]),
                int(end[:2]),
                int(end[3:5]),
                tzinfo=NOW.tzinfo,
            ),
            subject="Okulistyka",
            kind=kind,
            source=SourceLocator(url="https://example.test/x"),
        )

    def _parse(path, entry, weeks, dean_group, subgroup, now, **kwargs):
        if entry.key == "sem":
            return [_oku_event("2026-12-16", "08:30", "09:15", "seminar")]
        return [
            _oku_event("2026-12-16", "08:30", "11:45", "rotation"),
            _oku_event("2026-12-17", "08:30", "11:45", "rotation"),
        ]

    collection = collect_cmuj(
        "IV",
        "8.2",
        datetime(2026, 12, 1, tzinfo=NOW.tzinfo),
        datetime(2027, 1, 1, tzinfo=NOW.tzinfo),
        NOW,
        tmp_path,
        catalog=catalog,
        fetch_fn=lambda entry: tmp_path / "f.docx",
        parse_fn=_parse,
    )
    by_start = {(e.start.date().isoformat(), e.kind): e for e in collection.events}
    assert by_start[("2026-12-16", "rotation")].start.isoformat() == (
        "2026-12-16T09:15:00+01:00"
    )
    assert by_start[("2026-12-16", "rotation")].end.isoformat() == (
        "2026-12-16T11:45:00+01:00"
    )
    assert by_start[("2026-12-17", "rotation")].start.isoformat() == (
        "2026-12-17T08:30:00+01:00"
    )


def _uafm_run(tmp_path, service, overrides, fetched):
    from dataclasses import replace

    config = ProvidersConfig(uafm=replace(_uafm_config(), overrides=tuple(overrides)))
    options = RunOptions(providers=("uafm",), state_dir=tmp_path, now=NOW)
    return run_providers(
        config,
        options,
        service_factory=lambda d: service,
        uafm_fetcher=lambda start, end, state_dir: list(fetched),
    )


def test_uafm_retime_converges(tmp_path, caplog):
    from datetime import time

    from schedule_types import AdjustRule, AdjustSet, EventMatcher

    service = FakeService()
    original = _event(
        title="Emisja głosu",
        subject="Emisja głosu",
        provider="uafm",
        day="2026-12-08",
        start="10:00",
        end="11:30",
    )
    seeded = _uafm_run(tmp_path, service, [], [original])
    assert seeded["uafm"].inserted == 1
    retime = AdjustRule(
        match=EventMatcher(subject="emisja głosu"),
        set=AdjustSet(start=time(15, 0), end=time(17, 25)),
    )
    with caplog.at_level(logging.INFO):
        first = _uafm_run(tmp_path, service, [retime], [original])
    assert first["uafm"].deleted == 1
    assert first["uafm"].inserted == 1
    assert any("applied 1 overrides" in message for message in caplog.messages)
    again = _uafm_run(tmp_path, service, [retime], [original])
    assert again["uafm"].inserted == 0
    assert again["uafm"].updated == 0
    assert again["uafm"].deleted == 0


def test_uafm_add_inserts(tmp_path):
    from datetime import date, time

    from schedule_types import AddRule

    service = FakeService()
    extra = AddRule(
        rule_date=date(2026, 12, 15),
        start=time(12, 30),
        end=time(14, 0),
        subject="Emisja głosu",
        title="Emisja głosu",
        kind="exercise",
    )
    first = _uafm_run(tmp_path, service, [extra], [])
    assert first["uafm"].inserted == 1
    again = _uafm_run(tmp_path, service, [extra], [])
    assert again["uafm"].inserted == 0
    assert again["uafm"].deleted == 0


def test_uafm_drop_deletes(tmp_path):
    from schedule_types import DropRule, EventMatcher

    service = FakeService()
    original = _event(
        title="Emisja głosu",
        subject="Emisja głosu",
        provider="uafm",
        day="2026-12-08",
        start="10:00",
        end="11:30",
    )
    seeded = _uafm_run(tmp_path, service, [], [original])
    assert seeded["uafm"].inserted == 1
    drop = DropRule(match=EventMatcher(subject="emisja"))
    first = _uafm_run(tmp_path, service, [drop], [original])
    assert first["uafm"].deleted == 1
    assert first["uafm"].inserted == 0
    again = _uafm_run(tmp_path, service, [drop], [original])
    assert again["uafm"].deleted == 0


def test_cmuj_date_move_is_not_pruned(tmp_path):
    from dataclasses import replace
    from datetime import date

    from gcal_sink.mapping import to_resource
    from schedule_types import AdjustRule, AdjustSet, EventMatcher

    catalog = Catalog(entries=(_catalog_entry("rel"),))
    move = AdjustRule(
        match=EventMatcher(subject="neurologia"),
        set=AdjustSet(rule_date=date(2026, 12, 9)),
    )
    config = ProvidersConfig(
        cmuj=replace(CmujConfig(year="IV", subgroup="8.2"), overrides=(move,))
    )
    options = RunOptions(providers=("cmuj",), state_dir=tmp_path, now=NOW)
    service = FakeService()

    def _run():
        return run_providers(
            config,
            options,
            service_factory=lambda d: service,
            cmuj_fetcher=lambda entry: tmp_path / "f.xlsx",
            cmuj_parser=lambda *a, **k: [_event()],
            cmuj_catalog=catalog,
        )

    first = _run()
    assert first["cmuj"].inserted == 1
    calendar_id = service.calendars["CMUJ"]
    stale = to_resource(
        _event(title="Stale", day="2026-12-09", start="14:00", end="15:30")
    )
    stale["id"] = "ev-stale"
    service.events[calendar_id].append(stale)
    service.writes = 0
    second = _run()
    assert second["cmuj"].deleted == 1
    assert second["cmuj"].inserted == 0
    remaining = {item["id"] for item in service.events[calendar_id]}
    assert "ev-stale" not in remaining
    third = _run()
    assert third["cmuj"].inserted == 0
    assert third["cmuj"].updated == 0
    assert third["cmuj"].deleted == 0
