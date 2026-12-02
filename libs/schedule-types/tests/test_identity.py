from datetime import datetime

import pytest
from schedule_types import content_hash, is_current, stable_id
from schedule_types.time import WARSAW
from test_models import make_event


def test_stable_id_ignores_display_edits():
    first = make_event()
    second = make_event(title="Neurologia seminar (moved room)", location="Room 2")
    third = make_event(description="Teacher B", location="Room 9")
    assert stable_id(first) == stable_id(second) == stable_id(third)
    assert content_hash(first) != content_hash(second)
    assert content_hash(first) != content_hash(third)


def test_stable_id_ignores_year_and_source_moves():
    first = make_event()
    moved = make_event(
        year="V",
        source=make_event().source,
        title="same",
    )
    assert stable_id(first) == stable_id(moved)


def test_content_hash_covers_display_and_grouping():
    first = make_event()
    for field, value in [
        ("title", "Other title"),
        ("location", "Other room"),
        ("description", "Other teacher"),
        ("group", "8C"),
        ("year", "V"),
        ("subject", "Chirurgia"),
    ]:
        assert content_hash(first) != content_hash(make_event(**{field: value}))


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider", "uafm"),
        ("subject", "Chirurgia"),
        ("kind", "exercise"),
        ("group", "8C"),
    ],
)
def test_stable_id_diverges(field, value):
    assert stable_id(make_event()) != stable_id(make_event(**{field: value}))


def test_stable_id_diverges_on_time_moves():
    base = make_event()
    moved_start = make_event(
        start=datetime(2026, 12, 2, 7, 30, tzinfo=WARSAW),
        end=datetime(2026, 12, 2, 9, 0, tzinfo=WARSAW),
    )
    moved_end = make_event(end=datetime(2026, 12, 2, 11, 0, tzinfo=WARSAW))
    assert stable_id(base) != stable_id(moved_start)
    assert stable_id(base) != stable_id(moved_end)


def test_subject_date_alone_never_collides():
    morning = make_event(
        title="Cwiczenia",
        kind="exercise",
        start=datetime(2026, 12, 2, 8, 30, tzinfo=WARSAW),
        end=datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW),
    )
    late_morning = make_event(
        title="Cwiczenia",
        kind="exercise",
        start=datetime(2026, 12, 2, 10, 15, tzinfo=WARSAW),
        end=datetime(2026, 12, 2, 11, 45, tzinfo=WARSAW),
    )
    assert morning.start.date() == late_morning.start.date()
    assert morning.subject == late_morning.subject
    assert stable_id(morning) != stable_id(late_morning)


def test_is_current_rejects_naive_now():
    event = make_event()
    with pytest.raises(ValueError):
        is_current(event, datetime(2026, 12, 1, 12, 0))


def test_is_current_boundary():
    event = make_event()
    assert is_current(event, datetime(2026, 12, 2, 8, 0, tzinfo=WARSAW))
    assert not is_current(event, datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW))
    assert not is_current(event, datetime(2026, 12, 3, 10, 0, tzinfo=WARSAW))
