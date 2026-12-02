"""Per-format parsers behind kind dispatch."""

from .chirurgia import parse_chirurgia_tables
from .dispatch import parse_source_file, suppress_placeholders
from .interna import parse_interna_tables
from .matrix import parse_matrix_tables
from .neurology import parse_neurology_workbook
from .okulistyka import parse_okulistyka_document, parse_okulistyka_seminaria

__all__ = [
    "parse_chirurgia_tables",
    "parse_interna_tables",
    "parse_matrix_tables",
    "parse_neurology_workbook",
    "parse_okulistyka_document",
    "parse_okulistyka_seminaria",
    "parse_source_file",
    "suppress_placeholders",
]
