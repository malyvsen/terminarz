"""CMUJ department source catalog and parsers."""

from .catalog import CATALOG, Catalog, CatalogEntry, Kind, get_catalog, load_catalog
from .downloading import (
    MissingLocalFileError,
    UnsafePathError,
    fetch,
    quote_url,
)
from .groups import covers, dean_number, parse_subgroup
from .parsers import (
    extract_matrix_events,
    is_skip_text,
    parse_chirurgia_pdf,
    parse_chirurgia_tables,
    parse_interna_pdf,
    parse_interna_tables,
    parse_neurology_workbook,
    parse_okulistyka_document,
    parse_okulistyka_seminaria,
    parse_session_band,
    parse_source_file,
    parse_week_header,
    repair_vertical_text,
    roman_to_int,
    suppress_placeholders,
    weekday_number,
)
from .weeks import TeachingWeeks, UnknownWeekError, load_weeks

__all__ = [
    "CATALOG",
    "Catalog",
    "CatalogEntry",
    "MissingLocalFileError",
    "TeachingWeeks",
    "UnknownWeekError",
    "UnsafePathError",
    "covers",
    "dean_number",
    "extract_matrix_events",
    "fetch",
    "get_catalog",
    "is_skip_text",
    "Kind",
    "load_catalog",
    "load_weeks",
    "parse_chirurgia_pdf",
    "parse_chirurgia_tables",
    "parse_interna_pdf",
    "parse_interna_tables",
    "parse_neurology_workbook",
    "parse_okulistyka_document",
    "parse_okulistyka_seminaria",
    "parse_session_band",
    "parse_source_file",
    "parse_subgroup",
    "parse_week_header",
    "quote_url",
    "repair_vertical_text",
    "roman_to_int",
    "suppress_placeholders",
    "weekday_number",
]
