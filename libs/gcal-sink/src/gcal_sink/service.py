"""Narrow seam for Google Calendar access; tests use a fake."""

from typing import Protocol

__all__ = ["CalendarService"]


class CalendarService(Protocol):
    def find_calendar(self, name: str) -> str | None: ...
    def create_calendar(self, name: str, time_zone: str) -> str: ...
    def list_events(
        self,
        calendar_id: str,
        time_min: str,
        time_max: str,
        page_token: str | None = None,
    ) -> tuple[list[dict], str | None]: ...
    def insert_event(self, calendar_id: str, body: dict) -> dict: ...
    def patch_event(self, calendar_id: str, event_id: str, body: dict) -> dict: ...
    def delete_event(self, calendar_id: str, event_id: str) -> None: ...
