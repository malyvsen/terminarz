from datetime import date, datetime

import pytest
from cmuj_sources import (
    CatalogEntry,
    Kind,
    covers,
    exercise_letter,
    extract_matrix_events,
    get_weeks,
    is_skip_text,
    neurology_code,
    parse_chirurgia_pdf,
    parse_chirurgia_tables,
    parse_interna_pdf,
    parse_interna_tables,
    parse_neurology_workbook,
    parse_okulistyka_document,
    parse_okulistyka_seminaria,
    parse_session_band,
    parse_session_bands,
    parse_source_file,
    parse_subgroup,
    parse_week_header,
    repair_vertical_text,
    roman_to_int,
    suppress_placeholders,
    weekday_number,
)
from docx import Document
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

WEEKS = get_weeks()
NOW = datetime(2026, 9, 1, 12, 0, tzinfo=WARSAW)


def _entry(
    kind: Kind = "rotation-matrix",
    subject: str = "Neurologia",
    subject_codes: dict[str, str] | None = None,
    groups: tuple[str, ...] = ("8",),
) -> CatalogEntry:
    return CatalogEntry(
        key="test",
        url="https://example.test/file",
        kind=kind,
        academic_year="2026/2027",
        subject=subject,
        current=True,
        groups=groups,
        subject_codes=subject_codes or {},
    )


def test_matrix_helpers():
    assert repair_vertical_text("enlowod") == "dowolne"
    assert repair_vertical_text("aicęjaZ") == "Zajęcia"
    assert is_skip_text("SESJA ZIMOWA")
    assert is_skip_text("Fakultety / Zajęcia dowolne")
    assert not is_skip_text("Neurologia")
    assert parse_week_header("12") == 12
    assert parse_week_header("16-17") is None
    assert parse_week_header("") is None
    assert parse_session_band("tydzień 1-7") == (1, 7)
    assert parse_session_band("nothing") is None
    assert parse_session_bands(
        "tydzień 1-7 tydzień 8-15 tydzień 20-26 tydzień 27-34"
    ) == [
        (1, 7),
        (8, 15),
        (20, 26),
        (27, 34),
    ]
    assert parse_session_bands("nothing") == []
    assert weekday_number("Śr") == 2
    assert weekday_number("Pt") == 4
    assert weekday_number("Xx") is None
    assert roman_to_int("IX") == 9
    assert roman_to_int("XVIII") == 18


def _matrix_pdf(
    path,
    block_subjects: tuple[str, str] = ("Chirurgia", "Ginekologia"),
    extra_tables: bool = True,
):
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4))
    grid = [
        ["Grupa \\ Tydzień", "1", "2", "3"],
        ["8", "", "", ""],
        ["9", "", "", ""],
    ]
    grid_style = TableStyle(
        [
            ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ("BACKGROUND", (1, 1), (1, 1), colors.green),
            ("BACKGROUND", (2, 1), (2, 1), colors.red),
            ("BACKGROUND", (1, 2), (2, 2), colors.blue),
        ]
    )
    legend = [["", block_subjects[0]], ["", block_subjects[1]], ["EBM", "Ebm Subject"]]
    legend_style = TableStyle(
        [
            ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ("BACKGROUND", (0, 0), (0, 0), colors.green),
            ("BACKGROUND", (0, 1), (0, 1), colors.red),
        ]
    )
    story = [
        Table(grid, style=grid_style),
        Spacer(1, 24),
        Table(legend, style=legend_style),
    ]
    if not extra_tables:
        doc.build(story)
        return
    sessions = [["Gr.", "Wt", "Sr"], ["8", "", "EBM"]]
    sessions_style = TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)])
    lectures = [["Tydzień dydakt.", "1"], ["Pn", "Neu"]]
    lectures_style = TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)])
    spring_lectures = [["20", "21", "22"], ["Neu", "", "2xLAR"]]
    spring_style = TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)])
    story.extend(
        [
            Spacer(1, 24),
            Paragraph("tydzień 1-7", style=getSampleStyleSheet()["Normal"]),
            Table(sessions, style=sessions_style),
            Spacer(1, 24),
            Table(lectures, style=lectures_style),
            Spacer(1, 24),
            Table(spring_lectures, style=spring_style),
        ]
    )
    doc.build(story)


def test_matrix_synthetic_pdf(tmp_path):
    path = tmp_path / "matrix.pdf"
    _matrix_pdf(path)
    entry = _entry(kind="rotation-matrix", groups=())
    events = extract_matrix_events(str(path), entry, WEEKS, "8")
    by_kind_subject = {(e.kind, e.subject) for e in events}
    assert ("block", "Chirurgia") in by_kind_subject
    assert ("block", "Ginekologia") in by_kind_subject
    assert events
    blocks = [e for e in events if e.kind == "block"]
    assert {e.start.date().isoformat() for e in blocks} == {
        d.isoformat() for d in WEEKS.dates_for("five_day", 1)
    } | {d.isoformat() for d in WEEKS.dates_for("five_day", 2)}
    sessions = [e for e in events if e.kind == "session"]
    assert sessions and all(e.subject == "Ebm Subject" for e in sessions)
    assert all(e.start.weekday() == 2 for e in sessions)
    lectures = [e for e in events if e.kind == "lecture"]
    assert lectures and all(e.start.weekday() == 0 for e in lectures)
    by_date = {e.start.date(): e.subject for e in lectures}

    def _monday(week: int):
        return next(
            day for day in WEEKS.dates_for("five_day", week) if day.weekday() == 0
        )

    assert by_date.get(_monday(1)) == "Neu"
    assert by_date.get(_monday(20)) == "Neu"
    assert _monday(21) not in by_date
    assert by_date.get(_monday(22)) == "2xLAR"


def test_matrix_medycyna_rodzinna_starts_at_0730(tmp_path):
    path = tmp_path / "rodzinna-matrix.pdf"
    _matrix_pdf(
        path,
        block_subjects=("Medycyna rodzinna", "Chirurgia"),
        extra_tables=False,
    )
    entry = _entry(kind="rotation-matrix", groups=())
    events = extract_matrix_events(str(path), entry, WEEKS, "8")
    blocks = [e for e in events if e.kind == "block"]
    rodzinna = [e for e in blocks if e.subject == "Medycyna rodzinna"]
    other = [e for e in blocks if e.subject == "Chirurgia"]
    assert rodzinna and other
    assert all((e.start.hour, e.start.minute) == (7, 30) for e in rodzinna)
    assert all((e.start.hour, e.start.minute) == (8, 0) for e in other)
    assert all((e.end.hour, e.end.minute) == (13, 30) for e in blocks)


def _matrix_multiband_pdf(path):
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4))
    style = getSampleStyleSheet()["Normal"]
    inner_style = TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)])
    left = Table(
        [["Gr.", "Wt", "Sr"], ["8", "", "EBM"]],
        colWidths=[60, 60, 60],
        style=inner_style,
    )
    right = Table(
        [["Gr.", "Wt", "Sr"], ["8", "PM", ""]],
        colWidths=[60, 60, 60],
        style=inner_style,
    )
    doc.build(
        [
            Paragraph(
                "tydzień 1-7 tydzień 8-15 tydzień 20-26 tydzień 27-34",
                style=style,
            ),
            Table([[left, right]], colWidths=[250, 250]),
        ]
    )


def test_matrix_multiband_sessions(tmp_path):
    path = tmp_path / "matrix-multiband.pdf"
    _matrix_multiband_pdf(path)
    entry = _entry(
        kind="rotation-matrix",
        groups=(),
        subject_codes={"EBM": "Ebm Subject", "PM": "Pm Subject"},
    )
    events = extract_matrix_events(str(path), entry, WEEKS, "8")
    sessions = [e for e in events if e.kind == "session"]
    by_description = {e.description for e in sessions}
    assert "Afternoon session weeks 1-7" in by_description
    assert "Afternoon session weeks 8-15" in by_description
    left_band = [e for e in sessions if e.subject == "Ebm Subject"]
    right_band = [e for e in sessions if e.subject == "Pm Subject"]
    assert left_band and all(
        e.description == "Afternoon session weeks 1-7" for e in left_band
    )
    assert right_band and all(
        e.description == "Afternoon session weeks 8-15" for e in right_band
    )


def _neuro_book(path):
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet["A3"] = "2026"
    sheet["D3"] = "Miejsce"
    for col, code in enumerate(["8A", "8B"], start=5):
        sheet.cell(row=3, column=col, value=code)
    sheet.append([])
    sheet.append(["02.10 (pt)", "8.30-10.00", "Seminarium", "NSSU1", "", "Dr X"])
    sheet.append(["", "10.15-11.45", "Ćwiczenia", "B3", "Dr Y", ""])
    book.save(path)


def test_neurology_real_shape(tmp_path):
    path = tmp_path / "neuro.xlsx"
    _neuro_book(path)
    entry = _entry(kind="neurology-rozpis")
    events = parse_neurology_workbook(str(path), entry, "8", "8.2")
    assert len(events) == 1
    assert events[0].location == "NSSU1"
    assert events[0].kind == "seminar"
    assert events[0].start == datetime(2026, 10, 2, 8, 30, tzinfo=WARSAW)
    assert parse_neurology_workbook(str(path), entry, "9", "9.3") == []


def test_neurology_bad_date_raises(tmp_path):
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet["D3"] = "Miejsce"
    sheet.cell(row=3, column=5, value="8B")
    sheet.append([])
    sheet.append(["not-a-date", "08:30-10:00", "Seminarium", "NSSU1", "Dr X"])
    path = tmp_path / "bad.xlsx"
    book.save(path)
    with pytest.raises(ValueError, match="Bad neurology date"):
        parse_neurology_workbook(str(path), _entry(), "8", "8.2")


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


def _interna_pdf(path):
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4))
    grid = [
        ["SEMESTR ZIMOWY", "", "", "", ""],
        ["Gr. sem.", "Gr. ćwicz.", "Podgrupa", "I", ""],
        ["", "", "", "02-07.10", ""],
        ["", "", "", "1-2", "3-4"],
        ["8", "8.2", "8.2.1", "1. KChSN", ""],
        ["", "", "8.2.2", "", "Pulm-SU"],
    ]
    style = TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)])
    doc.build([Table(grid, style=style)])


def test_interna_pdf_real_shape(tmp_path):
    path = tmp_path / "interna.pdf"
    _interna_pdf(path)
    entry = _entry(
        kind="interna",
        subject="Choroby wewnętrzne",
        subject_codes={"KChSN": "Klinika Chorób Serca i Naczyń"},
    )
    blocks = parse_interna_pdf(str(path), entry, WEEKS)
    assert len(blocks) == 2
    assert blocks[0]["unit_code"] == "KChSN"
    assert blocks[0]["exercise_group"] == "2"
    assert blocks[0]["dates"] == list(WEEKS.dates_for("four_day", 1)[:2])
    assert blocks[1]["dates"] == list(WEEKS.dates_for("four_day", 1)[2:4])
    events = parse_interna_tables(blocks, entry, "8", "8.2.1")
    assert len(events) == 2
    assert "Klinika Chorób Serca i Naczyń" in events[0].title


def _chirurgia_pdf(path):
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4))
    grid = [
        ["Blok jesienny", "", "", ""],
        ["Tygodnie dydaktyczne", "1", "", ""],
        ["Miesiąc", "X", "X", "X"],
        ["Dzień tygodnia", "Pt", "Pn", "Wt"],
        ["Data", "2", "5", "6"],
        ["IV rok", "", "", ""],
        ["Chirurgia (II Katedra Chirurgii)", "8", "8", "9"],
        ["Dni pracy własnej", "8", "", ""],
    ]
    style = TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)])
    doc.build([Table(grid, style=style)])


def test_chirurgia_pdf_real_shape(tmp_path):
    path = tmp_path / "chirurgia.pdf"
    _chirurgia_pdf(path)
    entry = _entry(kind="chirurgia", subject="Chirurgia")
    rows = parse_chirurgia_pdf(str(path), entry)
    assert len(rows) == 3
    assert rows[0] == {
        "subject": "Chirurgia (II Katedra Chirurgii)",
        "date": "2026-10-02",
        "groups": ["8"],
    }
    events = parse_chirurgia_tables(rows, entry, "8")
    assert len(events) == 2


def test_chirurgia_exact_dean_match():
    entry = _entry(kind="chirurgia", subject="Chirurgia")
    rows = [
        {"subject": "Appendectomy", "date": "2026-12-02", "groups": ["8", "9"]},
        {"subject": "Hernia", "date": "2026-12-03", "groups": ["9"]},
    ]
    events = parse_chirurgia_tables(rows, entry, "8")
    assert len(events) == 1
    assert events[0].title == "Appendectomy block"


def _oku_doc(path):
    doc = Document()
    doc.add_paragraph("Grupa 8")
    table = doc.add_table(rows=3, cols=5)
    table.rows[0].cells[0].text = ""
    table.rows[0].cells[1].text = "02.10\npt"
    table.rows[0].cells[2].text = "05.10\npon"
    table.rows[0].cells[3].text = "06.10\nwt"
    table.rows[0].cells[4].text = "07.10\nśr"
    table.rows[1].cells[0].text = "Ambulatorium Ogólne"
    table.rows[1].cells[1].text = "2\nDr Abacka"
    table.rows[1].cells[2].text = "1\nDr Beck"
    table.rows[1].cells[3].text = "--"
    table.rows[1].cells[4].text = "–"
    table.rows[2].cells[0].text = "Zajęcia z opiekunem"
    table.rows[2].cells[1].text = "ZAJĘCIA WPROWADZAJĄCE"
    table.rows[2].cells[2].text = "SEMINARIA (2)"
    table.rows[2].cells[3].text = "SEMINARIA (2-4)"
    table.rows[2].cells[4].text = "-"
    doc.add_paragraph("Zajęcia odbywają się w godz. 8:30 – 11:45 w Katedrze Okulistyki")
    doc.add_paragraph("Grupa 9")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = ""
    table.rows[0].cells[1].text = "22.12\nwt"
    table.rows[1].cells[0].text = "Ambulatorium Ogólne"
    table.rows[1].cells[1].text = "3\nDr Filemonowicz"
    doc.add_paragraph("Zajęcia odbywają się w godz. 8:15 – 11:45")
    doc.save(path)


def _oku_sem_doc(path):
    doc = Document()
    doc.add_paragraph("Grupa 8")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Data seminarium"
    table.rows[0].cells[1].text = "Tytuł"
    table.rows[1].cells[0].text = "02.10.2026\n8:30 – 9:15"
    table.rows[1].cells[1].text = "Glaucoma basics"
    doc.save(path)


def _oku_shift_docs(tmp_path):
    """Harmonogram plus seminaria docs mirroring the real table-before-label shift."""

    harm = Document()
    harm.add_paragraph("Grupa 4")
    table = harm.add_table(rows=2, cols=3)
    table.rows[0].cells[0].text = ""
    table.rows[0].cells[1].text = "02.10\npt\nSEM 1"
    table.rows[0].cells[2].text = "06.10\nwt\nSEM 2"
    table.rows[1].cells[0].text = "Ambulatorium Ogólne"
    table.rows[1].cells[1].text = "ZAJĘCIA WPROWADZAJĄCE"
    table.rows[1].cells[2].text = "SEMINARIA (3)"
    harm.add_paragraph("Zajęcia odbywają się w godz. 8:30 – 11:45")
    harm.add_paragraph("Grupa 10")
    table = harm.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = ""
    table.rows[0].cells[1].text = "17.11\nwt\nSEM 1"
    table.rows[1].cells[0].text = "Ambulatorium Ogólne"
    table.rows[1].cells[1].text = "3\nDr Who"
    harm.add_paragraph("Zajęcia odbywają się w godz. 8:30 – 11:45")
    harm_path = tmp_path / "harm.docx"
    harm.save(harm_path)

    sem = Document()
    table = sem.add_table(rows=3, cols=2)
    table.rows[0].cells[0].text = "Data seminarium"
    table.rows[0].cells[1].text = "Tytuł"
    table.rows[1].cells[0].text = "02.10.2026\n8:30 – 9:15"
    table.rows[1].cells[1].text = "Intro seminar"
    table.rows[2].cells[0].text = "06.10.2026\n8:30 – 9:15"
    table.rows[2].cells[1].text = "Drugs seminar"
    sem.add_paragraph("Grupa 4")
    table = sem.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Data seminarium"
    table.rows[0].cells[1].text = "Tytuł"
    table.rows[1].cells[0].text = "17.11.2026\n8:30 – 9:15"
    table.rows[1].cells[1].text = "Basics seminar"
    sem.add_paragraph("Grupa 10")
    sem_path = tmp_path / "shift-sem.docx"
    sem.save(sem_path)
    return (harm_path, sem_path)


def test_okulistyka_real_shape(tmp_path):
    entry = _entry(kind="okulistyka", subject="Okulistyka", groups=("8",))
    path = tmp_path / "oku.docx"
    _oku_doc(path)
    scoped = parse_okulistyka_document(str(path), entry, "8", "8.2")
    assert {e.kind for e in scoped} == {"rotation", "clinical"}
    assert len(scoped) == 2
    assert all("B" in e.title for e in scoped if e.kind == "rotation")
    assert "--" not in {e.title for e in scoped}
    assert not any("SEMINARIA (" in e.title for e in scoped)
    assert all(
        (e.start.hour, e.start.minute) == (8, 30)
        and (e.end.hour, e.end.minute) == (11, 45)
        for e in scoped
    )
    scoped_unit = parse_okulistyka_document(str(path), entry, "8", "8.2.1")
    assert {e.kind for e in scoped_unit} == {"rotation", "clinical"}
    assert all("B" in e.title for e in scoped_unit if e.kind == "rotation")

    late_entry = _entry(kind="okulistyka", subject="Okulistyka", groups=("9",))
    late = parse_okulistyka_document(str(path), late_entry, "9", "9.3")
    assert len(late) == 1
    assert late[0].start == datetime(2026, 12, 22, 8, 15, tzinfo=WARSAW)
    assert late[0].end == datetime(2026, 12, 22, 11, 45, tzinfo=WARSAW)

    sem_entry = _entry(kind="okulistyka-seminaria", groups=("8", "9"))
    sem_path = tmp_path / "sem.docx"
    _oku_sem_doc(sem_path)
    seminars = parse_okulistyka_seminaria(str(sem_path), sem_entry, "8")
    assert len(seminars) == 1
    assert seminars[0].start == datetime(2026, 10, 2, 8, 30, tzinfo=WARSAW)


def test_okulistyka_missing_hours_falls_back(tmp_path, caplog):
    import logging

    doc = Document()
    doc.add_paragraph("Grupa 8")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = ""
    table.rows[0].cells[1].text = "22.12\nwt"
    table.rows[1].cells[0].text = "Ambulatorium Ogólne"
    table.rows[1].cells[1].text = "2\nDr Abacka"
    path = tmp_path / "oku-no-hours.docx"
    doc.save(path)
    with caplog.at_level(logging.WARNING):
        events = parse_okulistyka_document(
            str(path), _entry(kind="okulistyka", subject="Okulistyka"), "8", "8.2"
        )
    assert len(events) == 1
    assert events[0].start == datetime(2026, 12, 22, 8, 30, tzinfo=WARSAW)
    assert events[0].end == datetime(2026, 12, 22, 11, 45, tzinfo=WARSAW)
    assert any("hours" in record.message for record in caplog.records)


def test_okulistyka_whole_group_day_collapses(tmp_path):
    doc = Document()
    doc.add_paragraph("Grupa 8")
    table = doc.add_table(rows=5, cols=2)
    table.rows[0].cells[0].text = ""
    table.rows[0].cells[1].text = "15.12\nwt"
    stations = (
        "Ambulatorium Ogólne",
        "Zajęcia z opiekunem grupy",
        "Poradnia Neurookulistyki i Leczenia Zeza",
        "Oddział Kliniczny i Sala Operacyjna",
    )
    for row_index, station in enumerate(stations, start=1):
        table.rows[row_index].cells[0].text = station
        table.rows[row_index].cells[1].text = "ZAJĘCIA WPROWADZAJĄCE"
    doc.add_paragraph("Zajęcia odbywają się w godz. 8:30 – 11:45")
    path = tmp_path / "oku-intro.docx"
    doc.save(path)
    events = parse_okulistyka_document(
        str(path), _entry(kind="okulistyka", subject="Okulistyka"), "8", "8.2"
    )
    assert len(events) == 1
    assert events[0].start == datetime(2026, 12, 15, 8, 30, tzinfo=WARSAW)
    assert events[0].end == datetime(2026, 12, 15, 11, 45, tzinfo=WARSAW)


def test_okulistyka_seminaria_sem_date_attribution(tmp_path, caplog):
    import logging

    harm_path, sem_path = _oku_shift_docs(tmp_path)
    entry = _entry(
        kind="okulistyka-seminaria", subject="Okulistyka", groups=("4", "10")
    )
    with caplog.at_level(logging.WARNING):
        four = parse_okulistyka_seminaria(
            str(sem_path), entry, "4", harmonogram_path=str(harm_path)
        )
        ten = parse_okulistyka_seminaria(
            str(sem_path), entry, "10", harmonogram_path=str(harm_path)
        )
    assert {event.start.date().isoformat() for event in four} == {
        "2026-10-02",
        "2026-10-06",
    }
    assert len(ten) == 1
    assert ten[0].start == datetime(2026, 11, 17, 8, 30, tzinfo=WARSAW)
    assert len(four) + len(ten) == 3
    assert any("SEM-date" in record.message for record in caplog.records)


def test_group_matching_boundaries():
    assert covers((), "8")
    assert covers(("8",), "8")
    assert not covers(("9",), "8")
    assert parse_subgroup("8.2") == ("8", "2", None)
    assert parse_subgroup("8.2.1") == ("8", "2", "1")


def test_canonical_group_projections():
    assert exercise_letter("2.3") == "C"
    assert exercise_letter("2.3.1") == "C"
    assert neurology_code("2", "2.3") == "2C"
    assert neurology_code("2", "2.3.1") == "2C"
    with pytest.raises(ValueError, match="Invalid subgroup"):
        exercise_letter("oops")


def test_cutoff_filters_ended_events():
    entry = _entry(kind="chirurgia", subject="Chirurgia")
    rows = [{"subject": "Past", "date": "2026-10-01", "groups": ["8"]}]
    late = datetime(2026, 12, 1, 12, 0, tzinfo=WARSAW)
    assert (
        parse_source_file("unused", entry, WEEKS, "8", "8.2", late, tables=rows) == []
    )


def _placeholder(start_h: int) -> Event:
    day = date(2026, 12, 2)
    return Event(
        provider="cmuj",
        title="Matrix block",
        start=datetime(day.year, day.month, day.day, start_h, 0, tzinfo=WARSAW),
        end=datetime(day.year, day.month, day.day, start_h + 2, 0, tzinfo=WARSAW),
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
        subject="Neurologia",
        kind="exercise",
        source=SourceLocator(url="https://example.test/detail.xlsx"),
    )
    assert suppress_placeholders([placeholder], [detail]) == [placeholder]
    overlapping = _placeholder(9)
    assert suppress_placeholders([overlapping], [detail]) == []
    overlapping_detail = _placeholder(9)
    assert suppress_placeholders([overlapping_detail], [detail]) == []
    touching = _placeholder(12)
    assert suppress_placeholders([touching], [detail]) == [touching]
