"""CMUJ department source catalog and parsers."""

from .catalog import Catalog, CatalogEntry, load_catalog
from .downloading import (
    MissingLocalFileError,
    UnsafePathError,
    fetch,
    quote_url,
)
from .groups import covers, dean_number, parse_subgroup
from .parsers import (
    parse_chirurgia_tables,
    parse_interna_tables,
    parse_matrix_tables,
    parse_neurology_workbook,
    parse_okulistyka_document,
    parse_okulistyka_seminaria,
    parse_source_file,
    suppress_placeholders,
)
from .weeks import TeachingWeeks, UnknownWeekError, load_weeks

__all__ = [
    "Catalog",
    "CatalogEntry",
    "MissingLocalFileError",
    "TeachingWeeks",
    "UnknownWeekError",
    "UnsafePathError",
    "covers",
    "dean_number",
    "fetch",
    "load_catalog",
    "load_weeks",
    "parse_chirurgia_tables",
    "parse_interna_tables",
    "parse_matrix_tables",
    "parse_neurology_workbook",
    "parse_okulistyka_document",
    "parse_okulistyka_seminaria",
    "parse_source_file",
    "parse_subgroup",
    "quote_url",
    "suppress_placeholders",
]
