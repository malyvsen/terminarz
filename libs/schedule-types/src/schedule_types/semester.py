"""Semester window resolver for the October-January / March-June rule."""

from datetime import date, datetime, timedelta

from .time import ensure_aware, now_warsaw, start_of_day, to_warsaw

WINTER_START_MONTH = 10
WINTER_START_DAY = 1
WINTER_END_MONTH = 1
WINTER_END_DAY = 31
SUMMER_START_MONTH = 3
SUMMER_START_DAY = 1
SUMMER_END_MONTH = 6
SUMMER_END_DAY = 30

__all__ = ["resolve_semester_window"]


def _as_date(value: date | datetime | None) -> date:
    if value is None:
        return now_warsaw().date()
    if isinstance(value, datetime):
        return to_warsaw(ensure_aware(value)).date()
    return value


def resolve_semester_window(
    today: date | datetime | None = None,
    semester_start: date | None = None,
    semester_end: date | None = None,
) -> tuple[datetime, datetime]:
    """Resolve whole-day [start, end) window in Europe/Warsaw.

    February forwards to the upcoming summer starting 1 March, July through
    September forward to the upcoming winter starting 1 October, otherwise
    the window starts today and runs to the end of the enclosing period.
    Explicit bounds always win. Returns start-inclusive midnight and
    end-exclusive next-day midnight.
    """

    today_date = _as_date(today)

    if semester_start is not None or semester_end is not None:
        if semester_start is not None and semester_end is not None:
            start_date = semester_start
            end_date = semester_end
        elif semester_start is not None:
            start_date = semester_start
            _, end_date = _rule_window(today_date)
            if end_date < start_date:
                end_date = start_date
        else:
            assert semester_end is not None
            end_date = semester_end
            start_date, _ = _rule_window(today_date)
            if start_date > end_date:
                start_date = end_date
    else:
        start_date, end_date = _rule_window(today_date)

    if end_date < start_date:
        raise ValueError("semester end is before semester start")
    return (start_of_day(start_date), start_of_day(end_date + timedelta(days=1)))


def _rule_window(today: date) -> tuple[date, date]:
    month = today.month
    year = today.year
    if month >= WINTER_START_MONTH or (month == WINTER_END_MONTH and today.day <= 31):
        if month >= WINTER_START_MONTH:
            return (today, date(year + 1, WINTER_END_MONTH, WINTER_END_DAY))
        return (today, date(year, WINTER_END_MONTH, WINTER_END_DAY))
    if month == 2:
        return (
            date(year, SUMMER_START_MONTH, SUMMER_START_DAY),
            date(year, SUMMER_END_MONTH, SUMMER_END_DAY),
        )
    if SUMMER_START_MONTH <= month <= SUMMER_END_MONTH:
        return (today, date(year, SUMMER_END_MONTH, SUMMER_END_DAY))
    winter_start = date(year, WINTER_START_MONTH, WINTER_START_DAY)
    return (winter_start, date(year + 1, WINTER_END_MONTH, WINTER_END_DAY))
