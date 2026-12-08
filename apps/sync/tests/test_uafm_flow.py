from datetime import date

import pytest
from providers_config import UafmConfig
from sync.uafm_flow import collect_uafm
from uafm_timetable import GroupGridRow


def _config(**overrides):
    return UafmConfig(
        username="student1",
        password="secret",
        totp_secret="JBSWY3DPEHPK3PXP",
        **overrides,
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


def _dec16_rows():
    return [
        _grid_row("Wymowa", "12:10", "13:45"),
        _grid_row("Podstawowy trening aktorski", "13:50", "17:05"),
        _grid_row(
            "Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
            "17:30",
            "19:00",
            form="",
        ),
        _grid_row("Wiedza o teatrze", "19:40", "21:15", form="Wyk"),
    ]


def test_collects_grid_rows_once(tmp_path):
    seen = {}

    def _group(start, end):
        seen["args"] = (start, end)
        return _dec16_rows()

    events = collect_uafm(
        date(2026, 12, 16),
        date(2026, 12, 16),
        tmp_path,
        _config(),
        group_fetcher=_group,
    )
    assert seen["args"] == (date(2026, 12, 16), date(2026, 12, 16))
    assert [event.title for event in events] == [
        "Wymowa",
        "Podstawowy trening aktorski",
        "Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
        "Wiedza o teatrze",
    ]
    assert all(event.source.table == "grid" for event in events)
    assert all(event.source.row == "2026-12-16" for event in events)
    assert all("Grupy:" not in event.description for event in events)


def test_group_failure_aborts(tmp_path):
    def _fail_group(start, end):
        raise RuntimeError("no network")

    with pytest.raises(RuntimeError, match="UAFM group plan fetch failed"):
        collect_uafm(
            date(2026, 12, 16),
            date(2026, 12, 16),
            tmp_path,
            _config(),
            group_fetcher=_fail_group,
        )
