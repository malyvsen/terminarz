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
        "Lecturer: dr hab. Lucjan Wróblewski\n"
        "Credit: Zaliczenie ocena\n"
        "Notes: Zajęcia odwołane Online"
    )


def test_empty_notes_omitted():
    events = events_from_ical(parse_ical(SAMPLE))
    assert events[1].description == (
        "Lecturer: mgr Leokadia Piotrowska\nCredit: Zaliczenie"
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


def test_missing_date_fails_loud():
    with pytest.raises(ValueError, match="Missing DTSTART"):
        events_from_ical(
            parse_ical(
                "BEGIN:VCALENDAR\r\n"
                "BEGIN:VEVENT\r\n"
                "UID:evt-1@dziekanat\r\n"
                "DTEND:20261019T202500\r\n"
                "SUMMARY:Wiedza o teatrze\r\n"
                "END:VEVENT\r\n"
                "END:VCALENDAR\r\n"
            )
        )


def test_tzid_fails_loud_end_to_end():
    with pytest.raises(ValueError, match="TZID"):
        events_from_ical(
            parse_ical(
                "BEGIN:VCALENDAR\r\n"
                "BEGIN:VEVENT\r\n"
                "UID:evt-1@dziekanat\r\n"
                "DTSTART;TZID=Europe/Warsaw:20261019T185000\r\n"
                "DTEND:20261019T202500\r\n"
                "SUMMARY:Wiedza o teatrze\r\n"
                "END:VEVENT\r\n"
                "END:VCALENDAR\r\n"
            )
        )


def test_rrule_fails_loud_end_to_end():
    with pytest.raises(ValueError, match="Recurring"):
        events_from_ical(
            parse_ical(
                "BEGIN:VCALENDAR\r\n"
                "BEGIN:VEVENT\r\n"
                "UID:evt-1@dziekanat\r\n"
                "DTSTART:20261019T185000\r\n"
                "DTEND:20261019T202500\r\n"
                "RRULE:FREQ=WEEKLY\r\n"
                "SUMMARY:Wiedza o teatrze\r\n"
                "END:VEVENT\r\n"
                "END:VCALENDAR\r\n"
            )
        )
