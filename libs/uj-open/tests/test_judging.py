import logging
from dataclasses import replace
from datetime import date, time

import pytest
from uj_open import (
    Judgment,
    RawEvent,
    WeeklyRecurrence,
    build_prompt,
    collect_uj_open,
    detail_url,
    events_for_judged,
    load_cache,
    parse_judgment,
)


def _raw(article_id: str = "1", **overrides: object) -> RawEvent:
    base = RawEvent(
        article_id=article_id,
        url=detail_url(article_id),
        title="Tytuł wydarzenia",
        date_start=date(2026, 12, 9),
        date_end=date(2026, 12, 9),
        start_clock=None,
        end_clock=None,
        description="Treść ogłoszenia.",
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


PAID = {
    "admission": "paid",
    "admission_note": "Opłata konferencyjna wynosi 450 zł.",
    "recurring": False,
    "recurrence": None,
}
FREE = {
    "admission": "free",
    "admission_note": "Wstęp wolny.",
    "recurring": False,
    "recurrence": None,
}
WEEKLY = {
    "admission": "unknown",
    "admission_note": None,
    "recurring": True,
    "recurrence": {"weekday": "czwartek", "start": "08:30", "end": "10:00"},
}
SILENT = {
    "admission": "unknown",
    "admission_note": None,
    "recurring": False,
    "recurrence": None,
}

START = date(2026, 12, 8)
END = date(2026, 12, 22)


def test_paid_judgment_with_quote():
    judgment = parse_judgment(PAID)
    assert judgment.admission == "paid"
    assert judgment.admission_note == "Opłata konferencyjna wynosi 450 zł."


def test_free_judgment_with_quote():
    judgment = parse_judgment(FREE)
    assert judgment.admission == "free"
    assert judgment.admission_note == "Wstęp wolny."


def test_weekly_judgment_shape():
    judgment = parse_judgment(WEEKLY)
    assert judgment.recurring
    assert judgment.recurrence == WeeklyRecurrence(
        weekday="czwartek", start="08:30", end="10:00"
    )


def test_silent_judgment_is_unknown():
    judgment = parse_judgment(SILENT)
    assert judgment.admission == "unknown"
    assert judgment.admission_note is None
    assert not judgment.recurring


@pytest.mark.parametrize(
    "data",
    [
        {**PAID, "admission": "sometimes"},
        {**PAID, "admission_note": "  "},
        {**WEEKLY, "recurring": "yes"},
        {
            **WEEKLY,
            "recurrence": {"weekday": "thursday", "start": "08:30", "end": "10:00"},
        },
        {
            **WEEKLY,
            "recurrence": {"weekday": "czwartek", "start": "8:30", "end": "10:00"},
        },
        {
            **WEEKLY,
            "recurrence": {"weekday": "czwartek", "start": "10:00", "end": "08:30"},
        },
        {**WEEKLY, "recurrence": {"kind": "monthly"}},
    ],
)
def test_bad_judgments_fail_loud(data):
    with pytest.raises(ValueError):
        parse_judgment(data)


def test_prompt_carries_full_text_only():
    raw = _raw(description="Pełna treść ogłoszenia o wykładzie.")
    prompt = build_prompt(raw)
    assert "Pełna treść ogłoszenia o wykładzie." in prompt
    assert "Tytuł wydarzenia" in prompt
    long_raw = _raw(description="x" * 20000)
    assert len(build_prompt(long_raw)) <= 6000 + 1500


def test_prompt_pins_structured_fields():
    raw = _raw(
        date_start=date(2026, 12, 10),
        date_end=date(2026, 12, 11),
        start_clock=time(16, 0),
        end_clock=time(18, 0),
        venue="Aula Collegium Novum UJ",
        organizer="Stowarzyszenie Absolwentów",
    )
    prompt = build_prompt(raw)
    assert "10.12.2026 - 11.12.2026" in prompt
    assert "16:00" in prompt
    assert "18:00" in prompt
    assert "Aula Collegium Novum UJ" in prompt
    assert "Stowarzyszenie Absolwentów" in prompt


def test_prompt_pins_single_day():
    prompt = build_prompt(_raw(date_start=date(2026, 12, 9)))
    assert "09.12.2026" in prompt


def test_skip_paid_drops_paid():
    raw = _raw(start_clock=time(16, 0))
    assert events_for_judged(raw, parse_judgment(PAID), START, END) == []
    kept = events_for_judged(
        raw,
        parse_judgment(PAID),
        date(2026, 12, 8),
        date(2026, 12, 22),
        skip_paid=False,
    )
    assert len(kept) == 1
    assert "Opłata konferencyjna wynosi 450 zł." in kept[0].description


def test_free_note_lands_in_description():
    raw = _raw(start_clock=time(17, 0))
    (event,) = events_for_judged(raw, parse_judgment(FREE), START, END)
    assert "Wstęp wolny." in event.description


def test_weekly_expands_per_week_in_window():
    raw = _raw(
        date_start=date(2026, 10, 8),
        date_end=date(2027, 1, 28),
        description="Cykl wykładów w czwartki.",
    )
    events = events_for_judged(raw, parse_judgment(WEEKLY), START, END)
    assert [e.start.isoformat() for e in events] == [
        "2026-12-10T08:30:00+01:00",
        "2026-12-17T08:30:00+01:00",
    ]
    assert all(e.end.hour == 10 and e.provider == "uj-open" for e in events)


def test_weekly_overlong_occurrence_dropped():
    raw = _raw(date_start=date(2026, 10, 8), date_end=date(2027, 1, 28))
    long_weekly = parse_judgment(
        {
            **WEEKLY,
            "recurrence": {"weekday": "czwartek", "start": "08:30", "end": "13:30"},
        }
    )
    assert events_for_judged(raw, long_weekly, START, END) == []


def test_unparseable_recurrence_falls_back_to_single(caplog):
    raw = _raw(start_clock=time(16, 0))
    judgment = Judgment(recurring=True, recurrence=None)
    with caplog.at_level(logging.WARNING):
        (event,) = events_for_judged(raw, judgment, START, END)
    assert event.start.hour == 16
    assert any("Falling back" in message for message in caplog.messages)


def test_recurrence_without_flag_still_expands():
    raw = _raw(
        date_start=date(2026, 10, 8),
        date_end=date(2027, 1, 28),
    )
    judgment = Judgment(recurring=False, recurrence=parse_judgment(WEEKLY).recurrence)
    events = events_for_judged(raw, judgment, START, END)
    assert len(events) == 2


def test_collect_caches_judgments(tmp_path):
    listing = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/7">x</a>'
    )
    detail = """
    <h2 class="page-sub-heading__title">Wykład cichy</h2>
    <div class="event-section">
      <div class="event-section__list-item">
        <span class="event-section__list-title">Data:</span>
        <span class="event-section__list-content">09.12.2026</span>
      </div>
      <div class="event-section__list-item">
        <span class="event-section__list-title">Czas rozpocz&#281;cia:</span>
        <span class="event-section__list-content">16.00</span>
      </div>
    </div>
    <div class="article__content"><p>Opis.</p></div>
    </article>
    """
    calls = {"count": 0}

    def _judge(raw: RawEvent) -> Judgment:
        calls["count"] += 1
        return parse_judgment(SILENT)

    first = collect_uj_open(
        date(2026, 12, 8),
        date(2026, 12, 9),
        tmp_path,
        fetch_listing=lambda day: listing,
        fetch_detail=lambda article_id: detail,
        judge=_judge,
    )
    assert len(first) == 1
    assert calls["count"] == 1
    cached = load_cache(tmp_path / "uj-open-judgments.json")
    assert cached["7"]["admission"] == "unknown"

    def _boom(raw: RawEvent) -> Judgment:
        raise AssertionError("cache must avoid the judge")

    second = collect_uj_open(
        date(2026, 12, 8),
        date(2026, 12, 9),
        tmp_path,
        fetch_listing=lambda day: listing,
        fetch_detail=lambda article_id: detail,
        judge=_boom,
    )
    assert len(second) == 1
    assert calls["count"] == 1
