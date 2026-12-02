"""UAFM personal timetable ingestion."""

from .browser import fetch_timetable_pdf
from .credentials import load_credentials
from .mapping import rows_to_events
from .tables import UafmRow, parse_pdf_tables, parse_tables
from .texts import canonicalize_room, clean_subject

__all__ = [
    "UafmRow",
    "canonicalize_room",
    "clean_subject",
    "fetch_timetable_pdf",
    "load_credentials",
    "parse_pdf_tables",
    "parse_tables",
    "rows_to_events",
]
