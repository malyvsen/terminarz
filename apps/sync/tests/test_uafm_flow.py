from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from providers_config import UafmConfig
from schedule_types import Event, SourceLocator
from sync.uafm_flow import collect_uafm
from uafm_timetable import GroupGridRow

WARSAW = ZoneInfo("Europe/Warsaw")


def _config(**overrides):
    return UafmConfig(
        username="student1",
        password="secret",
        totp_secret="JBSWY3DPEHPK3PXP",
        **overrides,
    )


def _moment(clock):
    hour, minute = (int(part) for part in clock.split(":"))
    return datetime(2026, 12, 16, hour, minute, tzinfo=WARSAW)


def _wymowa_event():
    return Event(
        provider="uafm",
        title="Wymowa",
        start=_moment("12:10"),
        end=_moment("13:45"),
        subject="Wymowa",
        kind="War",
        source=SourceLocator(url="dziekanat", table="ical", row="uid-1"),
    )


def _grid_row(title, start, end, form="War"):
    return GroupGridRow(
        day=date(2026, 12, 16),
        start=start,
        end=end,
        title=title,
        form=form,
        groups="Aktorstwo/26/SS",
        room="bud.B B 020",
        lecturer="dr Kinga Piwowarska",
        credit="Zaliczenie",
        notes="",
    )


def _wymowa_row():
    return _grid_row("Wymowa", "12:10", "13:45")


def _szkolenie_row():
    return _grid_row(
        "Szkolenie przez Rzecznika Akademickiego i SPP UAFM", "17:30", "19:00", form=""
    )


def test_skips_group_fetch_without_group_plan_id(tmp_path):
    def _fail_group(start, end, group_id):
        raise AssertionError("group fetch must not run")

    events = collect_uafm(
        date(2026, 12, 16),
        date(2026, 12, 16),
        tmp_path,
        _config(),
        personal_fetcher=lambda s, e, d: [_wymowa_event()],
        group_fetcher=_fail_group,
    )
    assert [event.title for event in events] == ["Wymowa"]


def test_merges_group_events_when_configured(tmp_path):
    seen = {}

    def _group(start, end, group_id):
        seen["args"] = (start, end, group_id)
        return [_wymowa_row(), _szkolenie_row()]

    events = collect_uafm(
        date(2026, 12, 16),
        date(2026, 12, 16),
        tmp_path,
        _config(group_plan_id=540260),
        personal_fetcher=lambda s, e, d: [_wymowa_event()],
        group_fetcher=_group,
    )
    assert seen["args"] == (date(2026, 12, 16), date(2026, 12, 16), 540260)
    assert [event.title for event in events] == [
        "Wymowa",
        "Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
    ]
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
            personal_fetcher=lambda s, e, d: [_wymowa_event()],
            group_fetcher=_fail_group,
        )
