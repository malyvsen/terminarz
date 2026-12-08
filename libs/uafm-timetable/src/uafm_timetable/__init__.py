"""UAFM personal timetable ingestion."""

from .browser import choose_otp_device, fetch_timetable_ical
from .credentials import Credentials
from .download import download_export
from .mapping import rows_to_events
from .tables import UafmRow, parse_pdf_tables, parse_tables
from .texts import canonicalize_room, clean_subject

__all__ = [
    "Credentials",
    "UafmRow",
    "canonicalize_room",
    "choose_otp_device",
    "clean_subject",
    "download_export",
    "fetch_timetable_ical",
    "parse_pdf_tables",
    "parse_tables",
    "rows_to_events",
]
