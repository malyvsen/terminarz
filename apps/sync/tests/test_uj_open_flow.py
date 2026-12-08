from datetime import datetime
from zoneinfo import ZoneInfo

from providers_config import ProvidersConfig, UjOpenConfig
from schedule_types import Event, SourceLocator
from sync import RunOptions, run_providers
from sync.uj_open_flow import collect_ujopen
from uj_open import Judgment

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=ZoneInfo("Europe/Warsaw"))


def _event(day="2026-12-09"):
    year, month, day_no = (int(part) for part in day.split("-"))
    return Event(
        provider="uj-open",
        title="Wykład otwarty",
        start=datetime(year, month, day_no, 16, 0, tzinfo=NOW.tzinfo),
        end=datetime(year, month, day_no, 18, 0, tzinfo=NOW.tzinfo),
        subject="Wykład otwarty",
        kind="open",
        source=SourceLocator(url="https://www.uj.edu.pl/kalendarz"),
    )


class FakeService:
    def __init__(self):
        self.calendars: dict[str, str] = {}
        self.events: dict[str, list[dict]] = {}
        self.writes = 0
        self._next = 1

    def find_calendar(self, name):
        return self.calendars.get(name)

    def create_calendar(self, name, time_zone):
        self.writes += 1
        calendar_id = f"cal{self._next}"
        self._next += 1
        self.calendars[name] = calendar_id
        self.events[calendar_id] = []
        return calendar_id

    def list_events(self, calendar_id, time_min, time_max, page_token=None):
        return ([], None)

    def insert_event(self, calendar_id, body):
        self.writes += 1
        stored = dict(body)
        stored["id"] = f"ev{self._next}"
        self._next += 1
        self.events.setdefault(calendar_id, []).append(stored)
        return dict(stored)

    def patch_event(self, calendar_id, body):
        raise AssertionError("no patch expected")

    def delete_event(self, calendar_id, event_id):
        raise AssertionError("no delete expected")


def test_collect_ujopen_passes_config_and_window(tmp_path):
    seen = {}

    def _listing(day):
        seen["start"] = seen.get("start", day)
        seen["end"] = day
        return '<a href="/kalendarz/-/journal_content/56_INSTANCE_X/10172/9">x</a>'

    detail = """
    <h2 class="page-sub-heading__title">Wykład otwarty</h2>
    <div class="event-section">
      <div class="event-section__list-item">
        <span class="event-section__list-title">Data:</span>
        <span class="event-section__list-content">09.12.2026</span>
      </div>
      <div class="event-section__list-item">
        <span class="event-section__list-title">Czas rozpoczęcia:</span>
        <span class="event-section__list-content">16.00</span>
      </div>
    </div>
    <div class="article__content"><p>Opis.</p></div>
    </article>
    """
    events = collect_ujopen(
        UjOpenConfig(),
        datetime(2026, 12, 8, tzinfo=NOW.tzinfo),
        datetime(2026, 12, 23, tzinfo=NOW.tzinfo),
        tmp_path,
        fetch_listing=_listing,
        fetch_detail=lambda article_id: detail,
        judge=lambda raw: Judgment(),
    )
    assert len(events) == 1
    assert events[0].start.isoformat() == "2026-12-09T16:00:00+01:00"
    assert seen["end"].isoformat() == "2026-12-22"


def test_uj_open_dry_run_performs_no_writes(tmp_path):
    config = ProvidersConfig(uj_open=UjOpenConfig())
    options = RunOptions(
        providers=("uj-open",), state_dir=tmp_path, now=NOW, dry_run=True
    )
    service = FakeService()
    results = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        uj_open_fetcher=lambda start, end, state_dir: [_event()],
    )
    assert results["uj-open"].inserted == 1
    assert service.writes == 0


def test_uj_open_real_run_writes_calendar(tmp_path):
    config = ProvidersConfig(uj_open=UjOpenConfig())
    options = RunOptions(providers=("uj-open",), state_dir=tmp_path, now=NOW)
    service = FakeService()
    results = run_providers(
        config,
        options,
        service_factory=lambda d: service,
        uj_open_fetcher=lambda start, end, state_dir: [_event()],
    )
    assert results["uj-open"].inserted == 1
    assert service.writes > 0
    assert "UJ Otwarty" in service.calendars
