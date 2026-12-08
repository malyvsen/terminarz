from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from schedule_types import (
    WARSAW,
    AddRule,
    AdjustRule,
    AdjustSet,
    DropRule,
    Event,
    EventMatcher,
    SourceLocator,
    apply_overrides,
    stable_id,
)


def _event(
    subject="Emisja głosu",
    title="Emisja głosu",
    day="2026-12-08",
    start="10:00",
    end="11:30",
    provider="uafm",
    kind="exercise",
    location="Room 1",
):
    def moment(clock):
        hour, minute = (int(p) for p in clock.split(":"))
        y, m, d = (int(p) for p in day.split("-"))
        return datetime(y, m, d, hour, minute, tzinfo=WARSAW)

    return Event(
        provider=provider,
        title=title,
        start=moment(start),
        end=moment(end),
        subject=subject,
        kind=kind,
        source=SourceLocator(url="https://example.test/x"),
        location=location,
    )


def test_add_one_off_event():
    rule = AddRule(
        date=date(2026, 12, 15),
        start=time(12, 30),
        end=time(14, 0),
        subject="Emisja głosu",
        title="Emisja głosu",
        kind="exercise",
    )
    result = apply_overrides([], [rule], "uafm")
    assert len(result) == 1
    added = result[0]
    assert added.provider == "uafm"
    assert added.start == datetime(2026, 12, 15, 12, 30, tzinfo=WARSAW)
    assert added.end == datetime(2026, 12, 15, 14, 0, tzinfo=WARSAW)
    assert added.source.url == "manual:override"


def test_adjust_retime_from_date():
    events = [
        _event(day="2026-12-07", start="10:00", end="11:30"),
        _event(day="2026-12-14", start="10:00", end="11:30"),
        _event(day="2026-12-06", start="10:00", end="11:30"),
    ]
    rule = AdjustRule(
        match=EventMatcher(subject="emisja głosu", from_date=date(2026, 12, 7)),
        set=AdjustSet(start=time(15, 0), end=time(17, 25)),
    )
    result = apply_overrides(events, [rule], "uafm")
    days = {e.start.date().isoformat(): e for e in result}
    assert days["2026-12-07"].start.hour == 15
    assert days["2026-12-07"].end.hour == 17
    assert days["2026-12-14"].start.hour == 15
    untouched = days["2026-12-06"]
    assert untouched.start.hour == 10


def test_location_change_keeps_identity():
    event = _event()
    rule = AdjustRule(
        match=EventMatcher(subject="emisja"),
        set=AdjustSet(location="Room 2", title="New title"),
    )
    (updated,) = apply_overrides([event], [rule], "uafm")
    assert updated.location == "Room 2"
    assert updated.title == "New title"
    assert stable_id(updated) == stable_id(event)


def test_time_change_alters_identity():
    event = _event()
    rule = AdjustRule(
        match=EventMatcher(subject="emisja"),
        set=AdjustSet(start=time(15, 0), end=time(17, 25)),
    )
    (updated,) = apply_overrides([event], [rule], "uafm")
    assert stable_id(updated) != stable_id(event)


def test_drop_removes_matched():
    events = [_event(subject="Emisja głosu"), _event(subject="Dykcja")]
    rule = DropRule(match=EventMatcher(subject="emisja"))
    result = apply_overrides(events, [rule], "uafm")
    assert [e.subject for e in result] == ["Dykcja"]


def test_no_match_is_noop():
    events = [_event()]
    rule = DropRule(match=EventMatcher(subject="nope"))
    result = apply_overrides(events, [rule], "uafm")
    assert result == events


def test_match_start_time_selects_clock():
    event = _event(day="2026-12-09", start="14:40", end="16:00")
    assert (
        apply_overrides(
            [event],
            [DropRule(match=EventMatcher(subject="emisja", start=time(14, 40)))],
            "uafm",
        )
        == []
    )
    other = _event(day="2026-12-09", start="15:00", end="16:30")
    assert apply_overrides(
        [other],
        [DropRule(match=EventMatcher(subject="emisja", start=time(14, 40)))],
        "uafm",
    ) == [other]


def test_match_start_uses_warsaw_wall_clock():
    utc = ZoneInfo("UTC")
    winter = Event(
        provider="uafm",
        title="Emisja głosu",
        start=datetime(2026, 12, 9, 13, 40, tzinfo=utc),
        end=datetime(2026, 12, 9, 15, 0, tzinfo=utc),
        subject="Emisja głosu",
        kind="exercise",
        source=SourceLocator(url="https://example.test/x"),
    )
    assert (
        apply_overrides(
            [winter],
            [DropRule(match=EventMatcher(subject="emisja", start=time(14, 40)))],
            "uafm",
        )
        == []
    )
    midnight = Event(
        provider="uafm",
        title="Emisja głosu",
        start=datetime(2026, 12, 8, 23, 40, tzinfo=utc),
        end=datetime(2026, 12, 9, 0, 30, tzinfo=utc),
        subject="Emisja głosu",
        kind="exercise",
        source=SourceLocator(url="https://example.test/x"),
    )
    assert (
        apply_overrides(
            [midnight],
            [DropRule(match=EventMatcher(subject="emisja", start=time(0, 40)))],
            "uafm",
        )
        == []
    )
    assert apply_overrides(
        [midnight],
        [DropRule(match=EventMatcher(subject="emisja", start=time(23, 40)))],
        "uafm",
    ) == [midnight]


def test_empty_match_fails_fast():
    with pytest.raises(ValueError, match="at least one selector"):
        EventMatcher()


def test_end_before_start_fails_fast():
    with pytest.raises(ValueError, match="strictly after"):
        AddRule(
            date=date(2026, 12, 15),
            start=time(14, 0),
            end=time(12, 30),
            subject="Emisja głosu",
            title="Emisja głosu",
            kind="exercise",
        )
    with pytest.raises(ValueError, match="strictly after"):
        AdjustSet(start=time(14, 0), end=time(12, 30))


def test_adjust_single_clock_validates_result():
    event = _event(start="10:00", end="11:30")
    rule = AdjustRule(
        match=EventMatcher(subject="emisja"),
        set=AdjustSet(start=time(12, 0)),
    )
    with pytest.raises(ValueError, match="strictly after"):
        apply_overrides([event], [rule], "uafm")


def test_rules_apply_in_order():
    event = _event(day="2026-12-08", start="10:00", end="11:30")
    rules = [
        AdjustRule(
            match=EventMatcher(subject="emisja"),
            set=AdjustSet(start=time(15, 0), end=time(17, 25)),
        ),
        DropRule(match=EventMatcher(subject="emisja")),
    ]
    assert apply_overrides([event], rules, "uafm") == []
