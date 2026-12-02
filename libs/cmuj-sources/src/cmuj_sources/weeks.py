"""Academic-year teaching-week date table; unknown weeks raise instead of guessing."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

SYSTEMS = frozenset({"five_day", "four_day"})

__all__ = [
    "DEFAULT_WEEKS_PATH",
    "TeachingWeeks",
    "UnknownWeekError",
    "load_weeks",
]

DEFAULT_WEEKS_PATH = Path(__file__).parent / "teaching_weeks.yml"


class UnknownWeekError(ValueError):
    pass


@dataclass(frozen=True)
class WeekEntry:
    system: str
    week: int
    dates: tuple[date, ...]


@dataclass(frozen=True)
class TeachingWeeks:
    academic_year: str
    entries: tuple[WeekEntry, ...]

    def dates_for(self, system: str, week: int) -> tuple[date, ...]:
        for entry in self.entries:
            if entry.system == system and entry.week == week:
                return entry.dates
        raise UnknownWeekError(f"Unknown teaching week: {system} {week}")


def _as_date(raw) -> date:
    if isinstance(raw, date):
        return raw
    text = str(raw)
    year, month, day = (int(part) for part in text.split("-"))
    return date(year, month, day)


def load_weeks(path: Path | str = DEFAULT_WEEKS_PATH) -> TeachingWeeks:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("weeks"), list):
        raise ValueError("Weeks file must map 'weeks' to a list")
    academic_year = str(raw.get("academic_year") or "")
    if not academic_year:
        raise ValueError("Weeks file is missing academic_year")
    entries: list[WeekEntry] = []
    seen: set[tuple[str, int]] = set()
    for index, item in enumerate(raw["weeks"]):
        if not isinstance(item, dict):
            raise ValueError(f"Week #{index} must be a mapping")
        system = str(item.get("system") or "")
        if system not in SYSTEMS:
            raise ValueError(f"Week #{index}: unknown system {system!r}")
        week = int(item.get("week"))
        if (system, week) in seen:
            raise ValueError(f"Duplicate teaching week: {system} {week}")
        seen.add((system, week))
        dates = tuple(_as_date(raw_date) for raw_date in item.get("dates", []))
        if not dates:
            raise ValueError(f"Week {system} {week} has no dates")
        entries.append(WeekEntry(system=system, week=week, dates=dates))
    return TeachingWeeks(academic_year=academic_year, entries=tuple(entries))
