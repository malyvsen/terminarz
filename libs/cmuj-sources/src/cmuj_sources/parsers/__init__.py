"""Per-format parsers behind kind dispatch."""

from .chirurgia import parse_chirurgia_pdf, parse_chirurgia_tables
from .dispatch import parse_source_file, suppress_placeholders
from .interna import parse_interna_pdf, parse_interna_tables, roman_to_int
from .matrix import (
    extract_matrix_events,
    is_skip_text,
    parse_session_band,
    parse_session_bands,
    parse_week_header,
    repair_vertical_text,
    weekday_number,
)
from .neurology import parse_neurology_workbook
from .okulistyka import parse_okulistyka_document, parse_okulistyka_seminaria

__all__ = [
    "extract_matrix_events",
    "is_skip_text",
    "parse_chirurgia_pdf",
    "parse_chirurgia_tables",
    "parse_interna_pdf",
    "parse_interna_tables",
    "parse_neurology_workbook",
    "parse_okulistyka_document",
    "parse_okulistyka_seminaria",
    "parse_session_band",
    "parse_session_bands",
    "parse_source_file",
    "parse_week_header",
    "repair_vertical_text",
    "roman_to_int",
    "suppress_placeholders",
    "weekday_number",
]
