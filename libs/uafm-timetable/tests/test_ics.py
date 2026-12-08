import pytest
from uafm_timetable.ics import IcalEvent, parse_ical

SAMPLE = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "PRODID:-//Dziekanat//Plany//PL\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-1@dziekanat\r\n"
    "DTSTART:20261019T185000\r\n"
    "DTEND:20261019T202500\r\n"
    "SUMMARY:Wiedza o teatrze\r\n"
    "DESCRIPTION:Plan Studenta\\n\\nData zajęć: 2026.10.19 poniedziałek\\n\\nCzas\r\n"
    " od: 18:50\\n\\nCzas do: 20:25\\n\\nLiczba godzin: 2h00m\\n\\nPrzedmiot: Wi\r\n"
    " edza o teatrze\\n\\nForma zajęć: 1\\n\\nGrupy: Wyk\\n\\nSala: bud.B  B  0\r\n"
    " 20\\n\\nProwadzący: dr hab. Lucjan Wróblewski\\n\\nForma zaliczenia: Zalic\r\n"
    " zenie ocena\\n\\nUwagi: Zajęcia odwołane\\nOnline\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-2@dziekanat\r\n"
    "DTSTART:20261020T080000\r\n"
    "DTEND:20261020T093000\r\n"
    "SUMMARY:Emisja głosu\r\n"
    "DESCRIPTION:Plan Studenta\\n\\nData zajęć: 2026.10.20 wtorek\\n\\nCzas\r\n"
    " od: 8:00\\n\\nCzas do: 9:30\\n\\nLiczba godzin: 2h00m\\n\\nPrzedmiot: Em\r\n"
    " isja głosu\\n\\nForma zajęć: 1\\n\\nGrupy: War\\n\\nSala: bud.D D 319\\n\\nPr\r\n"
    " owadzący: mgr Leokadia Piotrowska\\n\\nForma zaliczenia: Zaliczenie\\n\\nUwagi:"
    "\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)

EMPTY = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"


def _vevent(body: str) -> str:
    return (
        "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n" + body + "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )


def test_parses_fixture_events():
    records = parse_ical(SAMPLE)
    assert len(records) == 2
    first, second = records
    assert first.uid == "evt-1@dziekanat"
    assert first.summary == "Wiedza o teatrze"
    assert (first.dtstart, first.dtend) == ("20261019T185000", "20261019T202500")
    assert "\\n" not in first.description
    assert "Plan Studenta" in first.description
    assert "Data zajęć:" in first.description
    assert "Prowadzący: dr hab. Lucjan Wróblewski" in first.description
    assert "Uwagi: Zajęcia odwołane\nOnline" in first.description
    assert second.uid == "evt-2@dziekanat"
    assert "Prowadzący: mgr Leokadia Piotrowska" in second.description


def test_empty_calendar_yields_no_events():
    assert parse_ical(EMPTY) == []


def test_unfold_joins_continuation_lines():
    (record,) = parse_ical(
        _vevent(
            "UID:x\r\n"
            "DTSTART:20261019T185000\r\n"
            "DTEND:20261019T202500\r\n"
            "SUMMARY:Wiedza o tea\r\n"
            " trze\r\n"
            "DESCRIPTION:Grupy: Wyk\r\n"
        )
    )
    assert record.summary == "Wiedza o teatrze"


def test_missing_property_fails_loud():
    with pytest.raises(ValueError, match="Missing DTEND"):
        parse_ical(
            _vevent(
                "UID:x\r\n"
                "DTSTART:20261019T185000\r\n"
                "SUMMARY:Subject\r\n"
                "DESCRIPTION:Grupy: Wyk\r\n"
            )
        )


def test_tzid_qualified_date_fails_loud():
    with pytest.raises(ValueError, match="TZID"):
        parse_ical(
            _vevent(
                "UID:x\r\n"
                "DTSTART;TZID=Europe/Warsaw:20261019T185000\r\n"
                "DTEND:20261019T202500\r\n"
                "SUMMARY:Subject\r\n"
                "DESCRIPTION:Grupy: Wyk\r\n"
            )
        )


def test_rrule_fails_loud():
    with pytest.raises(ValueError, match="Recurring"):
        parse_ical(
            _vevent(
                "UID:x\r\n"
                "DTSTART:20261019T185000\r\n"
                "DTEND:20261019T202500\r\n"
                "RRULE:FREQ=WEEKLY\r\n"
                "SUMMARY:Subject\r\n"
                "DESCRIPTION:Grupy: Wyk\r\n"
            )
        )


def test_non_calendar_body_fails_loud():
    with pytest.raises(ValueError, match="BEGIN:VCALENDAR"):
        parse_ical("<html>login page</html>")


def test_records_are_raw_strings():
    (record,) = parse_ical(
        _vevent(
            "UID:x\r\n"
            "DTSTART:20261019T185000\r\n"
            "DTEND:20261019T202500\r\n"
            "SUMMARY:S\r\n"
            "DESCRIPTION:Grupy: Wyk\r\n"
        )
    )
    assert isinstance(record, IcalEvent)
    assert record.dtstart == "20261019T185000"
