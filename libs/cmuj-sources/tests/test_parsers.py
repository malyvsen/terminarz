from datetime import date, datetime

import pytest
from cmuj_sources import (
    covers,
    dean_number,
    load_weeks,
    parse_chirurgia_tables,
    parse_interna_tables,
    parse_matrix_tables,
    parse_neurology_workbook,
    parse_okulistyka_document,
    parse_okulistyka_seminaria,
    parse_source_file,
    parse_subgroup,
    suppress_placeholders,
)
from cmuj_sources.catalog import CatalogEntry
from docx import Document
from openpyxl import Workbook
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

WEEKS = load_weeks()
NOW = datetime(2026, 9, 1, 12, 0, tzinfo=WARSAW)


def _entry(
    kind: str = "rotation-matrix",
    subject: str = "Neurologia",
    subject_codes: dict[str, str] | None = None,
    groups: tuple[str, ...] = ("8B",),
) -> CatalogEntry:
    return CatalogEntry(
        key="test",
        url="https://example.test/file",
        kind=kind,
        academic_year="2026/2027",
        year="IV",
        subject=subject,
        current=True,
        groups=groups,
        subject_codes=subject_codes or {},
    )


def test_matrix_text_and_color_cells_with_legend():
    entry = _entry(kind="rotation-matrix", subject_codes={"NEU": "Neurologia Full"})
    tables = [
        [
            ["Group", "1", "2"],
            ["8B", "NEU", ""],
            ["8B", "", "sesja"],
        ]
    ]
    events = parse_matrix_tables(
        tables,
        entry,
        WEEKS,
        file_legend={"NEU": "Neurologia File"},
        fills={(0, 1, 1): "NEU"},
    )
    assert events, "color fill must resolve through the legend"
    subjects = {event.subject for event in events}
    assert subjects == {"Neurologia Full"}
    assert all(event.kind == "block" for event in events)


def test_matrix_session_and_lecture_kinds():
    entry = _entry(kind="rotation-matrix", groups=())
    tables = [
        [
            ["Group", "1", "1"],
            ["8B", "S: Chirurgia", "W: Anatomia"],
        ]
    ]
    events = parse_matrix_tables(tables, entry, WEEKS, file_legend={})
    kinds = {(event.subject, event.kind) for event in events}
    assert ("Chirurgia", "session") in kinds
    assert ("Anatomia", "lecture") in kinds


def test_neurology_workbook_group_filtering(tmp_path):
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Date", "Time", "Kind", "Topic", "8A", "8B"])
    sheet.append(["2026-12-02", "08:30-10:00", "exercise", "Reflexes", "", "Dr X"])
    sheet.append(["2026-12-02", "10:15-11:45", "seminar", "Stroke", "Dr Y", ""])
    path = tmp_path / "neuro.xlsx"
    book.save(path)
    entry = _entry(kind="neurology-rozpis")
    events = parse_neurology_workbook(str(path), entry, "8B")
    assert len(events) == 1
    assert events[0].title.endswith("Reflexes")
    assert events[0].group == "8B"
    assert parse_neurology_workbook(str(path), entry, "9Z") == []


def test_neurology_bad_date_raises(tmp_path):
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Date", "Time", "Kind", "Topic", "8B"])
    sheet.append(["not-a-date", "08:30-10:00", "exercise", "T", "Dr X"])
    path = tmp_path / "bad.xlsx"
    book.save(path)
    with pytest.raises(ValueError, match="Bad date"):
        parse_neurology_workbook(str(path), _entry(), "8B")


def test_interna_subgroup_collapse():
    entry = _entry(
        kind="interna",
        subject="Choroby wewnętrzne",
        subject_codes={"I KK": "I Klinika Kardiologii"},
    )
    blocks = [
        {
            "kind": "exercise",
            "dean_group": "8",
            "exercise_group": "2",
            "unit": "1",
            "unit_code": "I KK",
            "dates": [date(2026, 12, 2)],
            "start": "08:00",
            "end": "12:00",
        },
        {
            "kind": "exercise",
            "dean_group": "8",
            "exercise_group": "2",
            "unit": "2",
            "unit_code": "I KK",
            "dates": [date(2026, 12, 3)],
            "start": "08:00",
            "end": "12:00",
        },
        {
            "kind": "seminar",
            "dean_group": "8",
            "date": date(2026, 12, 4),
            "start": "10:00",
            "end": "11:30",
            "topic": "EKG",
        },
    ]
    whole = parse_interna_tables(blocks, entry, "8", "8.2")
    assert {event.start.date().isoformat() for event in whole} == {
        "2026-12-02",
        "2026-12-03",
        "2026-12-04",
    }
    single = parse_interna_tables(blocks, entry, "8", "8.2.1")
    assert {event.start.date().isoformat() for event in single} == {
        "2026-12-02",
        "2026-12-04",
    }
    assert "I Klinika Kardiologii" in whole[0].title
    with pytest.raises(ValueError, match="Invalid subgroup"):
        parse_interna_tables(blocks, entry, "8", "oops")


def test_chirurgia_bare_dean_coverage():
    entry = _entry(kind="chirurgia", subject="Chirurgia")
    rows = [
        {"subject": "Appendectomy", "date": "2026-12-02", "groups": ["8", "9"]},
        {"subject": "Hernia", "date": "2026-12-03", "groups": ["9"]},
    ]
    events = parse_chirurgia_tables(rows, entry, "8B")
    assert len(events) == 1
    assert events[0].title == "Appendectomy block"
    assert events[0].group == "8"


def test_okulistyka_rotations_and_seminaria(tmp_path):
    entry = _entry(kind="okulistyka", subject="Okulistyka", groups=("8",))
    doc = Document()
    doc.add_paragraph("Group 8")
    table = doc.add_table(rows=2, cols=3)
    table.rows[0].cells[0].text = "Day"
    table.rows[0].cells[1].text = "Station 1"
    table.rows[0].cells[2].text = "Station 2"
    table.rows[1].cells[0].text = "2026-12-02"
    table.rows[1].cells[1].text = "Slit lamp"
    table.rows[1].cells[2].text = ""
    path = tmp_path / "oku.docx"
    doc.save(path)
    rotations = parse_okulistyka_document(str(path), entry, "8")
    assert len(rotations) == 1
    assert rotations[0].kind == "rotation"

    sem_entry = _entry(kind="okulistyka-seminaria", groups=("8", "9"))
    sem_doc = Document()
    sem_table = sem_doc.add_table(rows=2, cols=3)
    sem_table.rows[0].cells[0].text = "Date"
    sem_table.rows[0].cells[1].text = "Time"
    sem_table.rows[0].cells[2].text = "Topic"
    sem_table.rows[1].cells[0].text = "2026-12-03"
    sem_table.rows[1].cells[1].text = "10:00-11:30"
    sem_table.rows[1].cells[2].text = "Glaucoma"
    sem_path = tmp_path / "sem.docx"
    sem_doc.save(sem_path)
    seminars = parse_okulistyka_seminaria(str(sem_path), sem_entry, "8")
    assert len(seminars) == 1
    assert seminars[0].group == "8"


def test_group_matching_boundaries():
    assert covers((), "8B")
    assert covers(("8B",), "8B")
    assert covers(("8",), "8B")
    assert not covers(("9",), "8B")
    assert dean_number("11C") == "11"
    assert parse_subgroup("8.2") == ("8", "2", None)
    assert parse_subgroup("8.2.1") == ("8", "2", "1")


def test_cutoff_filters_ended_events():
    entry = _entry(kind="chirurgia", subject="Chirurgia")
    rows = [{"subject": "Past", "date": "2026-10-01", "groups": ["8"]}]
    late = datetime(2026, 12, 1, 12, 0, tzinfo=WARSAW)
    assert (
        parse_source_file("unused", entry, WEEKS, "IV", "8", None, late, tables=rows)
        == []
    )


def _placeholder(start_h: int, group: str = "8B") -> Event:
    day = date(2026, 12, 2)
    return Event(
        provider="cmuj",
        title="Matrix block",
        start=datetime(day.year, day.month, day.day, start_h, 0, tzinfo=WARSAW),
        end=datetime(day.year, day.month, day.day, start_h + 2, 0, tzinfo=WARSAW),
        group=group,
        year="IV",
        subject="Neurologia",
        kind="block",
        source=SourceLocator(url="https://example.test/matrix.pdf"),
    )


def test_overlap_suppression_half_open():
    placeholder = _placeholder(8)
    detail = _placeholder(10)
    detail = Event(
        provider="cmuj",
        title="Detail",
        start=datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW),
        end=datetime(2026, 12, 2, 12, 0, tzinfo=WARSAW),
        group="8B",
        year="IV",
        subject="Neurologia",
        kind="exercise",
        source=SourceLocator(url="https://example.test/detail.xlsx"),
    )
    assert suppress_placeholders([placeholder], [detail]) == [placeholder]
    overlapping = _placeholder(9)
    assert suppress_placeholders([overlapping], [detail]) == []
    other_group = _placeholder(9, group="8C")
    assert suppress_placeholders([other_group], [detail]) == [other_group]
    touching = _placeholder(12)
    assert suppress_placeholders([touching], [detail]) == [touching]
