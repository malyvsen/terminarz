"""UAFM personal timetable ingestion."""

from .browser import choose_otp_device, fetch_timetable_ical
from .credentials import Credentials
from .download import download_export
from .ics import FORM_TOKENS, IcalEvent, normalize_text, parse_ical
from .mapping import events_from_ical

__all__ = [
    "Credentials",
    "FORM_TOKENS",
    "IcalEvent",
    "choose_otp_device",
    "download_export",
    "events_from_ical",
    "fetch_timetable_ical",
    "normalize_text",
    "parse_ical",
]
