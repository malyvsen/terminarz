"""UAFM timetable ingestion."""

from .browser import (
    GROUP_PLAN_URL,
    choose_otp_device,
    fetch_group_grid,
)
from .credentials import Credentials
from .group_grid import GroupGridRow, RawGridRow, events_from_grid, parse_grid_rows

__all__ = [
    "GROUP_PLAN_URL",
    "Credentials",
    "GroupGridRow",
    "RawGridRow",
    "choose_otp_device",
    "events_from_grid",
    "fetch_group_grid",
    "parse_grid_rows",
]
