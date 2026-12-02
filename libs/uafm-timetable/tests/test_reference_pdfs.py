from pathlib import Path

from uafm_timetable.tables import parse_pdf_tables

DATA = Path(__file__).parent / "data"


def test_reference_a_header_and_dates():
    rows = parse_pdf_tables(str(DATA / "uafm-table-layout-a.pdf"))
    assert len(rows) == 8
    days = sorted({row.day.isoformat() for row in rows})
    assert days == ["2026-10-19", "2026-10-20", "2026-10-21", "2026-10-22"]


def test_reference_a_hyphenation_and_rooms():
    rows = parse_pdf_tables(str(DATA / "uafm-table-layout-a.pdf"))
    by_subject = {row.subject: row for row in rows}
    assert by_subject["Elementarne zadania aktorskie"].room.startswith("bud.D D 322")
    assert "PRACOWNIA AKTORSKA" in by_subject["Emisja głosu"].room
    assert by_subject["Świadomość ciała"].room == "bud.D D - 02 - SALA BALETOWA"
    lecturers = {row.lecturer for row in rows}
    assert "dr hab. Eleonora Rutkowska" in lecturers


def test_reference_b_date_carry_over_across_pages():
    rows = parse_pdf_tables(str(DATA / "uafm-table-layout-b.pdf"))
    assert len(rows) == 18
    carried = [row for row in rows if row.subject == "Bezpieczeństwo lokalne"]
    assert len(carried) == 1
    assert carried[0].day.isoformat() == "2026-10-26"
    hyphenated = [row for row in rows if "Piotrowska-Ostrowska" in row.lecturer]
    assert len(hyphenated) == 1
    assert hyphenated[0].lecturer == "mgr Leokadia Piotrowska-Ostrowska"
    assert hyphenated[0].day.isoformat() == "2026-10-30"
