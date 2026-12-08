import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from uafm_timetable.download import download_export

ICS = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"


class _Handler(BaseHTTPRequestHandler):
    body = ICS
    seen: dict = {}

    def do_GET(self):
        type(self).seen["cookie"] = self.headers.get("Cookie")
        payload = type(self).body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:
        pass


@pytest.fixture
def export_url():
    _Handler.body = ICS
    _Handler.seen = {}
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/Plany/WydrukStudentaical"
    server.shutdown()
    thread.join()


def test_download_sends_cookies_and_writes_ics(tmp_path, export_url):
    dest = tmp_path / "plan.ics"
    result = download_export(
        [{"name": "session", "value": "abc"}, {"name": "other", "value": "1"}],
        export_url,
        dest,
    )
    assert result == dest
    text = dest.read_text(encoding="utf-8")
    assert "BEGIN:VCALENDAR" in text
    assert "VERSION:2.0" in text
    assert _Handler.seen["cookie"] == "session=abc; other=1"


def test_download_empty_calendar_without_events(tmp_path, export_url):
    dest = tmp_path / "empty.ics"
    download_export([{"name": "session", "value": "abc"}], export_url, dest)
    assert "VEVENT" not in dest.read_text(encoding="utf-8")


def test_download_without_cookies_sends_no_header(tmp_path, export_url):
    dest = tmp_path / "plan.ics"
    download_export([], export_url, dest)
    assert _Handler.seen["cookie"] is None
    assert dest.exists()


def test_download_rejects_non_calendar_body(tmp_path, export_url):
    _Handler.body = "<html>login page</html>"
    dest = tmp_path / "plan.ics"
    with pytest.raises(ValueError, match="BEGIN:VCALENDAR"):
        download_export([{"name": "session", "value": "abc"}], export_url, dest)
    assert not dest.exists()
