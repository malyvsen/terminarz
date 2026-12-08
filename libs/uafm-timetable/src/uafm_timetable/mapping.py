"""Mapping from parsed UAFM iCal records to canonical events."""

import logging
import re
from datetime import datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from .ics import IcalEvent

logger = logging.getLogger(__name__)

__all__ = [
    "FORM_TOKENS",
    "events_from_ical",
    "merge_personal_and_group",
    "normalize_text",
]

# The export renders the whole plan entry; the scheduling duplicates (Data
# zajęć, Czas od/do, Liczba godzin) and the constant form flag (Forma zajęć)
# carry no information beyond DTSTART/DTEND, so they are recognized but never
# mapped. Anything else unknown fails loud in _description_fields.
_FIELD_RE = re.compile(
    r"(Grupy|Przedmiot|Sala|Prowadzący|Forma zaliczenia|Forma zajęć|Uwagi"
    r"|Data zajęć|Czas od|Czas do|Liczba godzin):"
)

_HEADER_LINES = frozenset({"Plan Studenta"})


def events_from_ical(
    records: list[IcalEvent],
    provider: str = "uafm",
    source_url: str = "dziekanat-export",
) -> list[Event]:
    events = [_event_from_record(record, provider, source_url) for record in records]
    logger.info("Mapped %d UAFM iCal records to events", len(events))
    return events


def merge_personal_and_group(personal: list[Event], group: list[Event]) -> list[Event]:
    """Union personal and group-grid events, preferring the personal record.

    Shared classes appear in both sources under different per-export GUIDs, so
    identity is content-based; group-only classes survive exactly once.
    """

    seen = {_dedup_key(event) for event in personal}
    merged = list(personal)
    for event in group:
        key = _dedup_key(event)
        if key not in seen:
            seen.add(key)
            merged.append(event)
    logger.info(
        "Merged %d personal and %d group events into %d",
        len(personal),
        len(group),
        len(merged),
    )
    return merged


def _dedup_key(event: Event) -> tuple[datetime, datetime, str]:
    return (event.start, event.end, normalize_text(event.subject).casefold())


def _event_from_record(record: IcalEvent, provider: str, source_url: str) -> Event:
    title = normalize_text(record.summary)
    fields = _description_fields(record)
    subject = normalize_text(fields.get("Przedmiot")) or title
    if not title or not subject:
        raise ValueError(f"Empty subject in event {record.uid}")
    kind = _form_kind(record, fields.get("Grupy", ""))
    start = _moment(record, "DTSTART", record.dtstart)
    end = _moment(record, "DTEND", record.dtend)
    if end <= start:
        raise ValueError(f"End before start in event {record.uid}")
    description_lines: list[str] = []
    lecturer = normalize_text(fields.get("Prowadzący"))
    if lecturer:
        description_lines.append(f"Prowadzący: {lecturer}")
    credit = normalize_text(fields.get("Forma zaliczenia"))
    if credit:
        description_lines.append(f"Forma zaliczenia: {credit}")
    notes = normalize_text(fields.get("Uwagi"))
    if notes:
        description_lines.append(f"Uwagi: {notes}")
    return Event(
        provider=provider,
        title=title,
        start=start,
        end=end,
        subject=subject,
        kind=kind,
        source=SourceLocator(url=source_url, table="ical", row=record.uid),
        location=normalize_text(fields.get("Sala")),
        description="\n".join(description_lines),
    )


def _description_fields(record: IcalEvent) -> dict[str, str]:
    fields: dict[str, str] = {}
    current: str | None = None
    for raw_line in record.description.split("\n"):
        line = raw_line.strip()
        match = _FIELD_RE.match(line)
        if match is not None:
            current = match.group(1)
            fields[current] = line[match.end() :].strip()
        elif current is not None:
            fields[current] += "\n" + line
        elif line and line not in _HEADER_LINES:
            raise ValueError(f"Unexpected description line in event {record.uid}")
    return fields


def normalize_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


FORM_TOKENS = {
    "war",
    "warsztat",
    "wyk",
    "wykład",
    "wyklad",
    "ćw",
    "cw",
    "ćwiczenia",
    "cwiczenia",
    "kon",
    "konwersatorium",
    "lab",
    "laboratorium",
    "sem",
    "seminarium",
    "lek",
    "lektorat",
    "proj",
    "projekt",
}


def _form_kind(record: IcalEvent, raw: str) -> str:
    kind = normalize_text(raw)
    if kind.lower() not in FORM_TOKENS:
        raise ValueError(f"Unknown Grupy form {raw!r} in event {record.uid}")
    return kind


def _moment(record: IcalEvent, field: str, value: str) -> datetime:
    try:
        naive = datetime.strptime(value, "%Y%m%dT%H%M%S")
    except ValueError:
        raise ValueError(
            f"Bad {field} {value!r} in event {record.uid}: expected YYYYMMDDTHHMMSS"
        ) from None
    return naive.replace(tzinfo=WARSAW)
