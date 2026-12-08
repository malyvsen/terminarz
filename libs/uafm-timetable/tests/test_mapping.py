import pytest
from test_ics import SAMPLE
from uafm_timetable.ics import IcalEvent, parse_ical
from uafm_timetable.mapping import events_from_ical


def _record(**overrides) -> IcalEvent:
    base = {
        "uid": "evt-1@dziekanat",
        "summary": "Wiedza o teatrze",
        "dtstart": "20261019T185000",
        "dtend": "20261019T202500",
        "description": (
            "Grupy: Wyk\n"
            "Przedmiot: Wiedza o teatrze\n"
            "Sala: bud.B B 020\n"
            "Prowadzący: dr hab. Lucjan Wróblewski\n"
            "Forma zaliczenia: Zaliczenie ocena\n"
            "Forma zajęć: 1\n"
            "Uwagi:"
        ),
    }
    base.update(overrides)
    return IcalEvent(**base)


def test_field_placement():
    (event,) = events_from_ical(parse_ical(SAMPLE)[:1])
    assert event.provider == "uafm"
    assert event.title == "Wiedza o teatrze"
    assert event.subject == "Wiedza o teatrze"
    assert event.kind == "Wyk"
    assert event.location == "bud.B B 020"
    assert event.start.isoformat() == "2026-10-19T18:50:00+02:00"
    assert event.end.isoformat() == "2026-10-19T20:25:00+02:00"
    assert event.source.url == "dziekanat-export"
    assert event.source.row == "evt-1@dziekanat"
    assert event.description == (
        "Prowadzący: dr hab. Lucjan Wróblewski\n"
        "Forma zaliczenia: Zaliczenie ocena\n"
        "Uwagi: Zajęcia odwołane Online"
    )


def test_empty_notes_omitted():
    events = events_from_ical(parse_ical(SAMPLE))
    assert events[1].description == (
        "Prowadzący: mgr Leokadia Piotrowska\nForma zaliczenia: Zaliczenie"
    )
    assert events[1].kind == "War"


def test_subject_falls_back_to_summary():
    (event,) = events_from_ical([_record(description="Grupy: Wyk")])
    assert event.subject == "Wiedza o teatrze"


def test_unknown_grupy_code_fails_loud():
    with pytest.raises(ValueError, match="Unknown Grupy.*evt-1@dziekanat"):
        events_from_ical([_record(description="Grupy: Foo")])
    with pytest.raises(ValueError, match="Unknown Grupy.*evt-1@dziekanat"):
        events_from_ical([_record(description="Przedmiot: X")])


def test_bad_date_fails_loud():
    with pytest.raises(ValueError, match="Bad DTSTART.*evt-1@dziekanat"):
        events_from_ical([_record(dtstart="2026-10-19 18:50")])


def test_end_before_start_fails_loud():
    with pytest.raises(ValueError, match="End before start.*evt-1@dziekanat"):
        events_from_ical([_record(dtstart="20261019T202500", dtend="20261019T185000")])


def test_empty_summary_fails_loud():
    with pytest.raises(ValueError, match="Empty subject.*evt-1@dziekanat"):
        events_from_ical([_record(summary="   ")])
