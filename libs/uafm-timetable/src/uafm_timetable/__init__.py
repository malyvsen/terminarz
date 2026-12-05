"""UAFM personal timetable ingestion."""

from .browser import fetch_timetable_pdf
from .credentials import Credentials
from .mapping import rows_to_events
from .tables import UafmRow, parse_pdf_tables, parse_tables
from .texts import canonicalize_room, clean_subject

__all__ = [
    "Credentials",
    "UafmRow",
    "canonicalize_room",
    "clean_subject",
    "fetch_timetable_pdf",
    "parse_pdf_tables",
    "parse_tables",
    "rows_to_events",
]
