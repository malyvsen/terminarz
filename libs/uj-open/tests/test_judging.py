import logging
from dataclasses import replace
from datetime import date, time, timedelta

import pytest
from uj_open import (
    MAX_PROGRAM_MEETINGS,
    PAGE_BUDGET_CHARS,
    PROMPT_BUDGET_CHARS,
    Judgment,
    ProgramJudgment,
    ProgramMeeting,
    RawEvent,
    WeeklyRecurrence,
    build_program_prompt,
    build_prompt,
    collect_uj_open,
    detail_url,
    events_for_judged,
    events_for_program,
    is_program_candidate,
    load_cache,
    parse_judgment,
    parse_program_judgment,
    resolve_program_judgment,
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


# Program meetings read off the linked program page.
def _cycle(article_id: str = "1") -> RawEvent:
    return _raw(
        article_id,
        date_start=date(2026, 10, 6),
        date_end=date(2026, 12, 15),
        start_clock=time(18, 0),
        website="https://blizejnauki.fais.uj.edu.pl",
    )


GOOD_PROGRAM = {
    "meetings": [
        {
            "day": 6,
            "month": 10,
            "year": 2026,
            "start": "18:00",
            "end": "20:00",
            "title": "Wykład inauguracyjny",
        },
        {
            "day": 9,
            "month": 12,
            "year": 2026,
            "start": None,
            "end": None,
            "title": None,
        },
    ],
    "note": "Lista terminów na stronie programu.",
}


def test_parse_program_judgment_round_trip():
    program = parse_program_judgment(GOOD_PROGRAM)
    assert program.note == "Lista terminów na stronie programu."
    (first, second) = program.meetings
    assert (first.day, first.month, first.year) == (6, 10, 2026)
    assert (first.start, first.end) == ("18:00", "20:00")
    assert first.title == "Wykład inauguracyjny"
    assert (second.start, second.end, second.title) == (None, None, None)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"meetings": None},
        {"meetings": [{"month": 10, "year": 2026}]},
        {"meetings": [{"day": True, "month": 10, "year": 2026}]},
        {"meetings": [{"day": 30, "month": 2, "year": 2026}]},
        {"meetings": [{"day": 9, "month": 12, "year": 2026, "start": "9:00"}]},
        {"meetings": [{"day": 9, "month": 12, "year": 2026, "start": "25:00"}]},
        {"meetings": [{"day": 9, "month": 12, "year": 2026, "start": 1800}]},
        {
            "meetings": [
                {
                    "day": 9,
                    "month": 12,
                    "year": 2026,
                    "start": "18:00",
                    "end": "17:00",
                }
            ]
        },
        {"meetings": [{"day": 9, "month": 12, "year": 2026, "title": "  "}]},
        {"meetings": ["2026-12-09"]},
        {"meetings": [], "note": 123},
    ],
)
def test_bad_program_judgments_fail_loud(data):
    with pytest.raises(ValueError):
        parse_program_judgment(data)


def test_program_prompt_carries_page_and_range():
    prompt = build_program_prompt(_cycle(), "6 października 2026, godz. 18:00")
    assert "06.10.2026 - 15.12.2026" in prompt
    assert "6 października 2026" in prompt
    assert '"day"' in prompt


def test_is_program_candidate_needs_span_start_and_url():
    assert is_program_candidate(_cycle())
    assert not is_program_candidate(_raw(start_clock=time(18, 0)))
    assert not is_program_candidate(
        _raw(
            date_start=date(2026, 10, 6),
            date_end=date(2026, 12, 15),
            start_clock=time(18, 0),
        )
    )
    assert not is_program_candidate(
        _raw(
            date_start=date(2026, 10, 6),
            date_end=date(2026, 12, 15),
            website="https://blizejnauki.fais.uj.edu.pl",
        )
    )
    assert not is_program_candidate(
        _raw(
            date_start=date(2026, 10, 6),
            date_end=date(2026, 12, 15),
            start_clock=time(18, 0),
            website="Sala 101",
        )
    )


def test_program_meetings_expand_in_window():
    program = ProgramJudgment(
        meetings=(
            ProgramMeeting(day=9, month=12, year=2026),
            ProgramMeeting(
                day=11,
                month=12,
                year=2026,
                start="17:00",
                end="19:00",
                title="Spotkanie gościnne",
            ),
            ProgramMeeting(day=25, month=12, year=2026),
        ),
        note="Terminy ze strony programu.",
    )
    events = events_for_program(
        _cycle(), program, parse_judgment(SILENT), START, END, skip_paid=False
    )
    assert [e.start.isoformat() for e in events] == [
        "2026-12-09T18:00:00+01:00",
        "2026-12-11T17:00:00+01:00",
    ]
    assert [e.end.isoformat() for e in events] == [
        "2026-12-09T20:00:00+01:00",
        "2026-12-11T19:00:00+01:00",
    ]
    assert events[0].title == "Tytuł wydarzenia"
    assert events[1].title == "Spotkanie gościnne"


def test_program_out_of_range_kept_with_loud_log(caplog):
    program = ProgramJudgment(
        meetings=(ProgramMeeting(day=18, month=12, year=2026),),
    )
    with caplog.at_level(logging.WARNING):
        (event,) = events_for_program(
            _cycle(), program, parse_judgment(SILENT), START, END
        )
    assert event.start.isoformat() == "2026-12-18T18:00:00+01:00"
    assert any("outside article range" in message for message in caplog.messages)


def test_program_cap_drops_loudly(caplog):
    first = date(2026, 12, 1)
    meetings = tuple(
        ProgramMeeting(
            day=(first + timedelta(days=index)).day,
            month=(first + timedelta(days=index)).month,
            year=(first + timedelta(days=index)).year,
        )
        for index in range(MAX_PROGRAM_MEETINGS + 1)
    )
    with caplog.at_level(logging.WARNING):
        assert (
            events_for_program(
                _cycle(),
                ProgramJudgment(meetings=meetings),
                parse_judgment(SILENT),
                START,
                END,
            )
            == []
        )
    assert any("over cap" in message for message in caplog.messages)


def test_program_bad_meeting_time_drops_loudly(caplog):
    program = ProgramJudgment(
        meetings=(ProgramMeeting(day=9, month=12, year=2026, end="15:00"),),
    )
    with caplog.at_level(logging.WARNING):
        assert (
            events_for_program(_cycle(), program, parse_judgment(SILENT), START, END)
            == []
        )
    assert any("Dropping program meeting" in message for message in caplog.messages)


def test_program_overlong_occurrence_dropped():
    program = ProgramJudgment(
        meetings=(
            ProgramMeeting(day=9, month=12, year=2026, start="16:00", end="20:00"),
        ),
    )
    assert (
        events_for_program(_cycle(), program, parse_judgment(SILENT), START, END) == []
    )


def test_program_paid_skipped():
    program = ProgramJudgment(
        meetings=(ProgramMeeting(day=9, month=12, year=2026),),
    )
    assert events_for_program(_cycle(), program, parse_judgment(PAID), START, END) == []
    (event,) = events_for_program(
        _cycle(), program, parse_judgment(PAID), START, END, skip_paid=False
    )
    assert "Opłata konferencyjna wynosi 450 zł." in event.description


def test_program_note_lands_in_logs(caplog):
    program = ProgramJudgment(
        meetings=(ProgramMeeting(day=9, month=12, year=2026),),
        note="Terminy z listy na dole strony.",
    )
    with caplog.at_level(logging.INFO):
        events_for_program(_cycle(), program, parse_judgment(SILENT), START, END)
    assert any("Terminy z listy" in message for message in caplog.messages)


def test_program_budget_overflow_fails_fast():
    def _boom(raw: RawEvent, page_text: str) -> ProgramJudgment:
        raise AssertionError("over-budget page must not reach the judge")

    with pytest.raises(ValueError, match=r"exceeds budget"):
        resolve_program_judgment(
            _cycle(), "x" * (PAGE_BUDGET_CHARS + 1), {}, program_judge=_boom
        )


# Admission and weekly recurrence.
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
    overhead = len(build_prompt(_raw(description="")))
    assert len(build_prompt(long_raw)) <= overhead + PROMPT_BUDGET_CHARS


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
