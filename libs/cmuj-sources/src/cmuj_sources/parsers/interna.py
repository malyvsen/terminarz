"""Interna parsing: half-week unit grids collapsed by quoted subgroup."""

from datetime import date, datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import parse_subgroup

__all__ = ["parse_interna_tables"]


def _moment(day: date, clock: str) -> datetime:
    hour, minute = (int(part) for part in str(clock).strip().split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=WARSAW)


def parse_interna_tables(
    tables: list[dict],
    entry: CatalogEntry,
    student_group: str,
    subgroup: str | None,
) -> list[Event]:
    dean, exercise, unit = parse_subgroup(subgroup)
    if str(student_group).strip() != dean:
        raise ValueError(f"Subgroup dean {dean} does not match group {student_group}")
    subject = entry.subject or "Choroby wewnętrzne"
    codes = entry.subject_codes
    events: list[Event] = []
    for block in tables:
        kind = str(block.get("kind") or "exercise").strip().lower()
        if kind == "seminar":
            if str(block.get("dean_group", "")).strip() != dean:
                continue
            day = block["date"]
            start = _moment(day, str(block.get("start", "08:00")))
            end = _moment(day, str(block.get("end", "10:00")))
            topic = str(block.get("topic") or subject)
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject} seminar: {topic}",
                    start=start,
                    end=end,
                    group=dean,
                    year=entry.year or "IV",
                    subject=subject,
                    kind="seminar",
                    source=SourceLocator(url=entry.url, table="interna"),
                    location="",
                    description=f"Dean group {dean}",
                )
            )
            continue
        if str(block.get("dean_group", "")).strip() != dean:
            continue
        if str(block.get("exercise_group", "")).strip() != exercise:
            continue
        if unit is not None and str(block.get("unit", "")).strip() != unit:
            continue
        unit_code = str(block.get("unit_code") or "").strip()
        resolved = codes.get(unit_code, unit_code or subject)
        for day in block.get("dates", []):
            start = _moment(day, str(block.get("start", "08:00")))
            end = _moment(day, str(block.get("end", "12:00")))
            if end <= start:
                raise ValueError(f"End before start in interna block {block!r}")
            events.append(
                Event(
                    provider="cmuj",
                    title=f"{subject}: {resolved}",
                    start=start,
                    end=end,
                    group=str(subgroup),
                    year=entry.year or "IV",
                    subject=subject,
                    kind="exercise",
                    source=SourceLocator(url=entry.url, table="interna"),
                    location="",
                    description=f"Unit {resolved} for subgroup {subgroup}",
                )
            )
    return events
