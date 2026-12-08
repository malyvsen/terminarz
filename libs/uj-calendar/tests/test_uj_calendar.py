import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from providers_config import UjOpenConfig
from uj_calendar import collect_uj_open, match_venue, parse_day

WARSAW = ZoneInfo("Europe/Warsaw")

_CENTER_ICS = (
    "/gen/event.ics?start=20261211T180000&end=20261211T193000"
    "&summary=Wyk%C5%82ad%20o%20Krakowie"
    "&location=Collegium%20Novum%20UJ%2C%20sala%20nr%2030"
    "&description=Ciekawe&email="
)
_RUCZAJ_ICS = (
    "/gen/event.ics?start=20261211T180000&end=20261211T193000"
    "&summary=Bli%C5%BCej%20Nauki"
    "&location=Wydzia%C5%82%20Fizyki%2C%20ul.%20%C5%81ojasiewicza%2011"
    "&description=Fizyka&email="
)
_UNKNOWN_ICS = (
    "/gen/event.ics?start=20261212T170000&end=20261212T183000"
    "&summary=Tajemniczy%20wyk%C5%82ad"
    "&location=Kawiarnia%20Naukowa%2C%20ul.%20Nowa%209"
    "&description=Nowe&email="
)

CENTER_HTML = f"""
<div class="post-excerpt--calendar">
  <a href="/kalendarz/-/journal_content/56_INSTANCE_x/10172/1">more</a>
  <a href="{_CENTER_ICS}">iCal</a>
</div>
"""

RUCZAJ_HTML = f"""
<div class="post-excerpt--calendar">
  <a href="/kalendarz/-/journal_content/56_INSTANCE_x/10172/2">more</a>
  <a href="{_RUCZAJ_ICS}">iCal</a>
</div>
"""

UNKNOWN_HTML = f"""
<div class="post-excerpt--calendar">
  <a href="{_UNKNOWN_ICS}">iCal</a>
</div>
"""


def _window():
    start = datetime(2026, 12, 11, 0, 0, tzinfo=WARSAW)
    end = datetime(2026, 12, 13, 0, 0, tzinfo=WARSAW)
    return start, end


def test_center_event_kept():
    start, end = _window()
    events = collect_uj_open(
        start, end, UjOpenConfig(), fetch_fn=lambda day: CENTER_HTML
    )
    assert len(events) == 1
    event = events[0]
    assert event.provider == "uj_open"
    assert event.subject == "Wykład otwarty"
    assert event.kind == "lecture"
    assert event.title == "Wykład o Krakowie"
    assert event.location == "Collegium Novum UJ, sala nr 30"
    assert match_venue(event.location) is not None


def test_ruczaj_event_dropped(caplog):
    start, end = _window()
    with caplog.at_level(logging.INFO):
        events = collect_uj_open(
            start, end, UjOpenConfig(), fetch_fn=lambda day: RUCZAJ_HTML
        )
    assert events == []


def test_unknown_venue_warned_and_kept(caplog):
    start, end = _window()
    with caplog.at_level(logging.WARNING):
        events = collect_uj_open(
            start, end, UjOpenConfig(), fetch_fn=lambda day: UNKNOWN_HTML
        )
    assert len(events) == 1
    assert "Kawiarnia Naukowa, ul. Nowa 9" in events[0].location
    assert any(
        "Kawiarnia Naukowa, ul. Nowa 9" in record.message for record in caplog.records
    )


def test_parse_day_deduplicates_and_cleans():
    html = CENTER_HTML + CENTER_HTML
    lectures = parse_day(html, "https://www.uj.edu.pl/kalendarz/wyklady?day=20261211")
    assert len(lectures) == 1
    assert lectures[0].title == "Wykład o Krakowie"
