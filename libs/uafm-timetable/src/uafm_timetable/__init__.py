"""UAFM personal timetable ingestion."""

from .browser import (
    GROUP_PLAN_URL,
    choose_otp_device,
    fetch_group_grid,
    fetch_timetable_ical,
)
from .credentials import Credentials
from .download import download_export
from .group_grid import (
    GroupGridRow,
    RawGridRow,
    events_from_grid,
    merge_personal_and_group,
    parse_grid_rows,
)
from .ics import IcalEvent, parse_ical
from .mapping import FORM_TOKENS, events_from_ical, normalize_text

__all__ = [
    "GROUP_PLAN_URL",
    "Credentials",
    "FORM_TOKENS",
    "GroupGridRow",
    "IcalEvent",
    "RawGridRow",
    "choose_otp_device",
    "download_export",
    "events_from_grid",
    "events_from_ical",
    "fetch_group_grid",
    "fetch_timetable_ical",
    "merge_personal_and_group",
    "normalize_text",
    "parse_grid_rows",
    "parse_ical",
]
