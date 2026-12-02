"""Rotation-matrix extraction: color fills and vertical text via the file legend.

The morning grid carries almost no text: every rotation cell is a bare color
fill resolved through the legend table on the same page. Session, holiday,
and elective columns carry vertical text which pdfplumber orders bottom to
top, so vertical-origin cells are repaired by full-string reversal.
Afternoon sessions and Monday e-learning lectures are horizontal text tables
parsed separately.
"""

import logging
import re
import unicodedata
from datetime import datetime

from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

from ..catalog import CatalogEntry
from ..groups import dean_number
from ..weeks import TeachingWeeks

logger = logging.getLogger(__name__)

BLOCK_START = (8, 0)
BLOCK_END = (13, 30)
SESSION_START = (14, 30)
SESSION_END = (16, 45)
LECTURE_START = (14, 30)
LECTURE_END = (16, 0)

SKIP_KEYWORDS = ("sesja", "ferie", "fakultet", "zajecia dowolne")

WEEKDAYS = {
    "pn": 0,
    "pon": 0,
    "wt": 1,
    "śr": 2,
    "sr": 2,
    "czw": 3,
    "pt": 4,
    "sob": 5,
    "niedz": 6,
}

BAND_RE = re.compile(r"tydzie[ńn]\s+(\d+)\s*[-–]\s*(\d+)", re.IGNORECASE)

__all__ = [
    "extract_matrix_events",
    "is_skip_text",
    "parse_session_band",
    "parse_week_header",
    "repair_vertical_text",
    "weekday_number",
]


def repair_vertical_text(raw: str) -> str:
    """Reverse a vertical-origin cell string back to reading order."""

    return raw[::-1]


def _strip_diacritics(text: str) -> str:
    folded = text.lower().replace("ł", "l").replace("Ł", "l")
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", folded)
        if not unicodedata.combining(char)
    )


def is_skip_text(text: str) -> bool:
    lowered = _strip_diacritics(text)
    return any(keyword in lowered for keyword in SKIP_KEYWORDS)


def parse_week_header(cell: str) -> int | None:
    text = cell.strip()
    return int(text) if re.fullmatch(r"\d+", text) else None


def parse_session_band(text: str) -> tuple[int, int] | None:
    match = BAND_RE.search(text)
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)))


def weekday_number(name: str) -> int | None:
    return WEEKDAYS.get(name.strip().lower().rstrip("."))


def _normalize_color(color) -> tuple[float, ...] | None:
    if color is None:
        return None
    if isinstance(color, (int, float)):
        return None
    try:
        values = tuple(round(float(v), 3) for v in color)
    except TypeError:
        return None
    if values in ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)):
        return None
    return values


def render_page(pdf_path: str, pageno: int, scale: float = 2.0):
    """Render a PDF page to pixels for fill-color sampling."""

    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(pdf_path)
    try:
        bitmap = document[pageno].render(scale=scale).to_pil().convert("RGB")
    finally:
        document.close()
    return (bitmap, scale)


def sample_fill(image, scale: float, bbox) -> tuple[float, ...] | None:
    """Sample the center pixel of a cell, returning a normalized RGB triple."""

    x0, top, x1, bottom = bbox
    width, height = image.size
    cx = int((x0 + x1) / 2 * scale)
    cy = int((top + bottom) / 2 * scale)
    red = green = blue = 0
    count = 0
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            px, py = cx + dx, cy + dy
            if 0 <= px < width and 0 <= py < height:
                pixel = image.getpixel((px, py))
                red += pixel[0]
                green += pixel[1]
                blue += pixel[2]
                count += 1
    if not count:
        return None
    return _normalize_color(
        (red / count / 255, green / count / 255, blue / count / 255)
    )


def _moment(day, clock: tuple[int, int]) -> datetime:
    return datetime(day.year, day.month, day.day, clock[0], clock[1], tzinfo=WARSAW)


def _cell_moments(weeks: TeachingWeeks, system: str, week: int):
    try:
        return weeks.dates_for(system, week)
    except Exception:
        return ()


def _grid_tables(page):
    try:
        return page.find_tables() or []
    except Exception:
        return []


def _iter_grid(page):
    for table in _grid_tables(page):
        try:
            rows = table.rows
            texts = table.extract() or []
        except Exception:
            continue
        yield (rows, texts)


def _words_in(page, bbox) -> list[dict]:
    x0, top, x1, bottom = bbox
    found = []
    try:
        words = page.extract_words() or []
    except Exception:
        return []
    for word in words:
        cx = (word["x0"] + word["x1"]) / 2
        cy = (word["top"] + word["bottom"]) / 2
        if x0 <= cx <= x1 and top <= cy <= bottom:
            found.append(word)
    return found


def _has_vertical(words: list[dict]) -> bool:
    return any(not word.get("upright", True) for word in words)


def _cell_text(page, bbox, fallback: str) -> str:
    words = _words_in(page, bbox)
    if _has_vertical(words):
        return repair_vertical_text(" ".join(fallback.split()))
    return " ".join(fallback.split())


def parse_legend(page, sampler) -> tuple[dict, dict[str, str]]:
    """Map fill colors and abbreviations to subjects from the legend table.

    The legend swatches carry no text, so labels are read from the loose
    words sitting on the same y-band to the right of each swatch cell.
    """

    colors: dict = {}
    abbrevs: dict[str, str] = {}
    try:
        words = page.extract_words() or []
    except Exception:
        words = []
    for rows, texts in _iter_grid(page):
        if not rows or len(rows) < 2:
            continue
        boxes = _row_cells(rows)
        if not boxes or any(len(row) > 2 for row in boxes):
            continue
        first_cells = [
            (texts[i][0] or "").strip() if i < len(texts) and texts[i] else ""
            for i in range(len(boxes))
        ]
        has_marker = any(
            cell in ("EBM", "LAB", "PM", "STOM", "ZDR") for cell in first_cells
        )
        if not has_marker:
            continue
        for row_index, row in enumerate(boxes):
            if not row:
                continue
            x0, top, x1, bottom = row[0]
            fill = sampler(row[0])
            cell_text = (
                (texts[row_index][0] or "").strip()
                if row_index < len(texts) and texts[row_index]
                else ""
            )
            band = sorted(
                (
                    word
                    for word in words
                    if word["x0"] > x1 + 1
                    and top <= (word["top"] + word["bottom"]) / 2 <= bottom
                ),
                key=lambda word: word["x0"],
            )
            clusters: list[list[str]] = [[]]
            previous = None
            for word in band:
                if previous is not None and word["x0"] - previous > 25:
                    clusters.append([])
                clusters[-1].append(word["text"])
                previous = word["x1"]
            label = " ".join(clusters[0]) if clusters[0] else ""
            if cell_text:
                abbrevs[cell_text] = label or cell_text
            elif fill is not None and label:
                colors[fill] = label
    return (colors, abbrevs)


def _resolve(
    text: str, colors: dict, abbrevs: dict, entry: CatalogEntry, fill
) -> str | None:
    cleaned = " ".join(text.split())
    if not cleaned and fill is None:
        return None
    if cleaned and is_skip_text(cleaned):
        return None
    merged = dict(abbrevs)
    merged.update(entry.subject_codes)
    if cleaned:
        body = cleaned
        if body[:2].upper() in ("S:", "W:"):
            body = body[2:].strip()
        if body in merged:
            return merged[body]
        if " " not in body and len(body) <= 6:
            return None
        return body
    subject = colors.get(fill) if fill is not None else None
    if subject is None:
        return None
    return merged.get(subject, subject)


def extract_matrix_events(
    pdf_path: str,
    entry: CatalogEntry,
    weeks: TeachingWeeks,
    student_group: str,
) -> list[Event]:
    import pdfplumber

    events: list[Event] = []
    wanted = str(student_group).strip()
    dean = dean_number(wanted)
    with pdfplumber.open(pdf_path) as pdf:
        colors: dict = {}
        abbrevs: dict[str, str] = {}
        renders: dict[int, tuple] = {}
        for pageno, page in enumerate(pdf.pages):
            image, scale = render_page(pdf_path, pageno)
            renders[pageno] = (image, scale)

            def _sample(bbox, _image=image, _scale=scale):
                return sample_fill(_image, _scale, bbox)

            page_colors, page_abbrevs = parse_legend(page, _sample)
            colors.update(page_colors)
            abbrevs.update(page_abbrevs)
        for pageno, page in enumerate(pdf.pages):
            image, scale = renders[pageno]

            def _sample(bbox, _image=image, _scale=scale):
                return sample_fill(_image, _scale, bbox)

            events.extend(
                _morning_blocks(
                    page, _sample, entry, weeks, wanted, dean, colors, abbrevs
                )
            )
            events.extend(
                _session_tables(page, entry, weeks, wanted, dean, colors, abbrevs)
            )
            events.extend(_lecture_tables(page, entry, weeks, wanted))
    logger.info("Extracted %d matrix events", len(events))
    return events


def _row_cells(rows) -> list[list[tuple]]:
    """Normalize pdfplumber rows to plain cell-bbox lists."""

    normalized: list[list[tuple]] = []
    for row in rows:
        try:
            cells = list(row.cells)
        except Exception:
            continue
        bboxes: list[tuple] = []
        for cell in cells:
            try:
                bboxes.append(tuple(cell))
            except TypeError, ValueError:
                continue
        normalized.append(bboxes)
    return normalized


def _crop_text(page, bbox) -> str:
    try:
        return page.crop(bbox).extract_text() or ""
    except Exception:
        return ""


def _x_overlap(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0]))


def _morning_blocks(
    page, sampler, entry, weeks, wanted, dean, colors, abbrevs
) -> list[Event]:
    events: list[Event] = []
    for table in _grid_tables(page):
        try:
            boxes = _row_cells(table.rows)
        except Exception:
            continue
        if len(boxes) < 2:
            continue
        header_texts = [_crop_text(page, bbox) for bbox in boxes[0]]
        if not header_texts or "tydzie" not in header_texts[0].lower():
            continue
        header_weeks = [parse_week_header(cell) for cell in header_texts[1:]]
        if not any(week is not None for week in header_weeks):
            continue
        header_boxes = boxes[0][1:]
        for row_index in range(1, len(boxes)):
            row_boxes = boxes[row_index]
            if not row_boxes:
                continue
            label = " ".join(_crop_text(page, row_boxes[0]).split())
            if not label or label.lower() in ("grupa", "gr."):
                continue
            if label != wanted and label != dean:
                continue
            for bbox in row_boxes[1:]:
                best_week = None
                best_overlap = 0.0
                for header_box, week in zip(header_boxes, header_weeks, strict=True):
                    overlap = _x_overlap(bbox, header_box)
                    if overlap > best_overlap:
                        best_overlap = overlap
                        best_week = week
                if best_week is None:
                    continue
                raw = _crop_text(page, bbox)
                text = _cell_text(page, bbox, raw)
                fill = sampler(bbox)
                subject = _resolve(text, colors, abbrevs, entry, fill)
                if subject is None:
                    continue
                for day in _cell_moments(weeks, "five_day", best_week):
                    events.append(
                        Event(
                            provider="cmuj",
                            title=subject,
                            start=_moment(day, BLOCK_START),
                            end=_moment(day, BLOCK_END),
                            group=label,
                            year=entry.year or "IV",
                            subject=subject,
                            kind="block",
                            source=SourceLocator(
                                url=entry.url,
                                page=0,
                                table="rotation-matrix",
                                row=row_index,
                            ),
                            location="",
                            description=f"Rotation matrix week {best_week}",
                        )
                    )
    return events


def _session_tables(page, entry, weeks, wanted, dean, colors, abbrevs) -> list[Event]:
    del colors
    events: list[Event] = []
    bands: list[tuple[int, int]] = []
    try:
        lines = (page.extract_text() or "").splitlines()
    except Exception:
        lines = []
    for line in lines:
        band = parse_session_band(line)
        if band is not None:
            bands.append(band)
    band_index = 0
    for rows, texts in _iter_grid(page):
        if not texts or len(rows) < 2:
            continue
        header = [(cell or "").strip().lower() for cell in texts[0]]
        days = [weekday_number(cell) for cell in header[1:]]
        if not any(day is not None for day in days):
            continue
        if "gr" not in header[0]:
            continue
        band = bands[band_index] if band_index < len(bands) else None
        band_index += 1
        if band is None:
            continue
        for row_index in range(1, min(len(rows), len(texts))):
            label = ((texts[row_index][0] or "") if texts[row_index] else "").strip()
            if not label or label.lower() in ("grupa", "gr.", "gr"):
                continue
            if label != wanted and label != dean:
                continue
            for col, day_no in enumerate(days):
                if day_no is None or col + 1 >= len(texts[row_index]):
                    continue
                abbrev = " ".join((texts[row_index][col + 1] or "").split())
                if not abbrev:
                    continue
                merged = dict(abbrevs)
                merged.update(entry.subject_codes)
                subject = merged.get(abbrev, abbrev)
                for week in range(band[0], band[1] + 1):
                    for day in _cell_moments(weeks, "five_day", week):
                        if day.weekday() != day_no:
                            continue
                        events.append(
                            Event(
                                provider="cmuj",
                                title=subject,
                                start=_moment(day, SESSION_START),
                                end=_moment(day, SESSION_END),
                                group=label,
                                year=entry.year or "IV",
                                subject=subject,
                                kind="session",
                                source=SourceLocator(
                                    url=entry.url,
                                    page=0,
                                    table="rotation-matrix-session",
                                    row=row_index,
                                ),
                                location="",
                                description=(
                                    f"Afternoon session weeks {band[0]}-{band[1]}"
                                ),
                            )
                        )
    return events


def _lecture_tables(page, entry, weeks, wanted) -> list[Event]:
    events: list[Event] = []
    for rows, texts in _iter_grid(page):
        if not texts or len(rows) < 2:
            continue
        header = [(cell or "").strip().lower() for cell in texts[0]]
        if not header or "dydakt" not in header[0]:
            continue
        week_numbers = [parse_week_header(cell) for cell in header[1:]]
        for row_index in range(1, min(len(rows), len(texts))):
            label = (
                ((texts[row_index][0] or "") if texts[row_index] else "")
                .strip()
                .lower()
            )
            if label not in ("pn", "pon", "poniedziałek"):
                continue
            for col, week in enumerate(week_numbers):
                if week is None or col + 1 >= len(texts[row_index]):
                    continue
                abbrev = " ".join((texts[row_index][col + 1] or "").split())
                if not abbrev:
                    continue
                for day in _cell_moments(weeks, "five_day", week):
                    if day.weekday() != 0:
                        continue
                    events.append(
                        Event(
                            provider="cmuj",
                            title=abbrev,
                            start=_moment(day, LECTURE_START),
                            end=_moment(day, LECTURE_END),
                            group=wanted,
                            year=entry.year or "IV",
                            subject=abbrev,
                            kind="lecture",
                            source=SourceLocator(
                                url=entry.url,
                                page=0,
                                table="rotation-matrix-lecture",
                                row=row_index,
                            ),
                            location="",
                            description=f"E-learning lecture week {week}",
                        )
                    )
    return events
