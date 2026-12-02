"""OAuth token handling and calendar provisioning in `.state/`."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar"
CLIENT_FILENAME = "google_client.json"
TOKEN_FILENAME = "google_token.json"

__all__ = [
    "CALENDAR_SCOPE",
    "CLIENT_FILENAME",
    "TOKEN_FILENAME",
    "ensure_calendar",
    "load_service",
]


def ensure_calendar(service, name: str, time_zone: str, dry_run: bool) -> str | None:
    """Return calendar ID, creating it unless this is a dry run."""

    found = service.find_calendar(name)
    if found is not None:
        return found
    if dry_run:
        logger.info("Would create calendar %s", name)
        return None
    created = service.create_calendar(name, time_zone)
    logger.info("Created calendar %s", name)
    return created


def load_service(state_dir: Path | str = ".state"):
    """Build a live Calendar service with a lazy browser flow on first use."""

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    from .live import LiveCalendarService

    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    client_path = directory / CLIENT_FILENAME
    token_path = directory / TOKEN_FILENAME
    if not client_path.exists():
        raise FileNotFoundError(
            f"Missing OAuth client {client_path}; download it from Google Cloud Console"
        )
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), [CALENDAR_SCOPE])
    if creds is None or not creds.valid:
        if creds is not None and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(client_path), [CALENDAR_SCOPE]
            )
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json())
    resource = build("calendar", "v3", credentials=creds)
    return LiveCalendarService(resource)
