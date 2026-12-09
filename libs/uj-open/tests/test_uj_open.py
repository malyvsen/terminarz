import logging
from dataclasses import replace
from datetime import date, time

import pytest
from uj_open import (
    Judgment,
    ProgramJudgment,
    ProgramMeeting,
    RawEvent,
    collect_uj_open,
    detail_url,
    event_from_raw,
    extract_article_ids,
    parse_detail,
)

LISTING = """
<a href="https://www.uj.edu.pl/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/161933757">a</a>
<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/161720339">b</a>
<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/161933757">dup</a>
"""

SINGLE = """
<h2 class="page-sub-heading__title">Przyk&#322;adowy wyk&#322;ad</h2>
<div class="event-section">
  <div class="event-section__list-item">
    <span class="event-section__list-title">Data:</span>
    <span class="event-section__list-content">09.12.2026</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Czas rozpocz&#281;cia:</span>
    <span class="event-section__list-content">16.00</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Miejsce:</span>
    <span class="event-section__list-content">Aula Collegium Novum UJ</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Organizator:</span>
    <span class="event-section__list-content">Stowarzyszenie Absolwent&#243;w</span>
  </div>
</div>
<div class="article__content">
  <p class="article__description">Zaproszenie na wyk&#322;ad otwarty.</p>
</div>
</article>
"""

RANGE = SINGLE.replace("09.12.2026", "10.12.2026 - 11.12.2026").replace(
    "16.00", "11.00"
)

TIMELESS = """
<h2 class="page-sub-heading__title">Wystawa bez godziny</h2>
<div class="event-section">
  <div class="event-section__list-item">
    <span class="event-section__list-title">Data:</span>
    <span class="event-section__list-content">02.12.2026 - 31.12.2026</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Miejsce:</span>
    <span class="event-section__list-content">Biblioteka Jagiello&#324;ska</span>
  </div>
</div>
<div class="article__content"><p>Opis wystawy.</p></div>
</article>
"""

POLLUTED = """
<html><head><style>
.article__content { margin: 0 auto; padding: 1rem; }
.calendar-nav { display: flex; gap: 1rem; }
.event-section__list-title { font-weight: bold; }
</style></head><body>
<nav class="calendar-nav">Stycze&#324; Luty Marzec</nav>
<h2 class="page-sub-heading__title">Wyk&#322;ad czysty</h2>
<div class="event-section">
  <div class="event-section__list-item">
    <span class="event-section__list-title">Data:</span>
    <span class="event-section__list-content">09.12.2026</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Czas rozpocz&#281;cia:</span>
    <span class="event-section__list-content">16.00</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Miejsce:</span>
    <span class="event-section__list-content">Aula Collegium Novum UJ</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Organizator:</span>
    <span class="event-section__list-content">Stowarzyszenie Absolwent&#243;w</span>
  </div>
</div>
<div class="article__content">
  <p>Rzeczywisty opis wyk&#322;adu.</p>
</div>
</article>
"""


CYCLE = """
<h2 class="page-sub-heading__title">Bli&#380;ej Nauki</h2>
<div class="event-section">
  <div class="event-section__list-item">
    <span class="event-section__list-title">Data:</span>
    <span class="event-section__list-content">06.10.2026 - 15.12.2026</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Czas rozpocz&#281;cia:</span>
    <span class="event-section__list-content">18.00</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Miejsce:</span>
    <span class="event-section__list-content">Wydzia&#322; Fizyki</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Witryna internetowa wydarzenia:</span>
    <span class="event-section__list-content">https://blizejnauki.fais.uj.edu.pl</span>
  </div>
</div>
<div class="article__content">
  <p>Cykl wyk&#322;ad&#243;w popularnonaukowych.</p>
</div>
</article>
"""

PROGRAM_PAGE = """
<html><head><style>.meeting { color: red; }</style></head><body>
<h1>Bliżej Nauki: program</h1>
<ul>
  <li>9 grudnia 2026, godz. 18:00</li>
  <li>11 grudnia 2026, godz. 18:00</li>
</ul>
<p>Ostatnie spotkanie: 18 grudnia 2026.</p>
</body></html>
"""


def _raw(**overrides: object) -> RawEvent:
    base = RawEvent(
        article_id="1",
        url=detail_url("1"),
        title="Przykładowy wykład",
        date_start=date(2026, 12, 9),
        date_end=date(2026, 12, 9),
        start_clock=time(16, 0),
        end_clock=None,
        venue="Aula Collegium Novum UJ",
        organizer="Stowarzyszenie Absolwentów",
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def test_listing_union_dedupes():
    assert extract_article_ids(LISTING) == {"161933757", "161720339"}


def test_parse_single_day_fields():
    raw = parse_detail("161933757", detail_url("161933757"), SINGLE)
    assert raw.title == "Przykładowy wykład"
    assert (raw.date_start, raw.date_end) == (date(2026, 12, 9), date(2026, 12, 9))
    assert raw.start_clock == time(16, 0)
    assert raw.end_clock is None
    assert raw.venue == "Aula Collegium Novum UJ"
    assert raw.organizer == "Stowarzyszenie Absolwentów"
    assert "Zaproszenie" in raw.description


def test_body_text_starts_at_real_content_div():
    raw = parse_detail("9", detail_url("9"), POLLUTED)
    assert raw.description == "Rzeczywisty opis wykładu."
    assert "margin" not in raw.description
    assert "Styczeń" not in raw.description


def test_parse_range_and_colon_clock():
    raw = parse_detail("2", detail_url("2"), SINGLE.replace("16.00", "17:00"))
    assert raw.start_clock == time(17, 0)
    ranged = parse_detail("3", detail_url("3"), RANGE)
    assert (ranged.date_start, ranged.date_end) == (
        date(2026, 12, 10),
        date(2026, 12, 11),
    )


def test_single_maps_with_two_hour_fallback():
    (event,) = [event for event in [event_from_raw(_raw())] if event is not None]
    assert event.provider == "uj-open"
    assert event.title == "Przykładowy wykład"
    assert event.subject == "Przykładowy wykład"
    assert event.kind == "open"
    assert event.start.isoformat() == "2026-12-09T16:00:00+01:00"
    assert event.end.isoformat() == "2026-12-09T18:00:00+01:00"
    assert event.source.row == "1"
    assert "Aula Collegium Novum" in event.location


def test_multi_day_dropped():
    assert event_from_raw(_raw(date_end=date(2026, 12, 11))) is None


def test_timeless_single_dropped():
    assert event_from_raw(_raw(start_clock=None)) is None


def test_overlong_occurrence_dropped():
    assert event_from_raw(_raw(start_clock=time(16, 0), end_clock=time(20, 0))) is None


def test_collect_uses_fake_judge_and_sweeps_weekly(tmp_path):
    seen_days: list[date] = []

    def fake_listing(day: date) -> str:
        seen_days.append(day)
        return LISTING

    details = {"161933757": SINGLE, "161720339": TIMELESS}

    def fake_detail(article_id: str) -> str:
        return details[article_id]

    events = collect_uj_open(
        date(2026, 12, 8),
        date(2026, 12, 22),
        tmp_path,
        fetch_listing=fake_listing,
        fetch_detail=fake_detail,
        judge=lambda raw: Judgment(),
    )
    assert seen_days == [date(2026, 12, 8), date(2026, 12, 15), date(2026, 12, 22)]
    assert len(events) == 1
    assert events[0].start.isoformat() == "2026-12-09T16:00:00+01:00"


def test_collect_skips_failing_article(tmp_path, caplog):
    listing = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/1">a</a>'
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/2">b</a>'
    )

    def fake_detail(article_id: str) -> str:
        if article_id == "1":
            raise TimeoutError("slow detail page")
        return SINGLE

    with caplog.at_level(logging.WARNING, logger="uj_open.collect"):
        events = collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 8),
            tmp_path,
            fetch_listing=lambda day: listing,
            fetch_detail=fake_detail,
            judge=lambda raw: Judgment(),
        )

    assert len(events) == 1
    assert events[0].source.row == "2"
    assert any("Skipping UJ article 1" in message for message in caplog.messages)


def test_collect_skips_failing_listing_day(tmp_path, caplog):
    good = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/7">g</a>'
    )

    def fake_listing(day: date) -> str:
        if day == date(2026, 12, 15):
            raise TimeoutError("slow listing page")
        return good

    with caplog.at_level(logging.WARNING, logger="uj_open.collect"):
        events = collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 22),
            tmp_path,
            fetch_listing=fake_listing,
            fetch_detail=lambda article_id: SINGLE,
            judge=lambda raw: Judgment(),
        )

    assert len(events) == 1
    assert events[0].source.row == "7"
    assert any("Skipping UJ listing" in message for message in caplog.messages)


def test_collect_skips_malformed_article(tmp_path, caplog):
    listing = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/1">a</a>'
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/2">b</a>'
    )

    def fake_detail(article_id: str) -> str:
        if article_id == "1":
            return "<h2>no usable fields here</h2>"
        return SINGLE

    with caplog.at_level(logging.WARNING, logger="uj_open.collect"):
        events = collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 8),
            tmp_path,
            fetch_listing=lambda day: listing,
            fetch_detail=fake_detail,
            judge=lambda raw: Judgment(),
        )

    assert len(events) == 1
    assert events[0].source.row == "2"
    assert any("Skipping UJ article 1" in message for message in caplog.messages)


def test_collect_judge_errors_still_raise(tmp_path):
    listing = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/1">a</a>'
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/2">b</a>'
    )

    def _boom(raw) -> Judgment:
        raise ValueError("judge exploded")

    with pytest.raises(ValueError, match="judge exploded"):
        collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 8),
            tmp_path,
            fetch_listing=lambda day: listing,
            fetch_detail=lambda article_id: SINGLE,
            judge=_boom,
        )


def _cycle_program(raw: RawEvent, page_text: str) -> ProgramJudgment:
    assert "<" not in page_text and "color" not in page_text
    assert raw.article_id == "42"
    return ProgramJudgment(
        meetings=(
            ProgramMeeting(day=9, month=12, year=2026),
            ProgramMeeting(day=11, month=12, year=2026),
            ProgramMeeting(day=18, month=12, year=2026),
            ProgramMeeting(day=25, month=12, year=2026),
        ),
        note="Terminy z listy na stronie programu.",
    )


def _cycle_collect_kwargs(tmp_path, program_judge=None, fetch_program=None):
    listing = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/42">c</a>'
    )
    details = {"42": CYCLE}
    return dict(
        fetch_listing=lambda day: listing,
        fetch_detail=lambda article_id: details[article_id],
        fetch_program=(
            fetch_program if fetch_program is not None else lambda url: PROGRAM_PAGE
        ),
        judge=lambda raw: Judgment(),
        program_judge=program_judge if program_judge is not None else _cycle_program,
    )


def test_collect_expands_cycle_from_program_page(tmp_path):
    events = collect_uj_open(
        date(2026, 12, 8),
        date(2026, 12, 22),
        tmp_path,
        **_cycle_collect_kwargs(tmp_path),
    )
    assert [e.start.isoformat() for e in events] == [
        "2026-12-09T18:00:00+01:00",
        "2026-12-11T18:00:00+01:00",
        "2026-12-18T18:00:00+01:00",
    ]
    assert all(e.provider == "uj-open" for e in events)


def test_collect_program_fetch_failure_falls_back(tmp_path):
    def _boom(url: str) -> str:
        raise ConnectionError("program page unreachable")

    events = collect_uj_open(
        date(2026, 12, 8),
        date(2026, 12, 22),
        tmp_path,
        **_cycle_collect_kwargs(tmp_path, fetch_program=_boom),
    )
    assert events == []


def test_collect_broken_program_judge_falls_back_but_keeps_sweep(tmp_path):
    listing = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/42">c</a>'
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/1">s</a>'
    )
    details = {"42": CYCLE, "1": SINGLE}

    def _boom(raw: RawEvent, page_text: str) -> ProgramJudgment:
        raise ValueError("LLM returned garbage")

    events = collect_uj_open(
        date(2026, 12, 8),
        date(2026, 12, 22),
        tmp_path,
        fetch_listing=lambda day: listing,
        fetch_detail=lambda article_id: details[article_id],
        fetch_program=lambda url: PROGRAM_PAGE,
        judge=lambda raw: Judgment(),
        program_judge=_boom,
    )
    assert [e.start.isoformat() for e in events] == ["2026-12-09T16:00:00+01:00"]


def test_collect_caches_program_judgments_by_page_hash(tmp_path):
    pages = [PROGRAM_PAGE]
    calls = {"count": 0}

    def _judge(raw: RawEvent, page_text: str) -> ProgramJudgment:
        calls["count"] += 1
        return ProgramJudgment(
            meetings=(ProgramMeeting(day=9, month=12, year=2026),),
        )

    kwargs = _cycle_collect_kwargs(
        tmp_path, program_judge=_judge, fetch_program=lambda url: pages[0]
    )
    first = collect_uj_open(date(2026, 12, 8), date(2026, 12, 9), tmp_path, **kwargs)
    assert len(first) == 1
    assert calls["count"] == 1
    second = collect_uj_open(date(2026, 12, 8), date(2026, 12, 9), tmp_path, **kwargs)
    assert len(second) == 1
    assert calls["count"] == 1
    pages[0] = PROGRAM_PAGE + "<p>Bonus: 10 grudnia 2026.</p>"
    third = collect_uj_open(date(2026, 12, 8), date(2026, 12, 9), tmp_path, **kwargs)
    assert len(third) == 1
    assert calls["count"] == 2
