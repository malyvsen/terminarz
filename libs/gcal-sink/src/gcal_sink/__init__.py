"""Google Calendar sink with update-in-place sync."""

from .auth import ensure_calendar, load_service
from .mapping import OWNER_MARKER, TIME_ZONE
from .service import CalendarService
from .sync import SyncResult, sync_events

__all__ = [
    "OWNER_MARKER",
    "TIME_ZONE",
    "CalendarService",
    "SyncResult",
    "ensure_calendar",
    "load_service",
    "sync_events",
]
