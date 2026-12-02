from datetime import datetime

import pytest
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW


def make_event(**overrides):
    base = {
        "provider": "cmuj",
        "title": "Neurologia seminar",
        "start": datetime(2026, 12, 2, 8, 30, tzinfo=WARSAW),
        "end": datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW),
        "group": "8B",
        "year": "IV",
        "subject": "Neurologia",
        "kind": "seminar",
        "source": SourceLocator(url="https://example.test/neuro.xlsx"),
        "location": "Room 1",
        "description": "Teacher A",
    }
    base.update(overrides)
    return Event(**base)


def test_empty_fields_rejected():
    for field in ("provider", "title", "group", "year", "subject", "kind"):
        with pytest.raises(ValueError):
            make_event(**{field: "  "})


def test_naive_datetimes_rejected():
    naive = datetime(2026, 12, 2, 8, 30)
    with pytest.raises(ValueError):
        make_event(start=naive)
    with pytest.raises(ValueError):
        make_event(end=naive)


def test_end_must_follow_start():
    start = datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW)
    with pytest.raises(ValueError):
        make_event(start=start, end=start)
    with pytest.raises(ValueError):
        make_event(
            start=start,
            end=datetime(2026, 12, 2, 9, 0, tzinfo=WARSAW),
        )
