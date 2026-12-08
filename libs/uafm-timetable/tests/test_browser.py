from datetime import date
from pathlib import Path

import pytest
import uafm_timetable.browser as browser_module
from uafm_timetable.browser import choose_otp_device, fetch_timetable_ical
from uafm_timetable.credentials import Credentials
from uafm_timetable.group_grid import RawGridRow


class FakeBrowser:
    def __init__(self, cookies: list[dict] | None = None) -> None:
        self.calls: list[tuple] = []
        self.cookies = (
            cookies if cookies is not None else [{"name": "session", "value": "abc"}]
        )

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

    def open_schedule_search(self) -> None:
        self.calls.append(("open_schedule_search",))

    def set_date_range(self, start: date, end: date) -> None:
        self.calls.append(("set_date_range", start, end))

    def wait_results(self) -> None:
        self.calls.append(("wait_results",))

    def open_group_plan(self, group_id: int) -> None:
        self.calls.append(("open_group_plan", group_id))

    def set_group_date_range(self, start: date, end: date) -> None:
        self.calls.append(("set_group_date_range", start, end))

    def wait_group_results(self) -> None:
        self.calls.append(("wait_group_results",))

    def group_grid_rows(self) -> list[RawGridRow]:
        self.calls.append(("group_grid_rows",))
        return []

    def session_cookies(self) -> list[dict]:
        self.calls.append(("session_cookies",))
        return self.cookies

    def quit(self) -> None:
        self.calls.append(("quit",))


def test_login_filter_download_sequence(tmp_path, monkeypatch):
    credentials = Credentials(
        username="student1",
        password="secret",
        totp_secret="JBSWY3DPEHPK3PXP",
        otp_device="terminarz",
    )
    browser = FakeBrowser()
    downloaded: dict = {}

    def fake_download(cookies, url, dest):
        downloaded["cookies"] = cookies
        downloaded["url"] = url
        target = Path(dest)
        target.write_text("BEGIN:VCALENDAR\nEND:VCALENDAR\n", encoding="utf-8")
        return target

    monkeypatch.setattr(browser_module, "download_export", fake_download)
    dest = tmp_path / "timetable.ics"
    start = date(2026, 10, 1)
    end = date(2027, 1, 31)
    result = fetch_timetable_ical(
        start,
        end,
        dest,
        credentials,
        browser_factory=lambda: browser,
        code_generator=lambda secret: "123456",
    )
    kinds = [call[0] for call in browser.calls]
    assert kinds == [
        "open_login",
        "login",
        "open_schedule_search",
        "set_date_range",
        "wait_results",
        "session_cookies",
        "quit",
    ]
    assert browser.calls[1] == ("login", "student1", "secret", "123456", "terminarz")
    assert browser.calls[3] == ("set_date_range", start, end)
    assert downloaded["cookies"] == browser.cookies
    assert downloaded["url"].endswith("/Plany/WydrukStudentaical")
    assert result == dest
    assert dest.exists()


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
