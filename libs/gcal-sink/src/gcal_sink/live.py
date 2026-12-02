"""Live Google API implementation of the calendar seam."""

from .service import CalendarService

__all__ = ["LiveCalendarService"]


class LiveCalendarService(CalendarService):
    def __init__(self, resource) -> None:
        self._resource = resource

    def find_calendar(self, name: str) -> str | None:
        page_token: str | None = None
        while True:
            response = (
                self._resource.calendarList()
                .list(pageToken=page_token, showHidden=True)
                .execute()
            )
            for entry in response.get("items", []):
                if entry.get("summary") == name:
                    calendar_id = entry.get("id")
                    if isinstance(calendar_id, str):
                        return calendar_id
            page_token = response.get("nextPageToken")
            if not page_token:
                return None

    def create_calendar(self, name: str, time_zone: str) -> str:
        created = (
            self._resource.calendars()
            .insert(body={"summary": name, "timeZone": time_zone})
            .execute()
        )
        calendar_id = created.get("id")
        if not isinstance(calendar_id, str):
            raise ValueError("Calendar creation returned no ID")
        return calendar_id

    def list_events(
        self,
        calendar_id: str,
        time_min: str,
        time_max: str,
        page_token: str | None = None,
    ) -> tuple[list[dict], str | None]:
        response = (
            self._resource.events()
            .list(
                calendarId=calendar_id,
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
                orderBy="startTime",
                maxResults=250,
                pageToken=page_token,
            )
            .execute()
        )
        items = response.get("items", [])
        return (items, response.get("nextPageToken"))

    def insert_event(self, calendar_id: str, body: dict) -> dict:
        return (
            self._resource.events().insert(calendarId=calendar_id, body=body).execute()
        )

    def patch_event(self, calendar_id: str, event_id: str, body: dict) -> dict:
        return (
            self._resource.events()
            .patch(calendarId=calendar_id, eventId=event_id, body=body)
            .execute()
        )

    def delete_event(self, calendar_id: str, event_id: str) -> None:
        self._resource.events().delete(
            calendarId=calendar_id, eventId=event_id
        ).execute()
