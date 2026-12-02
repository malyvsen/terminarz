import pytest
from uafm_timetable.mapping import rows_to_events
from uafm_timetable.tables import parse_tables
from uafm_timetable.texts import (
    canonicalize_room,
    clean_subject,
    normalize_groups,
)


def _header():
    return [
        "Czas\nod",
        "",
        "Czas\ndo",
        "Liczba godzin",
        "Zajęcia",
        "Forma zaj.",
        "Grupy",
        "Sala",
        "Prowadzący",
        "Forma\nzaliczenia",
        "Toki nauki",
        "Uwagi",
    ]


def _class_row(subject="Wiedza o teatrze", **overrides):
    row = [
        "",
        "18:50",
        "20:25",
        "2h00m",
        subject,
        "Wyk",
        "Aktorstwo/26/S\nS",
        "bud.B B 020",
        "dr hab.\nLucjan\nWróblewski",
        "Zaliczenie\nocena",
        "Aktorstwo S mgr 5.00 2026/2027\nzimowy",
        "",
    ]
    for key, value in overrides.items():
        index = {
            "start": 1,
            "end": 2,
            "subject": 4,
            "form": 5,
            "groups": 6,
            "room": 7,
            "lecturer": 8,
        }[key]
        row[index] = value
    return row


def _pages(*tables):
    return [list(table) for table in tables]


def test_header_shapes_skipped():
    pages = _pages(
        [
            _header(),
            ["Data Zajęć: 2026.10.19 poniedziałek"] + [""] * 11,
            _class_row(),
            _header(),
            _class_row(subject="Emisja głosu", form="War"),
        ]
    )
    rows = parse_tables(pages)
    assert [row.subject for row in rows] == ["Wiedza o teatrze", "Emisja głosu"]


def test_date_carry_over_across_pages():
    pages = _pages(
        [
            ["Data Zajęć: 2026.10.26 poniedziałek"] + [""] * 11,
            _class_row(subject="First"),
        ],
        [
            _header(),
            _class_row(subject="Second"),
        ],
    )
    rows = parse_tables(pages)
    assert [row.day.isoformat() for row in rows] == ["2026-10-26", "2026-10-26"]


def test_hyphenated_words_joined():
    pages = _pages(
        [
            ["Data Zajęć: 2026.10.30 piątek"] + [""] * 11,
            _class_row(
                subject="Język filmu\ni telewizji",
                lecturer="mgr Leokadia\nPiotrowska-\nOstrowska",
            ),
        ]
    )
    (row,) = parse_tables(pages)
    assert row.subject == "Język filmu i telewizji"
    assert row.lecturer == "mgr Leokadia Piotrowska-Ostrowska"


def test_groups_split_across_lines():
    assert normalize_groups("Aktorstwo/26/W\nAR/C/SS") == "Aktorstwo/26/WAR/C/SS"


def test_room_canonicalization():
    assert (
        canonicalize_room("bud.D D 319 -\nPRACOWNIA\nAKTORSKA")
        == "bud.D D 319 - PRACOWNIA AKTORSKA"
    )


def test_trailing_kind_suffix_cleanup():
    assert clean_subject("Wiedza o teatrze Wyk", "Wyk") == "Wiedza o teatrze"
    assert clean_subject("Wiedza o teatrze", "Wyk") == "Wiedza o teatrze"


def test_malformed_rows_raise_errors():
    with pytest.raises(ValueError):
        parse_tables(_pages([_class_row()]))
    with pytest.raises(ValueError):
        parse_tables(
            _pages(
                [
                    ["Data Zajęć: 2026.10.19 poniedziałek"] + [""] * 11,
                    _class_row(start="morning"),
                ]
            )
        )
    with pytest.raises(ValueError):
        parse_tables(
            _pages(
                [
                    ["Data Zajęć: 2026.10.19 poniedziałek"] + [""] * 11,
                    _class_row(subject="   "),
                ]
            )
        )


def test_mapping_preserves_fields():
    pages = _pages(
        [
            ["Data Zajęć: 2026.10.19 poniedziałek"] + [""] * 11,
            _class_row(),
        ]
    )
    (event,) = rows_to_events(parse_tables(pages))
    assert event.provider == "uafm"
    assert event.title == "Wiedza o teatrze"
    assert event.location == "bud.B B 020"
    assert event.start.isoformat() == "2026-10-19T18:50:00+02:00"
    assert event.end.isoformat() == "2026-10-19T20:25:00+02:00"
    assert "Lucjan" in event.description
    assert "Aktorstwo" in event.description
    assert event.group != ""
    assert event.subject == "Wiedza o teatrze"
