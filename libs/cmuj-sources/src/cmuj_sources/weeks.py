"""Academic-year teaching-week date table; unknown weeks raise instead of guessing."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

System = Literal["five_day", "four_day"]

SYSTEMS = frozenset({"five_day", "four_day"})

__all__ = [
    "System",
    "TeachingWeeks",
    "UnknownWeekError",
    "WEEKS",
    "WeekEntry",
    "get_weeks",
]


class UnknownWeekError(ValueError):
    pass


@dataclass(frozen=True)
class WeekEntry:
    system: System
    week: int
    dates: tuple[date, ...]

    def __post_init__(self) -> None:
        if self.system not in SYSTEMS:
            raise ValueError(f"Unknown system {self.system!r}")
        if not self.dates:
            raise ValueError(f"Week {self.system} {self.week} has no dates")


@dataclass(frozen=True)
class TeachingWeeks:
    academic_year: str
    entries: tuple[WeekEntry, ...]

    def __post_init__(self) -> None:
        if not self.academic_year:
            raise ValueError("Teaching weeks are missing academic_year")
        seen: set[tuple[str, int]] = set()
        for entry in self.entries:
            if not entry.dates:
                raise ValueError(f"Week {entry.system} {entry.week} has no dates")
            key = (entry.system, entry.week)
            if key in seen:
                raise ValueError(
                    f"Duplicate teaching week: {entry.system} {entry.week}"
                )
            seen.add(key)

    def dates_for(self, system: str, week: int) -> tuple[date, ...]:
        for entry in self.entries:
            if entry.system == system and entry.week == week:
                return entry.dates
        raise UnknownWeekError(f"Unknown teaching week: {system} {week}")


WEEKS = TeachingWeeks(
    academic_year="2026/2027",
    entries=(
        WeekEntry(
            system="five_day",
            week=1,
            dates=(
                date(2026, 10, 2),
                date(2026, 10, 5),
                date(2026, 10, 6),
                date(2026, 10, 7),
                date(2026, 10, 8),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=2,
            dates=(
                date(2026, 10, 9),
                date(2026, 10, 12),
                date(2026, 10, 13),
                date(2026, 10, 14),
                date(2026, 10, 15),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=3,
            dates=(
                date(2026, 10, 16),
                date(2026, 10, 19),
                date(2026, 10, 20),
                date(2026, 10, 21),
                date(2026, 10, 22),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=4,
            dates=(
                date(2026, 10, 23),
                date(2026, 10, 26),
                date(2026, 10, 27),
                date(2026, 10, 28),
                date(2026, 10, 29),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=5,
            dates=(
                date(2026, 10, 30),
                date(2026, 11, 3),
                date(2026, 11, 4),
                date(2026, 11, 5),
                date(2026, 11, 6),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=6,
            dates=(
                date(2026, 11, 9),
                date(2026, 11, 10),
                date(2026, 11, 12),
                date(2026, 11, 13),
                date(2026, 11, 16),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=7,
            dates=(
                date(2026, 11, 17),
                date(2026, 11, 18),
                date(2026, 11, 19),
                date(2026, 11, 20),
                date(2026, 11, 23),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=8,
            dates=(
                date(2026, 11, 24),
                date(2026, 11, 25),
                date(2026, 11, 26),
                date(2026, 11, 27),
                date(2026, 11, 30),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=9,
            dates=(
                date(2026, 12, 1),
                date(2026, 12, 2),
                date(2026, 12, 3),
                date(2026, 12, 4),
                date(2026, 12, 7),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=10,
            dates=(
                date(2026, 12, 8),
                date(2026, 12, 9),
                date(2026, 12, 10),
                date(2026, 12, 11),
                date(2026, 12, 14),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=11,
            dates=(
                date(2026, 12, 15),
                date(2026, 12, 16),
                date(2026, 12, 17),
                date(2026, 12, 18),
                date(2026, 12, 21),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=12,
            dates=(
                date(2026, 12, 22),
                date(2027, 1, 7),
                date(2027, 1, 8),
                date(2027, 1, 11),
                date(2027, 1, 12),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=13,
            dates=(
                date(2027, 1, 13),
                date(2027, 1, 14),
                date(2027, 1, 15),
                date(2027, 1, 18),
                date(2027, 1, 19),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=14,
            dates=(
                date(2027, 1, 20),
                date(2027, 1, 21),
                date(2027, 1, 22),
                date(2027, 1, 25),
                date(2027, 1, 26),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=15,
            dates=(
                date(2027, 1, 27),
                date(2027, 1, 28),
                date(2027, 1, 29),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=20,
            dates=(
                date(2027, 2, 25),
                date(2027, 2, 26),
                date(2027, 3, 1),
                date(2027, 3, 2),
                date(2027, 3, 3),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=21,
            dates=(
                date(2027, 3, 4),
                date(2027, 3, 5),
                date(2027, 3, 8),
                date(2027, 3, 9),
                date(2027, 3, 10),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=22,
            dates=(
                date(2027, 3, 11),
                date(2027, 3, 12),
                date(2027, 3, 15),
                date(2027, 3, 16),
                date(2027, 3, 17),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=23,
            dates=(
                date(2027, 3, 18),
                date(2027, 3, 19),
                date(2027, 3, 22),
                date(2027, 3, 23),
                date(2027, 3, 24),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=24,
            dates=(
                date(2027, 3, 31),
                date(2027, 4, 1),
                date(2027, 4, 2),
                date(2027, 4, 5),
                date(2027, 4, 6),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=25,
            dates=(
                date(2027, 4, 7),
                date(2027, 4, 8),
                date(2027, 4, 9),
                date(2027, 4, 12),
                date(2027, 4, 13),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=26,
            dates=(
                date(2027, 4, 14),
                date(2027, 4, 15),
                date(2027, 4, 16),
                date(2027, 4, 19),
                date(2027, 4, 20),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=27,
            dates=(
                date(2027, 4, 21),
                date(2027, 4, 22),
                date(2027, 4, 23),
                date(2027, 4, 26),
                date(2027, 4, 27),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=28,
            dates=(
                date(2027, 4, 28),
                date(2027, 4, 29),
                date(2027, 4, 30),
                date(2027, 5, 4),
                date(2027, 5, 5),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=29,
            dates=(
                date(2027, 5, 6),
                date(2027, 5, 7),
                date(2027, 5, 10),
                date(2027, 5, 11),
                date(2027, 5, 12),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=30,
            dates=(
                date(2027, 5, 13),
                date(2027, 5, 17),
                date(2027, 5, 18),
                date(2027, 5, 19),
                date(2027, 5, 20),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=31,
            dates=(
                date(2027, 5, 21),
                date(2027, 5, 24),
                date(2027, 5, 25),
                date(2027, 5, 26),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=32,
            dates=(
                date(2027, 5, 31),
                date(2027, 6, 1),
                date(2027, 6, 2),
                date(2027, 6, 3),
                date(2027, 6, 4),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=33,
            dates=(
                date(2027, 6, 7),
                date(2027, 6, 8),
                date(2027, 6, 9),
                date(2027, 6, 10),
                date(2027, 6, 11),
            ),
        ),
        WeekEntry(
            system="five_day",
            week=34,
            dates=(
                date(2027, 6, 14),
                date(2027, 6, 15),
                date(2027, 6, 16),
                date(2027, 6, 17),
                date(2027, 6, 18),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=1,
            dates=(
                date(2026, 10, 2),
                date(2026, 10, 5),
                date(2026, 10, 6),
                date(2026, 10, 7),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=2,
            dates=(
                date(2026, 10, 8),
                date(2026, 10, 9),
                date(2026, 10, 12),
                date(2026, 10, 13),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=3,
            dates=(
                date(2026, 10, 14),
                date(2026, 10, 15),
                date(2026, 10, 16),
                date(2026, 10, 19),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=4,
            dates=(
                date(2026, 10, 20),
                date(2026, 10, 21),
                date(2026, 10, 22),
                date(2026, 10, 23),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=5,
            dates=(
                date(2026, 10, 26),
                date(2026, 10, 27),
                date(2026, 10, 28),
                date(2026, 10, 29),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=6,
            dates=(
                date(2026, 10, 30),
                date(2026, 11, 3),
                date(2026, 11, 4),
                date(2026, 11, 5),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=7,
            dates=(
                date(2026, 11, 6),
                date(2026, 11, 9),
                date(2026, 11, 10),
                date(2026, 11, 12),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=8,
            dates=(
                date(2026, 11, 13),
                date(2026, 11, 16),
                date(2026, 11, 17),
                date(2026, 11, 18),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=9,
            dates=(
                date(2026, 11, 19),
                date(2026, 11, 20),
                date(2026, 11, 23),
                date(2026, 11, 24),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=10,
            dates=(
                date(2026, 11, 25),
                date(2026, 11, 26),
                date(2026, 11, 27),
                date(2026, 11, 30),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=11,
            dates=(
                date(2026, 12, 1),
                date(2026, 12, 2),
                date(2026, 12, 3),
                date(2026, 12, 4),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=12,
            dates=(
                date(2026, 12, 7),
                date(2026, 12, 8),
                date(2026, 12, 9),
                date(2026, 12, 10),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=13,
            dates=(
                date(2026, 12, 11),
                date(2026, 12, 14),
                date(2026, 12, 15),
                date(2026, 12, 16),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=14,
            dates=(
                date(2026, 12, 17),
                date(2026, 12, 18),
                date(2026, 12, 21),
                date(2026, 12, 22),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=15,
            dates=(
                date(2027, 1, 7),
                date(2027, 1, 8),
                date(2027, 1, 11),
                date(2027, 1, 12),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=16,
            dates=(
                date(2027, 1, 13),
                date(2027, 1, 14),
                date(2027, 1, 15),
                date(2027, 1, 18),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=17,
            dates=(
                date(2027, 1, 19),
                date(2027, 1, 20),
                date(2027, 1, 21),
                date(2027, 1, 22),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=18,
            dates=(
                date(2027, 1, 25),
                date(2027, 1, 26),
                date(2027, 1, 27),
                date(2027, 1, 28),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=19,
            dates=(
                date(2027, 2, 25),
                date(2027, 2, 26),
                date(2027, 3, 1),
                date(2027, 3, 2),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=20,
            dates=(
                date(2027, 3, 3),
                date(2027, 3, 4),
                date(2027, 3, 5),
                date(2027, 3, 8),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=21,
            dates=(
                date(2027, 3, 9),
                date(2027, 3, 10),
                date(2027, 3, 11),
                date(2027, 3, 12),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=22,
            dates=(
                date(2027, 3, 15),
                date(2027, 3, 16),
                date(2027, 3, 17),
                date(2027, 3, 18),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=23,
            dates=(
                date(2027, 3, 19),
                date(2027, 3, 22),
                date(2027, 3, 23),
                date(2027, 3, 24),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=24,
            dates=(
                date(2027, 3, 31),
                date(2027, 4, 1),
                date(2027, 4, 2),
                date(2027, 4, 5),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=25,
            dates=(
                date(2027, 4, 6),
                date(2027, 4, 7),
                date(2027, 4, 8),
                date(2027, 4, 9),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=26,
            dates=(
                date(2027, 4, 12),
                date(2027, 4, 13),
                date(2027, 4, 14),
                date(2027, 4, 15),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=27,
            dates=(
                date(2027, 4, 16),
                date(2027, 4, 19),
                date(2027, 4, 20),
                date(2027, 4, 21),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=28,
            dates=(
                date(2027, 4, 22),
                date(2027, 4, 23),
                date(2027, 4, 26),
                date(2027, 4, 27),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=29,
            dates=(
                date(2027, 4, 28),
                date(2027, 4, 29),
                date(2027, 4, 30),
                date(2027, 5, 4),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=30,
            dates=(
                date(2027, 5, 5),
                date(2027, 5, 6),
                date(2027, 5, 7),
                date(2027, 5, 10),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=31,
            dates=(
                date(2027, 5, 11),
                date(2027, 5, 12),
                date(2027, 5, 13),
                date(2027, 5, 17),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=32,
            dates=(
                date(2027, 5, 18),
                date(2027, 5, 19),
                date(2027, 5, 20),
                date(2027, 5, 21),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=33,
            dates=(
                date(2027, 5, 24),
                date(2027, 5, 25),
                date(2027, 5, 26),
                date(2027, 5, 31),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=34,
            dates=(
                date(2027, 6, 1),
                date(2027, 6, 2),
                date(2027, 6, 3),
                date(2027, 6, 4),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=35,
            dates=(
                date(2027, 6, 7),
                date(2027, 6, 8),
                date(2027, 6, 9),
                date(2027, 6, 10),
            ),
        ),
        WeekEntry(
            system="four_day",
            week=36,
            dates=(
                date(2027, 6, 11),
                date(2027, 6, 14),
                date(2027, 6, 15),
                date(2027, 6, 16),
            ),
        ),
    ),
)


def get_weeks() -> TeachingWeeks:
    return WEEKS
