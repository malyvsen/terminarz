from datetime import date
from pathlib import Path

import pytest
from uafm_timetable.browser import fetch_timetable_pdf
from uafm_timetable.credentials import Credentials


class FakeBrowser:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def open_login(self) -> None:
        self.calls.append(("open_login",))

    def login(self, username: str, password: str, code: str) -> None:
        self.calls.append(("login", username, password, code))

    def open_schedule_search(self) -> None:
        self.calls.append(("open_schedule_search",))

    def set_date_range(self, start: date, end: date) -> None:
        self.calls.append(("set_date_range", start, end))

    def wait_results_in_range(self, start: date, end: date) -> None:
        self.calls.append(("wait_results", start, end))

    def download_pdf(self, dest: Path) -> None:
        self.calls.append(("download_pdf", Path(dest)))
        Path(dest).write_bytes(b"%PDF-mock")

    def quit(self) -> None:
        self.calls.append(("quit",))


def test_login_date_typing_download_sequence(tmp_path):
    creds = Credentials("student1", "secret", "JBSWY3DPEHPK3PXP")
    browser = FakeBrowser()
    dest = tmp_path / "timetable.pdf"
    start = date(2026, 10, 1)
    end = date(2027, 1, 31)
    fetch_timetable_pdf(
        start,
        end,
        dest,
        creds,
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
        "download_pdf",
        "quit",
    ]
    assert browser.calls[1] == ("login", "student1", "secret", "123456")
    assert browser.calls[3] == ("set_date_range", start, end)
    assert dest.exists()


def test_missing_credentials_fail_fast(tmp_path):
    with pytest.raises(ValueError, match="credentials"):
        fetch_timetable_pdf(
            date(2026, 10, 1),
            date(2027, 1, 31),
            tmp_path / "timetable.pdf",
        )
