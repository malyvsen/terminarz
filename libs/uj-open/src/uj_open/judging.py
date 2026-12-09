"""Local-LLM judgment of admission and recurrence, isolated from the rest.

The LLM-facing `Judgment` type lives next to the judging call and is
converted to `Event`s at the edge. Code types (dates, datetimes) are
derived from the LLM's Polish weekday names and `HH:MM` strings.
"""

import hashlib
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date as Date
from datetime import time as Time
from datetime import timedelta
from pathlib import Path

from ollama import DEFAULT_HOST, complete_json, ensure_server
from schedule_types import Event

from .mapping import DEFAULT_MAX_DURATION_HOURS, event_from_raw
from .scraping import RawEvent, program_url

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_MODEL",
    "JUDGMENT_CACHE_FILENAME",
    "MAX_PROGRAM_MEETINGS",
    "PAGE_BUDGET_CHARS",
    "Judge",
    "Judgment",
    "ProgramJudge",
    "ProgramJudgment",
    "ProgramMeeting",
    "WeeklyRecurrence",
    "build_program_prompt",
    "build_prompt",
    "events_for_judged",
    "events_for_program",
    "is_program_candidate",
    "judge_program_with_llm",
    "judge_with_llm",
    "load_cache",
    "parse_judgment",
    "parse_program_judgment",
    "resolve_judgment",
    "resolve_program_judgment",
    "save_cache",
]

DEFAULT_MODEL = "qwen3.8:27b"
JUDGMENT_CACHE_FILENAME = "uj-open-judgments.json"
PROMPT_BUDGET_CHARS = 6000
PAGE_BUDGET_CHARS = 12000
MAX_PROGRAM_MEETINGS = 100

_WEEKDAYS = {
    "poniedziałek": 0,
    "wtorek": 1,
    "środa": 2,
    "czwartek": 3,
    "piątek": 4,
    "sobota": 5,
    "niedziela": 6,
}

_ADMISSIONS = ("free", "paid", "unknown")
_CLOCK_RE = re.compile(r"(\d{2}):(\d{2})")


@dataclass(frozen=True)
class WeeklyRecurrence:
    weekday: str
    start: str
    end: str


@dataclass(frozen=True)
class Judgment:
    admission: str = "unknown"
    admission_note: str | None = None
    recurring: bool = False
    recurrence: WeeklyRecurrence | None = None


@dataclass(frozen=True)
class ProgramMeeting:
    day: int
    month: int
    year: int
    start: str | None = None
    end: str | None = None
    title: str | None = None


@dataclass(frozen=True)
class ProgramJudgment:
    meetings: tuple[ProgramMeeting, ...] = ()
    note: str | None = None


Judge = Callable[[RawEvent], Judgment]
ProgramJudge = Callable[[RawEvent, str], ProgramJudgment]


def _parse_clock(text: str, where: str) -> Time:
    match = _CLOCK_RE.fullmatch(text.strip())
    if match is None:
        raise ValueError(f"Bad weekly clock {text!r} in {where}")
    try:
        return Time(int(match.group(1)), int(match.group(2)))
    except ValueError:
        raise ValueError(f"Bad weekly clock {text!r} in {where}") from None


def parse_judgment(data: dict) -> Judgment:
    admission = data.get("admission")
    if admission not in _ADMISSIONS:
        raise ValueError(f"Unknown admission {admission!r}")
    note = data.get("admission_note")
    if note is not None and (not isinstance(note, str) or not note.strip()):
        raise ValueError(f"Bad admission_note {note!r}")
    recurring = data.get("recurring")
    if not isinstance(recurring, bool):
        raise ValueError(f"Bad recurring flag {recurring!r}")
    recurrence = data.get("recurrence")
    weekly = None
    if recurrence is not None:
        if not isinstance(recurrence, dict):
            raise ValueError(f"Bad recurrence {recurrence!r}")
        weekday = recurrence.get("weekday")
        if weekday not in _WEEKDAYS:
            raise ValueError(f"Unknown weekday {weekday!r}")
        start = recurrence.get("start")
        end = recurrence.get("end")
        if not isinstance(start, str) or not isinstance(end, str):
            raise ValueError(f"Bad weekly times {start!r}/{end!r}")
        start_clock = _parse_clock(start, "recurrence")
        end_clock = _parse_clock(end, "recurrence")
        if end_clock <= start_clock:
            raise ValueError(f"Weekly end {end!r} not after start {start!r}")
        weekly = WeeklyRecurrence(weekday=weekday, start=start, end=end)
    return Judgment(
        admission=admission,
        admission_note=note.strip() if isinstance(note, str) else None,
        recurring=recurring,
        recurrence=weekly,
    )


def parse_program_judgment(data: dict) -> ProgramJudgment:
    raw_meetings = data.get("meetings")
    if not isinstance(raw_meetings, list):
        raise ValueError(f"Bad program meetings {raw_meetings!r}")
    meetings = tuple(
        _parse_program_meeting(item, index) for index, item in enumerate(raw_meetings)
    )
    note = data.get("note")
    if note is not None and (not isinstance(note, str) or not note.strip()):
        raise ValueError(f"Bad program note {note!r}")
    return ProgramJudgment(
        meetings=meetings,
        note=note.strip() if isinstance(note, str) else None,
    )


def _parse_program_meeting(item: object, index: int) -> ProgramMeeting:
    where = f"program meeting {index}"
    if not isinstance(item, dict):
        raise ValueError(f"Bad {where}: {item!r} is not a mapping")
    day = _parse_program_int(item.get("day"), "day", where)
    month = _parse_program_int(item.get("month"), "month", where)
    year = _parse_program_int(item.get("year"), "year", where)
    try:
        Date(year, month, day)
    except ValueError:
        raise ValueError(f"Bad {where} date {day:02d}.{month:02d}.{year}") from None
    start = item.get("start")
    start_clock = _parse_program_clock(start, where) if start is not None else None
    end = item.get("end")
    end_clock = _parse_program_clock(end, where) if end is not None else None
    if start_clock is not None and end_clock is not None and end_clock <= start_clock:
        raise ValueError(f"Bad {where}: end {end!r} not after start {start!r}")
    title = item.get("title")
    if title is not None and (not isinstance(title, str) or not title.strip()):
        raise ValueError(f"Bad {where} title {title!r}")
    return ProgramMeeting(
        day=day,
        month=month,
        year=year,
        start=start.strip() if isinstance(start, str) else None,
        end=end.strip() if isinstance(end, str) else None,
        title=title.strip() if isinstance(title, str) else None,
    )


def _parse_program_int(value: object, key: str, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Bad {where} {key} {value!r}")
    return value


def _parse_program_clock(value: object, where: str) -> Time:
    if not isinstance(value, str):
        raise ValueError(f"Bad {where} clock {value!r}")
    match = _CLOCK_RE.fullmatch(value.strip())
    if match is None:
        raise ValueError(f"Bad {where} clock {value!r}")
    try:
        return Time(int(match.group(1)), int(match.group(2)))
    except ValueError:
        raise ValueError(f"Bad {where} clock {value!r}") from None


def build_prompt(raw: RawEvent) -> str:
    text = raw.description[:PROMPT_BUDGET_CHARS]
    return (
        "Oceń ogłoszenie z kalendarza Uniwersytetu Jagiellońskiego.\n"
        f"Tytuł: {raw.title}\n"
        "Dane z kalendarza:\n"
        f"{_structured_fields(raw)}\n"
        "Tekst ogłoszenia:\n"
        f"{text}\n"
        "Zwróć wyłącznie JSON:\n"
        "{\n"
        '  "admission": "free" | "paid" | "unknown",\n'
        '  "admission_note": string | null,\n'
        '  "recurring": boolean,\n'
        '  "recurrence": null | '
        '{"weekday": "poniedziałek" | "wtorek" | "środa" | "czwartek" '
        '| "piątek" | "sobota" | "niedziela", '
        '"start": "HH:MM", "end": "HH:MM"}\n'
        "}\n"
        "Zasady:\n"
        "- Dane z kalendarza (data, godziny, miejsce, organizator) są już "
        "wyodrębnione powyżej; korzystaj z nich zamiast szukać ich w tekście.\n"
        "- paid tylko gdy tekst wprost podaje opłatę; "
        "free gdy wprost wstęp wolny lub bezpłatny; inaczej unknown.\n"
        "- admission_note to krótki dosłowny cytat uzasadniający ocenę albo null.\n"
        "- recurring ma być true tylko gdy tekst podaje regularny cotygodniowy "
        "termin; wtedy recurrence niesie polską nazwę dnia i godziny HH:MM z tekstu.\n"
        "- Gdy brak cotygodniowego terminu, recurrence ma być null."
    )


def _structured_fields(raw: RawEvent) -> str:
    lines = [f"- Data: {_format_day(raw)}"]
    if raw.start_clock is not None:
        lines.append(f"- Czas rozpoczęcia: {raw.start_clock.strftime('%H:%M')}")
    if raw.end_clock is not None:
        lines.append(f"- Czas zakończenia: {raw.end_clock.strftime('%H:%M')}")
    if raw.venue:
        lines.append(f"- Miejsce: {raw.venue}")
    if raw.organizer:
        lines.append(f"- Organizator: {raw.organizer}")
    return "\n".join(lines)


def _format_day(raw: RawEvent) -> str:
    start = raw.date_start.strftime("%d.%m.%Y")
    if raw.date_end == raw.date_start:
        return start
    return f"{start} - {raw.date_end.strftime('%d.%m.%Y')}"


def build_program_prompt(raw: RawEvent, page_text: str) -> str:
    return (
        "Przeczytaj stronę programu cyklu wydarzeń Uniwersytetu Jagiellońskiego "
        "i wypisz terminy poszczególnych spotkań.\n"
        f"Tytuł ogłoszenia: {raw.title}\n"
        f"Zakres dat ogłoszenia: {_format_day(raw)}\n"
        "Strona programu:\n"
        f"{page_text}\n"
        "Zwróć wyłącznie JSON:\n"
        "{\n"
        '  "meetings": [{"day": 6, "month": 10, "year": 2026, '
        '"start": "HH:MM" | null, "end": "HH:MM" | null, '
        '"title": string | null}],\n'
        '  "note": string | null\n'
        "}\n"
        "Zasady:\n"
        "- meetings to jawne terminy pojedynczych spotkań wymienione na stronie; "
        "daty podaj liczbami (day, month, year).\n"
        "- Wypisz wszystkie terminy ze strony, także spoza zakresu dat ogłoszenia.\n"
        "- start/end w formacie HH:MM tylko gdy strona podaje godzinę tego "
        "spotkania; inaczej null.\n"
        "- title tylko gdy strona podaje odrębny tytuł spotkania; inaczej null.\n"
        "- note to jedna linijka: skąd pochodzą daty (np. nagłówek sekcji), "
        "albo null."
    )


def judge_with_llm(
    raw: RawEvent, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST
) -> Judgment:
    data = complete_json(model, build_prompt(raw), host=host)
    try:
        return parse_judgment(data)
    except ValueError as exc:
        raise ValueError(
            f"Unparseable judgment for UJ article {raw.article_id}: {exc}"
        ) from exc


def judge_program_with_llm(
    raw: RawEvent, page_text: str, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST
) -> ProgramJudgment:
    data = complete_json(model, build_program_prompt(raw, page_text), host=host)
    try:
        return parse_program_judgment(data)
    except ValueError as exc:
        raise ValueError(
            f"Unparseable program judgment for UJ article {raw.article_id}: {exc}"
        ) from exc


def load_cache(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid judgment cache {path}")
    return {
        key: value
        for key, value in raw.items()
        if isinstance(key, str) and isinstance(value, dict)
    }


def save_cache(path: Path, cache: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def resolve_judgment(
    raw: RawEvent,
    cache: dict[str, dict],
    judge: Judge | None = None,
    model: str = DEFAULT_MODEL,
) -> Judgment:
    cached = cache.get(raw.article_id)
    if cached is not None:
        return parse_judgment(cached)
    if judge is not None:
        judgment = judge(raw)
    else:
        with ensure_server():
            judgment = judge_with_llm(raw, model)
    cache[raw.article_id] = {
        "admission": judgment.admission,
        "admission_note": judgment.admission_note,
        "recurring": judgment.recurring,
        "recurrence": (
            None
            if judgment.recurrence is None
            else {
                "weekday": judgment.recurrence.weekday,
                "start": judgment.recurrence.start,
                "end": judgment.recurrence.end,
            }
        ),
    }
    return judgment


def resolve_program_judgment(
    raw: RawEvent,
    page_text: str,
    cache: dict[str, dict],
    program_judge: ProgramJudge | None = None,
    model: str = DEFAULT_MODEL,
) -> ProgramJudgment:
    if len(page_text) > PAGE_BUDGET_CHARS:
        raise ValueError(
            f"Program page for UJ article {raw.article_id} exceeds budget "
            f"({len(page_text)} > {PAGE_BUDGET_CHARS} chars)"
        )
    key = _program_cache_key(raw.article_id, page_text)
    cached = cache.get(key)
    if cached is not None:
        return parse_program_judgment(cached)
    if program_judge is not None:
        program = program_judge(raw, page_text)
    else:
        with ensure_server():
            program = judge_program_with_llm(raw, page_text, model)
    cache[key] = {
        "meetings": [
            {
                "day": meeting.day,
                "month": meeting.month,
                "year": meeting.year,
                "start": meeting.start,
                "end": meeting.end,
                "title": meeting.title,
            }
            for meeting in program.meetings
        ],
        "note": program.note,
    }
    return program


def _program_cache_key(article_id: str, page_text: str) -> str:
    digest = hashlib.sha256(page_text.encode("utf-8")).hexdigest()[:16]
    return f"{article_id}:program:{digest}"


def events_for_judged(
    raw: RawEvent,
    judgment: Judgment,
    window_start: Date,
    window_end: Date,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
    skip_paid: bool = True,
) -> list[Event]:
    if skip_paid and judgment.admission == "paid":
        logger.info("Skipping paid UJ article %s", raw.article_id)
        return []
    if judgment.recurrence is not None:
        return _expand_weekly(
            raw, judgment, window_start, window_end, max_duration_hours
        )
    if judgment.recurring:
        logger.warning(
            "Falling back to single occurrence for UJ article %s", raw.article_id
        )
    event = event_from_raw(raw, max_duration_hours)
    return [_enriched(event, judgment)] if event is not None else []


def is_program_candidate(raw: RawEvent) -> bool:
    """Multi-day articles with a start time and a linked http(s) program page."""
    return (
        raw.date_start != raw.date_end
        and raw.start_clock is not None
        and program_url(raw) is not None
    )


def events_for_program(
    raw: RawEvent,
    program: ProgramJudgment,
    judgment: Judgment,
    window_start: Date,
    window_end: Date,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
    skip_paid: bool = True,
) -> list[Event]:
    if skip_paid and judgment.admission == "paid":
        logger.info("Skipping paid UJ article %s", raw.article_id)
        return []
    if program.note:
        logger.info("Program note for UJ article %s: %s", raw.article_id, program.note)
    if len(program.meetings) > MAX_PROGRAM_MEETINGS:
        logger.warning(
            "Dropping program for UJ article %s: %d meetings over cap %d",
            raw.article_id,
            len(program.meetings),
            MAX_PROGRAM_MEETINGS,
        )
        return []
    return _expand_program(
        raw, program, judgment, window_start, window_end, max_duration_hours
    )


def _expand_program(
    raw: RawEvent,
    program: ProgramJudgment,
    judgment: Judgment,
    window_start: Date,
    window_end: Date,
    max_duration_hours: float,
) -> list[Event]:
    events: list[Event] = []
    for meeting in program.meetings:
        day = Date(meeting.year, meeting.month, meeting.day)
        if day < raw.date_start or day > raw.date_end:
            logger.warning(
                "Program meeting %s outside article range %s - %s for UJ article %s",
                day.isoformat(),
                raw.date_start.isoformat(),
                raw.date_end.isoformat(),
                raw.article_id,
            )
        if day < window_start or day > window_end:
            continue
        start_clock = (
            _parse_program_clock(meeting.start, "program meeting")
            if meeting.start is not None
            else raw.start_clock
        )
        assert start_clock is not None
        end_clock = (
            _parse_program_clock(meeting.end, "program meeting")
            if meeting.end is not None
            else None
        )
        try:
            single = event_from_raw(
                replace(
                    raw,
                    date_start=day,
                    date_end=day,
                    start_clock=start_clock,
                    end_clock=end_clock,
                    title=meeting.title or raw.title,
                ),
                max_duration_hours,
            )
        except ValueError as exc:
            logger.warning(
                "Dropping program meeting %s for UJ article %s: %s",
                day.isoformat(),
                raw.article_id,
                exc,
            )
            continue
        if single is not None:
            events.append(_enriched(single, judgment))
    logger.info(
        "Expanded program UJ article %s into %d occurrences",
        raw.article_id,
        len(events),
    )
    return events


def _enriched(event: Event, judgment: Judgment) -> Event:
    if not judgment.admission_note:
        return event
    return replace(
        event, description=f"{event.description}\nWstęp: {judgment.admission_note}"
    )


def _expand_weekly(
    raw: RawEvent,
    judgment: Judgment,
    window_start: Date,
    window_end: Date,
    max_duration_hours: float,
) -> list[Event]:
    recurrence = judgment.recurrence
    assert recurrence is not None
    target = _WEEKDAYS[recurrence.weekday]
    start_clock = _parse_clock(recurrence.start, f"UJ article {raw.article_id}")
    end_clock = _parse_clock(recurrence.end, f"UJ article {raw.article_id}")
    events: list[Event] = []
    day = window_start
    while day.weekday() != target:
        day += timedelta(days=1)
    while day <= window_end:
        single = event_from_raw(
            replace(
                raw,
                date_start=day,
                date_end=day,
                start_clock=start_clock,
                end_clock=end_clock,
            ),
            max_duration_hours,
        )
        if single is not None:
            events.append(_enriched(single, judgment))
        day += timedelta(days=7)
    logger.info(
        "Expanded weekly UJ article %s into %d occurrences", raw.article_id, len(events)
    )
    return events
