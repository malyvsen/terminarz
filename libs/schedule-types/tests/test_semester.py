from datetime import date, datetime

import pytest
from schedule_types import ensure_aware, resolve_semester_window, to_warsaw
from schedule_types.time import WARSAW


def window_dates(today, **kwargs):
    start, end_exclusive = resolve_semester_window(today, **kwargs)
    assert start.tzinfo is not None
    assert end_exclusive.tzinfo is not None
    end_inclusive = (end_exclusive - __import__("datetime").timedelta(days=1)).date()
    return (start.date(), end_inclusive)


@pytest.mark.parametrize(
    "today,expected",
    [
        (date(2026, 10, 1), (date(2026, 10, 1), date(2027, 1, 31))),
        (date(2026, 12, 2), (date(2026, 12, 2), date(2027, 1, 31))),
        (date(2027, 1, 15), (date(2027, 1, 15), date(2027, 1, 31))),
        (date(2027, 1, 31), (date(2027, 1, 31), date(2027, 1, 31))),
        (date(2027, 2, 1), (date(2027, 3, 1), date(2027, 6, 30))),
        (date(2027, 2, 15), (date(2027, 3, 1), date(2027, 6, 30))),
        (date(2027, 3, 1), (date(2027, 3, 1), date(2027, 6, 30))),
        (date(2027, 6, 30), (date(2027, 6, 30), date(2027, 6, 30))),
        (date(2026, 7, 1), (date(2026, 10, 1), date(2027, 1, 31))),
        (date(2026, 9, 30), (date(2026, 10, 1), date(2027, 1, 31))),
        (date(2026, 8, 15), (date(2026, 10, 1), date(2027, 1, 31))),
    ],
)
def test_semester_boundaries(today, expected):
    assert window_dates(today) == expected


def test_explicit_range_wins():
    start, end_exclusive = resolve_semester_window(
        date(2027, 2, 15),
        semester_start=date(2027, 1, 5),
        semester_end=date(2027, 1, 10),
    )
    assert start.date() == date(2027, 1, 5)
    assert (end_exclusive - __import__("datetime").timedelta(days=1)).date() == date(
        2027, 1, 10
    )


def test_explicit_range_reversed_rejected():
    with pytest.raises(ValueError):
        resolve_semester_window(
            date(2026, 12, 2),
            semester_start=date(2027, 1, 10),
            semester_end=date(2027, 1, 5),
        )


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        ensure_aware(datetime(2026, 12, 2, 8, 30))
    with pytest.raises(ValueError):
        to_warsaw(datetime(2026, 12, 2, 8, 30))
    with pytest.raises(ValueError):
        resolve_semester_window(datetime(2026, 12, 2, 8, 30))


def test_window_bounds_are_warsaw_midnights():
    start, end_exclusive = resolve_semester_window(date(2026, 12, 2))
    assert start == datetime(2026, 12, 2, 0, 0, tzinfo=WARSAW)
    assert end_exclusive == datetime(2027, 2, 1, 0, 0, tzinfo=WARSAW)
