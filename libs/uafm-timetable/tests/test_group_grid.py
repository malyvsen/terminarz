"""Grid scraping for the PlanyGrup year-group plan.

Row fixtures mirror the live captures (`plany_grup_raw.html`,
`grupa_grid_body.txt`, `grupa_ui_body.txt`): the 2026-12-16 narrow range with
the group-only Szkolenie row, plus wide-range rows from October.
"""

from datetime import date

import pytest
from uafm_timetable.browser import fetch_group_grid
from uafm_timetable.credentials import Credentials
from uafm_timetable.group_grid import (
    GroupGridRow,
    RawGridRow,
    events_from_grid,
    merge_personal_and_group,
    parse_grid_rows,
)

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
        "Prowadzący: dr Kinga Kowalska\nForma zaliczenia: Zaliczenie\n"
        "Grupy: Aktorstwo/26/WAR/C/SS"
    )


def test_empty_form_falls_back_to_subject_kind():
    (event,) = events_from_grid(parse_grid_rows(_dec16_rows()[2:3]), 540260)
    assert event.title == "Szkolenie przez Rzecznika Akademickiego i SPP UAFM"
    assert event.kind == event.subject
    assert event.start.isoformat() == "2026-12-16T17:30:00+01:00"
    assert event.end.isoformat() == "2026-12-16T19:00:00+01:00"
    assert event.location == "bud.B B 020"
    assert event.description == (
        "Prowadzący: dr Kinga Piwowarska\n"
        "Grupy: Aktorstwo/26/SS, Aktorstwo/25/SS, Aktorstwo/24/SS, "
        "Aktorstwo/23/SS, Aktorstwo/22/SS"
    )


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


class FakeGroupBrowser:
    def __init__(self, rows: list[RawGridRow]) -> None:
        self.calls: list[tuple] = []
        self._rows = rows
        self.cookies = [{"name": "session", "value": "abc"}]

    def open_login(self) -> None:
        self.calls.append(("open_login",))

    def login(self, username, password, code_factory, otp_device=None) -> None:
        self.calls.append(("login", username, password, code_factory(), otp_device))

    def open_schedule_search(self) -> None:
        self.calls.append(("open_schedule_search",))

    def set_date_range(self, start, end) -> None:
        self.calls.append(("set_date_range", start, end))

    def wait_results(self) -> None:
        self.calls.append(("wait_results",))

    def open_group_plan(self, group_id: int) -> None:
        self.calls.append(("open_group_plan", group_id))

    def set_group_date_range(self, start, end) -> None:
        self.calls.append(("set_group_date_range", start, end))

    def wait_group_results(self) -> None:
        self.calls.append(("wait_group_results",))

    def group_grid_rows(self) -> list[RawGridRow]:
        self.calls.append(("group_grid_rows",))
        return self._rows

    def session_cookies(self) -> list[dict]:
        self.calls.append(("session_cookies",))
        return self.cookies

    def quit(self) -> None:
        self.calls.append(("quit",))


def test_fetch_group_grid_sequence():
    credentials = Credentials(
        username="student1",
        password="secret",
        totp_secret="JBSWY3DPEHPK3PXP",
        otp_device="terminarz",
    )
    browser = FakeGroupBrowser(_dec16_rows())
    start, end = date(2026, 12, 16), date(2026, 12, 16)
    rows = fetch_group_grid(
        start,
        end,
        540260,
        credentials,
        browser_factory=lambda: browser,
        code_generator=lambda secret: "123456",
    )
    kinds = [call[0] for call in browser.calls]
    assert kinds == [
        "open_login",
        "login",
        "open_group_plan",
        "set_group_date_range",
        "wait_group_results",
        "group_grid_rows",
        "quit",
    ]
    assert browser.calls[2] == ("open_group_plan", 540260)
    assert browser.calls[3] == ("set_group_date_range", start, end)
    assert isinstance(rows[0], GroupGridRow)
    assert [row.title for row in rows] == [
        "Wymowa",
        "Podstawowy trening aktorski",
        "Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
        "Wiedza o teatrze",
    ]


class FakeDriver:
    def __init__(self, payload) -> None:
        self._payload = payload

    def execute_script(self, script, *args):
        assert "gridViewPlanyGrup_DXMainTable" in script
        return self._payload


def _grid_browser(payload):
    from typing import Any, cast

    from uafm_timetable.browser import FirefoxBrowser

    browser = FirefoxBrowser.__new__(FirefoxBrowser)
    browser._driver = cast(Any, FakeDriver(payload))
    return browser


def test_group_grid_rows_converts_payload():
    browser = _grid_browser(
        {"rows": [{"header": DEC_16, "cells": list(_cells())}]},
    )
    (row,) = browser.group_grid_rows()
    assert row.header == DEC_16
    assert row.cells[3] == "Wymowa"


def test_group_grid_rows_reports_extraction_error():
    browser = _grid_browser({"error": "grid table is missing"})
    with pytest.raises(RuntimeError, match="grid table is missing"):
        browser.group_grid_rows()


def test_group_grid_rows_rejects_malformed_row():
    browser = _grid_browser({"rows": [{"header": DEC_16, "cells": "nope"}]})
    with pytest.raises(RuntimeError, match="malformed"):
        browser.group_grid_rows()


def _personal_ical(*vevents: str) -> str:
    return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + "".join(vevents) + "END:VCALENDAR\r\n"


def _personal_vevent(
    uid: str,
    start: str,
    end: str,
    summary: str,
    form: str,
    room: str,
    lecturer: str,
    credit: str,
) -> str:
    description = (
        "Plan Studenta\\n\\nData zajęć: 2026.12.16 środa\\n\\n"
        f"Czas od: {start[9:11]}:{start[11:13]}\\n\\nCzas do: {end[9:11]}:{end[11:13]}"
        "\\n\\nLiczba godzin: 2h00m\\n\\n"
        f"Przedmiot: {summary}\\n\\nForma zajęć: 1\\n\\nGrupy: {form}\\n\\n"
        f"Sala: {room}\\n\\nProwadzący: {lecturer}\\n\\n"
        f"Forma zaliczenia: {credit}\\n\\nUwagi:"
    )
    return (
        "BEGIN:VEVENT\r\n"
        f"UID:{uid}\r\nDTSTART:{start}\r\nDTEND:{end}\r\nSUMMARY:{summary}\r\n"
        f"DESCRIPTION:{description}\r\nEND:VEVENT\r\n"
    )


def _dec16_personal():
    from uafm_timetable.ics import parse_ical
    from uafm_timetable.mapping import events_from_ical

    return events_from_ical(
        parse_ical(
            _personal_ical(
                _personal_vevent(
                    "personal-wymowa",
                    "20261216T121000",
                    "20261216T134500",
                    "Wymowa",
                    "War",
                    "bud.D D 319 - PRACOWNIA AKTORSKA",
                    "dr Kinga Kowalska",
                    "Zaliczenie",
                ),
                _personal_vevent(
                    "personal-trening",
                    "20261216T135000",
                    "20261216T170500",
                    "Podstawowy trening aktorski",
                    "War",
                    "",
                    "mgr Marcin Kalisz",
                    "Zaliczenie",
                ),
                _personal_vevent(
                    "personal-wiedza",
                    "20261216T194000",
                    "20261216T211500",
                    "Wiedza o teatrze",
                    "Wyk",
                    "bud.A A 103",
                    "dr hab. Wojciech Baluch",
                    "Zaliczenie ocena",
                ),
            )
        )
    )


def test_merge_prefers_personal_and_keeps_szkolenie_once():
    personal = _dec16_personal()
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


def test_merge_keeps_personal_only_events():
    personal = _dec16_personal()
    merged = merge_personal_and_group(personal, [])
    assert merged == personal


def test_merge_dedups_despite_different_source_details():
    personal = _dec16_personal()
    group = events_from_grid(parse_grid_rows(_dec16_rows()[:1]), 540260)
    assert group[0].source.row == "540260:2026-12-16"
    (merged_wymowa,) = [
        event
        for event in merge_personal_and_group(personal, group)
        if event.subject == "Wymowa"
    ]
    assert merged_wymowa.source.table == "ical"
    assert merged_wymowa.source.row == "personal-wymowa"
