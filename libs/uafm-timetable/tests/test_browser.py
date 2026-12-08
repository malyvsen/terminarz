from datetime import date

import pytest
from uafm_timetable.browser import (
    choose_otp_device,
    fetch_group_grid,
)
from uafm_timetable.credentials import Credentials
from uafm_timetable.group_grid import GroupGridRow, RawGridRow


class FakeBrowser:
    def __init__(
        self,
        rows: list[RawGridRow] | None = None,
    ) -> None:
        self.calls: list[tuple] = []
        self._rows = rows if rows is not None else []

    def open_login(self) -> None:
        self.calls.append(("open_login",))

    def login(
        self,
        username: str,
        password: str,
        code_factory,
        otp_device: str | None = None,
    ) -> None:
        self.calls.append(("login", username, password, code_factory(), otp_device))

    def open_group_plan(self) -> None:
        self.calls.append(("open_group_plan",))

    def set_group_date_range(self, start: date, end: date) -> None:
        self.calls.append(("set_group_date_range", start, end))

    def wait_group_results(self) -> None:
        self.calls.append(("wait_group_results",))

    def group_grid_rows(self) -> list[RawGridRow]:
        self.calls.append(("group_grid_rows",))
        return self._rows

    def quit(self) -> None:
        self.calls.append(("quit",))


def test_choose_otp_device_single():
    assert choose_otp_device([("id-1", "Pixel 8 Pro")], None) == "id-1"
    assert choose_otp_device([("id-1", "Pixel 8 Pro")], "terminarz") == "id-1"


def test_choose_otp_device_missing():
    with pytest.raises(ValueError, match="no OTP credentials"):
        choose_otp_device([], None)


def test_choose_otp_device_multiple_requires_label():
    devices = [("id-1", "Pixel 8 Pro"), ("id-2", "terminarz")]
    with pytest.raises(ValueError, match="Pixel 8 Pro.*terminarz"):
        choose_otp_device(devices, None)


def test_choose_otp_device_exact_match():
    devices = [("id-1", "Pixel 8 Pro"), ("id-2", "terminarz")]
    assert choose_otp_device(devices, "terminarz") == "id-2"


def test_choose_otp_device_unknown_label():
    devices = [("id-1", "Pixel 8 Pro"), ("id-2", "other")]
    with pytest.raises(ValueError, match="terminarz"):
        choose_otp_device(devices, "terminarz")


DEC_16 = "Data Zajęć: 2026.12.16 środa"


def _raw_cells(
    start="12:10",
    end="13:45",
    subject="Wymowa",
    form="War",
):
    return (
        start,
        end,
        "2h00m",
        subject,
        form,
        "Aktorstwo/26/WAR/C/SS",
        "bud.D D 319 - PRACOWNIA AKTORSKA",
        "dr Kinga Kowalska",
        "Zaliczenie",
        "447543",
        "Aktorstwo S mgr 5.00 2026/2027  zimowy",
        "",
    )


def test_fetch_group_grid_sequence():
    credentials = Credentials(
        username="student1",
        password="secret",
        totp_secret="JBSWY3DPEHPK3PXP",
        otp_device="terminarz",
    )
    browser = FakeBrowser(
        rows=[
            RawGridRow(header=DEC_16, cells=_raw_cells()),
            RawGridRow(
                header=DEC_16,
                cells=_raw_cells(
                    start="17:30",
                    end="19:00",
                    subject="Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
                    form="",
                ),
            ),
        ]
    )
    start, end = date(2026, 12, 16), date(2026, 12, 16)
    rows = fetch_group_grid(
        start,
        end,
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
    assert browser.calls[2] == ("open_group_plan",)
    assert browser.calls[3] == ("set_group_date_range", start, end)
    assert isinstance(rows[0], GroupGridRow)
    assert [row.title for row in rows] == [
        "Wymowa",
        "Szkolenie przez Rzecznika Akademickiego i SPP UAFM",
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
        {"rows": [{"header": DEC_16, "cells": list(_raw_cells())}]},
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
