"""Pure parsing of the dziekanat student-plan iCal export."""

import re
from dataclasses import dataclass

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

_PROPERTY_RE = re.compile(r"([A-Za-z0-9-]+)((?:;[^:]*)?):(.*)", re.DOTALL)

__all__ = ["FORM_TOKENS", "IcalEvent", "normalize_text", "parse_ical"]


@dataclass(frozen=True)
class IcalEvent:
    uid: str
    summary: str
    dtstart: str
    dtend: str
    description: str


def parse_ical(text: str) -> list[IcalEvent]:
    """Split an iCal export into raw per-event records."""

    body = text.replace("\r\n", "\n").replace("\r", "\n")
    if "BEGIN:VCALENDAR" not in body:
        raise ValueError("Not an iCal calendar (missing BEGIN:VCALENDAR)")
    return [
        _parse_vevent(lines, index)
        for index, lines in enumerate(_vevent_blocks(_unfold(body)))
    ]


def _unfold(body: str) -> list[str]:
    lines: list[str] = []
    for raw in body.split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _vevent_blocks(lines: list[str]) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        if line == "BEGIN:VEVENT":
            if current is not None:
                raise ValueError("Nested BEGIN:VEVENT")
            current = []
        elif line == "END:VEVENT":
            if current is None:
                raise ValueError("END:VEVENT without BEGIN:VEVENT")
            blocks.append(current)
            current = None
        elif current is not None:
            current.append(line)
    if current is not None:
        raise ValueError("Unclosed BEGIN:VEVENT")
    return blocks


def _parse_vevent(lines: list[str], index: int) -> IcalEvent:
    label = f"VEVENT #{index}"
    values: dict[str, str] = {}
    for line in lines:
        match = _PROPERTY_RE.match(line)
        if match is None:
            raise ValueError(f"Unparseable iCal line in {label}: {line!r}")
        name, params, value = match.group(1).upper(), match.group(2), match.group(3)
        if name == "RRULE":
            raise ValueError(f"Recurring event in {label} ({values.get('UID', '?')})")
        if "TZID" in params.upper():
            raise ValueError(
                f"TZID-qualified date in {label} ({values.get('UID', '?')})"
            )
        if name in ("UID", "SUMMARY", "DTSTART", "DTEND", "DESCRIPTION"):
            values.setdefault(name, _unescape(value))
    for required in ("UID", "SUMMARY", "DTSTART", "DTEND"):
        if required not in values:
            raise ValueError(f"Missing {required} in {label}")
    return IcalEvent(
        uid=values["UID"],
        summary=values["SUMMARY"],
        dtstart=values["DTSTART"],
        dtend=values["DTEND"],
        description=values.get("DESCRIPTION", ""),
    )


def _unescape(value: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        char = value[i]
        if char == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            if nxt in ("n", "N"):
                out.append("\n")
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(char)
            i += 1
    return "".join(out)


def normalize_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()
