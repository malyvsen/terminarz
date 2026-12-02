"""Mapping between canonical events and Google Calendar resources."""

from schedule_types import Event, content_hash, stable_id

OWNER_MARKER = "terminarz-v1"
TIME_ZONE = "Europe/Warsaw"

PRIVATE_OWNER_KEY = "terminarz_owner"
PRIVATE_PROVIDER_KEY = "terminarz_provider"
PRIVATE_STABLE_KEY = "terminarz_stable_id"
PRIVATE_HASH_KEY = "terminarz_content_hash"

__all__ = [
    "OWNER_MARKER",
    "PRIVATE_HASH_KEY",
    "PRIVATE_OWNER_KEY",
    "PRIVATE_PROVIDER_KEY",
    "PRIVATE_STABLE_KEY",
    "TIME_ZONE",
    "is_owned",
    "owned_provider",
    "owned_stable_id",
    "to_resource",
]


def to_resource(event: Event) -> dict:
    return {
        "summary": event.title,
        "location": event.location,
        "description": event.description,
        "start": {"dateTime": event.start.isoformat(), "timeZone": TIME_ZONE},
        "end": {"dateTime": event.end.isoformat(), "timeZone": TIME_ZONE},
        "extendedProperties": {
            "private": {
                PRIVATE_OWNER_KEY: OWNER_MARKER,
                PRIVATE_PROVIDER_KEY: event.provider,
                PRIVATE_STABLE_KEY: stable_id(event),
                PRIVATE_HASH_KEY: content_hash(event),
            }
        },
    }


def _private(resource: dict) -> dict:
    return resource.get("extendedProperties", {}).get("private", {})


def is_owned(resource: dict) -> bool:
    return _private(resource).get(PRIVATE_OWNER_KEY) == OWNER_MARKER


def owned_provider(resource: dict) -> str | None:
    provider = _private(resource).get(PRIVATE_PROVIDER_KEY)
    return provider if isinstance(provider, str) else None


def owned_stable_id(resource: dict) -> str | None:
    stable = _private(resource).get(PRIVATE_STABLE_KEY)
    return stable if isinstance(stable, str) else None
