from datetime import date
from pathlib import Path

from uafm_timetable.browser import fetch_timetable_pdf
from uafm_timetable.credentials import load_credentials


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
    creds = load_credentials(
        {
            "UAFM_USERNAME": "student1",
            "UAFM_PASSWORD": "secret",
            "UAFM_TOTP_SECRET": "JBSWY3DPEHPK3PXP",
        }
    )
    browser = FakeBrowser()
    dest = tmp_path / "timetable.pdf"
    start = date(2026, 10, 1)
    end = date(2027, 1, 31)
    fetch_timetable_pdf(
        start,
        end,
        dest,
        browser_factory=lambda: browser,
        credentials=creds,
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


def test_missing_credentials_fail_fast():
    import pytest

    with pytest.raises(ValueError, match="UAFM_USERNAME"):
        load_credentials({"UAFM_PASSWORD": "x", "UAFM_TOTP_SECRET": "y"})
    with pytest.raises(ValueError, match="UAFM_PASSWORD"):
        load_credentials({"UAFM_USERNAME": "x", "UAFM_TOTP_SECRET": "y"})
    with pytest.raises(ValueError, match="UAFM_TOTP_SECRET"):
        load_credentials({"UAFM_USERNAME": "x", "UAFM_PASSWORD": "y"})
