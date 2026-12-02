"""Warsaw clock helpers that reject naive datetimes."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

WARSAW = ZoneInfo("Europe/Warsaw")

__all__ = ["WARSAW", "ensure_aware", "now_warsaw", "start_of_day", "to_warsaw"]


def ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("naive datetime is not allowed")
    return value


def to_warsaw(value: datetime) -> datetime:
    return ensure_aware(value).astimezone(WARSAW)


def now_warsaw() -> datetime:
    return datetime.now(WARSAW)


def start_of_day(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=WARSAW)
