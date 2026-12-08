"""Grid parsing and mapping for the PlanyGrup year-group plan.

Row fixtures mirror the live 2026-12-16 narrow range with the group-only
Szkolenie row, plus wide-range rows from October.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from schedule_types import Event, SourceLocator
from uafm_timetable.group_grid import RawGridRow, events_from_grid, parse_grid_rows
from uafm_timetable.mapping import merge_personal_and_group

WARSAW = ZoneInfo("Europe/Warsaw")
DEC_16 = "Data Zajęć: 2026.12.16 środa"


def _cells(
    start="12:10",
    end="13:45",
    hours="2h00m",
    subject="Wymowa",
    form="War",
    groups="Aktorstwo/26/WAR/C/SS",
    room="bud.D D 319 - PRACOWNIA AKTORSKA",
    lecturer="dr Kinga Kowalska",
    credit="Zaliczenie",
    run_id="447543",
    course="Aktorstwo S mgr 5.00 2026/2027  zimowy",
    notes="",
):
    return (
        start,
        end,
        hours,
        subject,
        form,
        groups,
        room,
        lecturer,
        credit,
        run_id,
        course,
        notes,
    )


def _dec16_rows():
    return [
        RawGridRow(header=DEC_16, cells=_cells()),
        RawGridRow(
            header=DEC_16,
            cells=_cells(
                start="13:50",
                end="17:05",
                hours="4h00m",
                subject="Podstawowy trening aktorski",
                room="",
                lecturer="mgr Marcin Kalisz",
            ),
        ),
        RawGridRow(
            header=DEC_16,
            cells=_cells(
                start="17:30",
                end="19:00",
                hours="1h40m",
                subject="Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
                form="",
                groups=(
                    "Aktorstwo/26/SS , Aktorstwo/25/SS , Aktorstwo/24/SS , "
                    "Aktorstwo/23/SS , Aktorstwo/22/SS"
                ),
                room="bud.B B 020",
                lecturer="dr Kinga Piwowarska",
                credit="",
            ),
        ),
        RawGridRow(
            header=DEC_16,
            cells=_cells(
                start="19:40",
                end="21:15",
                subject="Wiedza o teatrze",
                form="Wyk",
                groups="Aktorstwo/26/SS",
                room="bud.A A 103",
                lecturer="dr hab. Wojciech Baluch",
                credit="Zaliczenie ocena",
            ),
        ),
    ]


def _moment(day, clock):
    year, month, day_no = (int(part) for part in day.split("-"))
    hour, minute = (int(part) for part in clock.split(":"))
    return datetime(year, month, day_no, hour, minute, tzinfo=WARSAW)


def _personal_event(subject, start, end):
    return Event(
        provider="uafm",
        title=subject,
        start=_moment("2026-12-16", start),
        end=_moment("2026-12-16", end),
        subject=subject,
        kind="War",
        source=SourceLocator(url="dziekanat-export", table="ical", row="personal"),
    )


def test_parses_narrow_range_rows():
    rows = parse_grid_rows(_dec16_rows())
    assert [row.day for row in rows] == [date(2026, 12, 16)] * 4
    assert [(row.start, row.end) for row in rows] == [
        ("12:10", "13:45"),
        ("13:50", "17:05"),
        ("17:30", "19:00"),
        ("19:40", "21:15"),
    ]
    assert rows[0].title == "Wymowa"
    assert rows[2].form == ""


def test_parses_wide_range_headers():
    rows = parse_grid_rows(
        [
            RawGridRow(
                header="Data Zajęć: 2026.10.02 piątek",
                cells=_cells(
                    start="9:40",
                    end="11:15",
                    subject="Spotkanie organizacyjne Aktorski",
                    form="",
                    groups="Aktorstwo/26/SS",
                    room="bud.B B 020",
                    lecturer="dr Juliusz Chrząstowski",
                ),
            ),
            RawGridRow(
                header="Data Zajęć: 2026.10.06 wtorek",
                cells=_cells(
                    start="8:00",
                    end="8:45",
                    subject="Spotkanie w sprawie Praktyk",
                    form="",
                    groups="Aktorstwo/26/SS , Aktorstwo/25/SS",
                    room="bud.A A 202",
                    lecturer="mgr Anna Cieślak",
                ),
            ),
        ]
    )
    assert [row.day for row in rows] == [date(2026, 10, 2), date(2026, 10, 6)]


def test_events_carry_times_location_and_grid_source():
    (event,) = events_from_grid(parse_grid_rows(_dec16_rows()[:1]), 540260)
    assert event.provider == "uafm"
    assert event.title == "Wymowa"
    assert event.subject == "Wymowa"
    assert event.kind == "War"
    assert event.start.isoformat() == "2026-12-16T12:10:00+01:00"
    assert event.end.isoformat() == "2026-12-16T13:45:00+01:00"
    assert event.location == "bud.D D 319 - PRACOWNIA AKTORSKA"
    assert event.source.url == "dziekanat-plany-grup"
    assert event.source.table == "grid"
    assert event.source.row == "540260:2026-12-16"
    assert event.description == (
        "Prowadzący: dr Kinga Kowalska\nForma zaliczenia: Zaliczenie"
    )


def test_empty_form_falls_back_to_subject_kind():
    (event,) = events_from_grid(parse_grid_rows(_dec16_rows()[2:3]), 540260)
    assert event.title == "Szkolenie przez Rzecznika Akademickiego i SPP UAFM"
    assert event.kind == event.subject
    assert event.start.isoformat() == "2026-12-16T17:30:00+01:00"
    assert event.end.isoformat() == "2026-12-16T19:00:00+01:00"
    assert event.location == "bud.B B 020"
    assert event.description == "Prowadzący: dr Kinga Piwowarska"


def test_brak_notes_map_to_empty():
    for notes in ["Brak", " brak ", "BRAK", ""]:
        (event,) = events_from_grid(
            parse_grid_rows([RawGridRow(header=DEC_16, cells=_cells(notes=notes))]),
            540260,
        )
        assert "Uwagi:" not in event.description
        assert "Grupy:" not in event.description


def test_real_notes_survive_without_grupy_line():
    (event,) = events_from_grid(
        parse_grid_rows(
            [RawGridRow(header=DEC_16, cells=_cells(notes="Zajęcia odwołane"))]
        ),
        540260,
    )
    assert "Uwagi: Zajęcia odwołane" in event.description
    assert "Grupy:" not in event.description


def test_unknown_form_fails_loud():
    with pytest.raises(ValueError, match="Unknown grid form 'Foo'"):
        events_from_grid(
            parse_grid_rows(
                [RawGridRow(header=DEC_16, cells=_cells(form="Foo"))],
            ),
            540260,
        )


def test_bad_header_fails_loud():
    with pytest.raises(ValueError, match="Bad grid date header"):
        parse_grid_rows([RawGridRow(header="No date here", cells=_cells())])


def test_wrong_cell_count_fails_loud():
    with pytest.raises(ValueError, match="Expected 12 cells.*got 3"):
        parse_grid_rows([RawGridRow(header=DEC_16, cells=("a", "b", "c"))])


def test_bad_time_fails_loud():
    with pytest.raises(ValueError, match="Bad Czas od 'oops'"):
        events_from_grid(
            parse_grid_rows([RawGridRow(header=DEC_16, cells=_cells(start="oops"))]),
            540260,
        )


def test_end_before_start_fails_loud():
    with pytest.raises(ValueError, match="End before start"):
        events_from_grid(
            parse_grid_rows(
                [RawGridRow(header=DEC_16, cells=_cells(start="13:45", end="12:10"))],
            ),
            540260,
        )


def test_empty_title_fails_loud():
    with pytest.raises(ValueError, match="Empty subject"):
        events_from_grid(
            parse_grid_rows([RawGridRow(header=DEC_16, cells=_cells(subject="  "))]),
            540260,
        )


def test_merge_prefers_personal_and_keeps_szkolenie_once():
    personal = [
        _personal_event("Wymowa", "12:10", "13:45"),
        _personal_event("Podstawowy trening aktorski", "13:50", "17:05"),
        _personal_event("Wiedza o teatrze", "19:40", "21:15"),
    ]
    group = events_from_grid(parse_grid_rows(_dec16_rows()), 540260)
    merged = merge_personal_and_group(personal, group)
    assert [event.subject for event in merged] == [
        "Wymowa",
        "Podstawowy trening aktorski",
        "Wiedza o teatrze",
        "Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
    ]
    assert [event.source.table for event in merged] == ["ical"] * 3 + ["grid"]
    (szkolenie,) = [event for event in merged if event.source.table == "grid"]
    assert szkolenie.source.row == "540260:2026-12-16"
    assert szkolenie.start.isoformat() == "2026-12-16T17:30:00+01:00"


def test_merge_dedups_despite_different_source_details():
    personal = [_personal_event("Wymowa", "12:10", "13:45")]
    group = events_from_grid(parse_grid_rows(_dec16_rows()[:1]), 540260)
    assert group[0].source.row == "540260:2026-12-16"
    (merged_wymowa,) = [
        event
        for event in merge_personal_and_group(personal, group)
        if event.subject == "Wymowa"
    ]
    assert merged_wymowa.source.table == "ical"
