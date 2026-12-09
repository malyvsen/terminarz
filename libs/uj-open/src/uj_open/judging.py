"""Local-LLM judgment of admission and recurrence, isolated from the rest.

The LLM-facing `Judgment` type lives next to the judging call and is
converted to `Event`s at the edge. Code types (dates, datetimes) are
derived from the LLM's Polish weekday names and `HH:MM` strings.
"""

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
from .scraping import RawEvent

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_MODEL",
    "JUDGMENT_CACHE_FILENAME",
    "Judge",
    "Judgment",
    "WeeklyRecurrence",
    "build_prompt",
    "events_for_judged",
    "judge_with_llm",
    "load_cache",
    "parse_judgment",
    "resolve_judgment",
    "save_cache",
]

DEFAULT_MODEL = "qwen3.8:27b"
JUDGMENT_CACHE_FILENAME = "uj-open-judgments.json"
PROMPT_BUDGET_CHARS = 6000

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


Judge = Callable[[RawEvent], Judgment]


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
