"""UAFM timetable ingestion."""

from .browser import (
    GROUP_PLAN_URL,
    choose_otp_device,
    fetch_group_grid,
)
from .credentials import Credentials
from .group_grid import GroupGridRow, RawGridRow, events_from_grid, parse_grid_rows
from .mapping import (
    FORM_TOKENS,
    normalize_text,
)

__all__ = [
    "GROUP_PLAN_URL",
    "Credentials",
    "FORM_TOKENS",
    "GroupGridRow",
    "RawGridRow",
    "choose_otp_device",
    "events_from_grid",
    "fetch_group_grid",
    "normalize_text",
    "parse_grid_rows",
]
