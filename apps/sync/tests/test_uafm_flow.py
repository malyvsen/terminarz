from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from providers_config import UafmConfig
from schedule_types import Event, SourceLocator
from sync.uafm_flow import collect_uafm

WARSAW = ZoneInfo("Europe/Warsaw")


def _config(**overrides):
    return UafmConfig(
        username="student1",
        password="secret",
        totp_secret="JBSWY3DPEHPK3PXP",
        **overrides,
    )


def _event(title, start, end, subject=None, table="ical", row="uid-1"):
    return Event(
        provider="uafm",
        title=title,
        start=start,
        end=end,
        subject=subject or title,
        kind="War",
        source=SourceLocator(url="dziekanat", table=table, row=row),
    )


def _moment(day, clock):
    year, month, day_no = (int(part) for part in day.split("-"))
    hour, minute = (int(part) for part in clock.split(":"))
    return datetime(year, month, day_no, hour, minute, tzinfo=WARSAW)


def _personal():
    return [
        _event(
            "Wymowa", _moment("2026-12-16", "12:10"), _moment("2026-12-16", "13:45")
        ),
        _event(
            "Szkolenie przez Rzecznika",
            _moment("2026-12-16", "17:30"),
            _moment("2026-12-16", "19:00"),
            table="grid",
            row="540260:2026-12-16",
        ),
    ]


def test_skips_group_fetch_without_group_plan_id(tmp_path):
    def _fail_group(start, end, group_id):
        raise AssertionError("group fetch must not run")

    events = collect_uafm(
        date(2026, 12, 16),
        date(2026, 12, 16),
        tmp_path,
        _config(),
        fetcher=lambda s, e, d: _personal()[:1],
        group_fetcher=_fail_group,
    )
    assert [event.title for event in events] == ["Wymowa"]


def test_merges_group_events_when_configured(tmp_path):
    seen = {}

    def _group(start, end, group_id):
        seen["args"] = (start, end, group_id)
        personal_wymowa, szkolenie = _personal()
        duplicate = _event(
            "Wymowa",
            _moment("2026-12-16", "12:10"),
            _moment("2026-12-16", "13:45"),
            table="grid",
            row="540260:2026-12-16",
        )
        return [duplicate, szkolenie]

    events = collect_uafm(
        date(2026, 12, 16),
        date(2026, 12, 16),
        tmp_path,
        _config(group_plan_id=540260),
        fetcher=lambda s, e, d: _personal()[:1],
        group_fetcher=_group,
    )
    assert seen["args"] == (date(2026, 12, 16), date(2026, 12, 16), 540260)
    assert [event.title for event in events] == ["Wymowa", "Szkolenie przez Rzecznika"]
    assert [event.source.table for event in events] == ["ical", "grid"]


def test_group_failure_aborts(tmp_path):
    def _fail_group(start, end, group_id):
        raise RuntimeError("no network")

    with pytest.raises(RuntimeError, match="UAFM group plan fetch failed"):
        collect_uafm(
            date(2026, 12, 16),
            date(2026, 12, 16),
            tmp_path,
            _config(group_plan_id=540260),
            fetcher=lambda s, e, d: _personal()[:1],
            group_fetcher=_fail_group,
        )
