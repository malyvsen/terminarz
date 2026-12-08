import logging
from datetime import datetime

import pytest
from gcal_sink import sync_events
from gcal_sink.mapping import (
    PRIVATE_STABLE_KEY,
    to_resource,
)
from schedule_types import Event, SourceLocator
from schedule_types.time import WARSAW

WINDOW_START = datetime(2026, 12, 1, 0, 0, tzinfo=WARSAW)
WINDOW_END = datetime(2027, 2, 1, 0, 0, tzinfo=WARSAW)
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=WARSAW)


class FakeCalendarService:
    def __init__(self, page_size: int = 2) -> None:
        self.calendars: dict[str, str] = {}
        self.events: dict[str, list[dict]] = {}
        self.page_size = page_size
        self.creates = 0
        self.inserts = 0
        self.patches = 0
        self.deletes = 0
        self._next_cal = 1
        self._next_ev = 1

    def find_calendar(self, name: str) -> str | None:
        return self.calendars.get(name)

    def create_calendar(self, name: str, time_zone: str) -> str:
        self.creates += 1
        calendar_id = f"cal{self._next_cal}"
        self._next_cal += 1
        self.calendars[name] = calendar_id
        self.events[calendar_id] = []
        return calendar_id

    def _in_window(self, resource: dict, time_min: str, time_max: str) -> bool:
        start = resource.get("start", {}).get("dateTime", "")
        end = resource.get("end", {}).get("dateTime", "")
        return start < time_max and end > time_min

    def list_events(
        self,
        calendar_id: str,
        time_min: str,
        time_max: str,
        page_token: str | None = None,
    ) -> tuple[list[dict], str | None]:
        matching = [
            dict(item)
            for item in self.events.get(calendar_id, [])
            if self._in_window(item, time_min, time_max)
        ]
        start = int(page_token) if page_token else 0
        batch = matching[start : start + self.page_size]
        rest = start + self.page_size
        next_token = str(rest) if rest < len(matching) else None
        return (batch, next_token)

    def insert_event(self, calendar_id: str, body: dict) -> dict:
        self.inserts += 1
        stored = dict(body)
        stored["id"] = f"ev{self._next_ev}"
        self._next_ev += 1
        self.events.setdefault(calendar_id, []).append(stored)
        return dict(stored)

    def patch_event(self, calendar_id: str, event_id: str, body: dict) -> dict:
        self.patches += 1
        for index, item in enumerate(self.events.get(calendar_id, [])):
            if item.get("id") == event_id:
                updated = dict(body)
                updated["id"] = event_id
                self.events[calendar_id][index] = updated
                return dict(updated)
        raise ValueError("unknown event")

    def delete_event(self, calendar_id: str, event_id: str) -> None:
        self.deletes += 1
        kept = [
            item
            for item in self.events.get(calendar_id, [])
            if item.get("id") != event_id
        ]
        self.events[calendar_id] = kept

    def owned_count(self, calendar_name: str) -> int:
        calendar_id = self.calendars[calendar_name]
        return len(self.events[calendar_id])


def make_event(
    title="Neurologia seminar",
    start=datetime(2026, 12, 2, 8, 30, tzinfo=WARSAW),
    end=datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW),
    provider="cmuj",
    **overrides,
) -> Event:
    base = {
        "provider": provider,
        "title": title,
        "start": start,
        "end": end,
        "subject": "Neurologia",
        "kind": "seminar",
        "source": SourceLocator(url="https://example.test/neuro.xlsx"),
        "location": "Room 1",
        "description": "Teacher A",
    }
    base.update(overrides)
    return Event(**base)


def sync(
    service: FakeCalendarService,
    wanted: list[Event],
    provider: str = "cmuj",
    calendar: str = "CMUJ",
    dry_run: bool = False,
    prune: bool = True,
    now: datetime = NOW,
):
    return sync_events(
        service,
        calendar,
        provider,
        wanted,
        WINDOW_START,
        WINDOW_END,
        dry_run=dry_run,
        now=now,
        prune=prune,
    )


def logged(caplog) -> list[str]:
    return [record.getMessage() for record in caplog.records]


@pytest.mark.parametrize(
    "start,end",
    [
        (
            datetime(2027, 3, 1, 8, 30, tzinfo=WARSAW),
            datetime(2027, 3, 1, 10, 0, tzinfo=WARSAW),
        ),
        (
            datetime(2026, 11, 25, 8, 30, tzinfo=WARSAW),
            datetime(2026, 11, 25, 10, 0, tzinfo=WARSAW),
        ),
    ],
    ids=["after-window", "before-window"],
)
def test_outside_window_event_syncs_once(start, end):
    service = FakeCalendarService()
    wanted = [make_event(start=start, end=end)]
    first = sync(service, wanted)
    assert (first.inserted, first.updated, first.deleted) == (1, 0, 0)
    assert service.owned_count("CMUJ") == 1
    second = sync(service, wanted)
    assert (second.inserted, second.updated, second.deleted) == (0, 0, 0)
    assert service.owned_count("CMUJ") == 1


def test_stale_out_of_window_event_is_pruned():
    service = FakeCalendarService()
    stale = make_event(
        start=datetime(2027, 3, 1, 8, 30, tzinfo=WARSAW),
        end=datetime(2027, 3, 1, 10, 0, tzinfo=WARSAW),
    )
    sync(service, [stale])
    assert service.owned_count("CMUJ") == 1
    replacement = make_event(
        title="Replacement",
        subject="Chirurgia",
        start=datetime(2027, 3, 1, 10, 15, tzinfo=WARSAW),
        end=datetime(2027, 3, 1, 11, 45, tzinfo=WARSAW),
    )
    result = sync(service, [replacement])
    assert (result.inserted, result.updated, result.deleted) == (1, 0, 1)
    assert service.owned_count("CMUJ") == 1


def test_duplicate_stable_ids_collapse_to_single_copy():
    service = FakeCalendarService()
    wanted = [make_event()]
    sync(service, wanted)
    calendar_id = service.calendars["CMUJ"]
    service.insert_event(calendar_id, to_resource(wanted[0]))
    assert service.owned_count("CMUJ") == 2
    result = sync(service, wanted)
    assert (result.inserted, result.updated, result.deleted) == (0, 0, 1)
    assert service.owned_count("CMUJ") == 1
    again = sync(service, wanted)
    assert (again.inserted, again.updated, again.deleted) == (0, 0, 0)
    assert service.owned_count("CMUJ") == 1


def test_wanted_duplicates_insert_once():
    service = FakeCalendarService()
    first = make_event(location="Room 1")
    second = make_event(location="Room 2")
    result = sync(service, [first, second])
    assert (result.inserted, result.updated, result.deleted) == (1, 0, 0)
    assert service.owned_count("CMUJ") == 1


def test_past_duplicates_are_untouched():
    service = FakeCalendarService()
    past = make_event()
    sync(service, [past])
    calendar_id = service.calendars["CMUJ"]
    service.insert_event(calendar_id, to_resource(past))
    assert service.owned_count("CMUJ") == 2
    late = datetime(2026, 12, 3, 12, 0, tzinfo=WARSAW)
    result = sync(service, [], now=late)
    assert result.deleted == 0
    assert service.owned_count("CMUJ") == 2


def test_other_provider_duplicates_are_untouched():
    service = FakeCalendarService()
    calendar_id = service.create_calendar("CMUJ", "Europe/Warsaw")
    other = make_event(provider="uafm")
    service.insert_event(calendar_id, to_resource(other))
    service.insert_event(calendar_id, to_resource(other))
    assert service.owned_count("CMUJ") == 2
    result = sync(service, [], provider="cmuj", calendar="CMUJ")
    assert result.deleted == 0
    assert service.owned_count("CMUJ") == 2


def test_duplicate_copies_survive_without_prune():
    service = FakeCalendarService()
    wanted = [make_event()]
    sync(service, wanted)
    calendar_id = service.calendars["CMUJ"]
    service.insert_event(calendar_id, to_resource(wanted[0]))
    assert service.owned_count("CMUJ") == 2
    result = sync(service, wanted, prune=False)
    assert result.deleted == 0
    assert service.owned_count("CMUJ") == 2


def test_insert_then_unchanged():
    service = FakeCalendarService()
    wanted = [make_event(), make_event(title="Second", subject="Chirurgia")]
    first = sync(service, wanted)
    assert (first.inserted, first.updated, first.deleted) == (2, 0, 0)
    second = sync(service, wanted)
    assert (second.inserted, second.updated, second.deleted) == (0, 0, 0)


def test_room_change_patches():
    service = FakeCalendarService()
    sync(service, [make_event()])
    changed = make_event(location="Room 2")
    result = sync(service, [changed])
    assert (result.inserted, result.updated, result.deleted) == (0, 1, 0)
    again = sync(service, [changed])
    assert (again.inserted, again.updated, again.deleted) == (0, 0, 0)


def test_time_move_is_delete_plus_insert():
    service = FakeCalendarService()
    sync(service, [make_event()])
    moved = make_event(
        start=datetime(2026, 12, 2, 10, 15, tzinfo=WARSAW),
        end=datetime(2026, 12, 2, 11, 45, tzinfo=WARSAW),
    )
    result = sync(service, [moved])
    assert (result.inserted, result.updated, result.deleted) == (1, 0, 1)
    assert service.owned_count("CMUJ") == 1
    again = sync(service, [moved])
    assert (again.inserted, again.updated, again.deleted) == (0, 0, 0)


def test_reupload_identity_migrates_without_duplication():
    service = FakeCalendarService()
    wanted = make_event()
    calendar_id = service.create_calendar("CMUJ", "Europe/Warsaw")
    legacy = to_resource(wanted)
    legacy["extendedProperties"]["private"][PRIVATE_STABLE_KEY] = "legacy-123"
    service.insert_event(calendar_id, legacy)
    service.inserts = 0
    service.patches = 0
    result = sync(service, [wanted])
    assert (result.inserted, result.updated, result.deleted) == (0, 1, 0)
    assert service.owned_count("CMUJ") == 1
    again = sync(service, [wanted])
    assert (again.inserted, again.updated, again.deleted) == (0, 0, 0)


def test_upsert_never_deletes_without_prune():
    service = FakeCalendarService()
    both = [make_event(), make_event(title="Second", subject="Chirurgia")]
    sync(service, both)
    result = sync(service, [both[0]], prune=False)
    assert result.deleted == 0
    assert service.owned_count("CMUJ") == 2
    pruned = sync(service, [both[0]], prune=True)
    assert pruned.deleted == 1


def test_profile_scoping():
    service = FakeCalendarService()
    sync(
        service,
        [make_event(provider="uafm")],
        provider="uafm",
        calendar="UAFM",
    )
    result = sync(
        service, [make_event(provider="cmuj")], provider="cmuj", calendar="CMUJ"
    )
    assert (result.inserted, result.updated, result.deleted) == (1, 0, 0)
    assert service.owned_count("UAFM") == 1
    second = sync(service, [], provider="cmuj", calendar="CMUJ")
    assert second.deleted == 1
    assert service.owned_count("UAFM") == 1


def test_user_event_immunity():
    service = FakeCalendarService()
    calendar_id = service.create_calendar("CMUJ", "Europe/Warsaw")
    service.insert_event(
        calendar_id,
        {
            "summary": "User lunch",
            "start": {
                "dateTime": datetime(2026, 12, 2, 8, 30, tzinfo=WARSAW).isoformat()
            },
            "end": {
                "dateTime": datetime(2026, 12, 2, 9, 30, tzinfo=WARSAW).isoformat()
            },
        },
    )
    service.inserts = 0
    result = sync(service, [make_event()])
    assert result.inserted == 1
    assert service.owned_count("CMUJ") == 2
    pruned = sync(service, [])
    assert pruned.deleted == 1
    assert service.owned_count("CMUJ") == 1


def test_ended_events_are_never_pruned():
    service = FakeCalendarService()
    past = make_event(
        start=datetime(2026, 12, 2, 8, 30, tzinfo=WARSAW),
        end=datetime(2026, 12, 2, 10, 0, tzinfo=WARSAW),
    )
    sync(service, [past])
    late = datetime(2026, 12, 3, 12, 0, tzinfo=WARSAW)
    result = sync(service, [], now=late)
    assert result.deleted == 0
    assert service.owned_count("CMUJ") == 1


def test_dry_run_performs_no_writes():
    service = FakeCalendarService()
    wanted = [make_event()]
    preview = sync(service, wanted, dry_run=True)
    assert (preview.inserted, preview.updated, preview.deleted) == (1, 0, 0)
    assert service.creates == 0
    assert (service.inserts, service.patches, service.deletes) == (0, 0, 0)

    sync(service, wanted)
    before = (service.inserts, service.patches, service.deletes)
    changed = make_event(location="Room 2")
    preview_change = sync(service, [changed], dry_run=True)
    assert (
        preview_change.inserted,
        preview_change.updated,
        preview_change.deleted,
    ) == (
        0,
        1,
        0,
    )
    assert (service.inserts, service.patches, service.deletes) == before


def test_dry_run_insert_logs_would_insert(caplog):
    service = FakeCalendarService()
    service.create_calendar("CMUJ", "Europe/Warsaw")
    service.creates = service.inserts = service.patches = service.deletes = 0
    event = make_event()
    with caplog.at_level(logging.INFO):
        caplog.clear()
        result = sync(service, [event], dry_run=True)
    assert (result.inserted, result.updated, result.deleted) == (1, 0, 0)
    assert (service.inserts, service.patches, service.deletes) == (0, 0, 0)
    messages = logged(caplog)
    assert all(
        "+01:00" not in message and "+02:00" not in message for message in messages
    )
    assert any(
        "Would insert on" in message
        and event.title in message
        and "2026-12-02 08:30" in message
        for message in messages
    )
    assert not any(message.startswith("Insert ") for message in messages)


def test_dry_run_patch_logs_would_patch(caplog):
    service = FakeCalendarService()
    sync(service, [make_event()])
    before = (service.inserts, service.patches, service.deletes)
    changed = make_event(location="Room 2")
    with caplog.at_level(logging.INFO):
        caplog.clear()
        result = sync(service, [changed], dry_run=True)
    assert (result.inserted, result.updated, result.deleted) == (0, 1, 0)
    assert (service.inserts, service.patches, service.deletes) == before
    messages = logged(caplog)
    assert all(
        "+01:00" not in message and "+02:00" not in message for message in messages
    )
    assert any(
        "Would patch on" in message
        and changed.title in message
        and "2026-12-02 08:30" in message
        for message in messages
    )


def test_dry_run_delete_logs_would_delete(caplog):
    service = FakeCalendarService()
    event = make_event()
    sync(service, [event])
    deletes_before = service.deletes
    with caplog.at_level(logging.INFO):
        caplog.clear()
        result = sync(service, [], dry_run=True)
    assert (result.inserted, result.updated, result.deleted) == (0, 0, 1)
    assert service.deletes == deletes_before
    messages = logged(caplog)
    assert all(
        "+01:00" not in message and "+02:00" not in message for message in messages
    )
    assert any(
        "Would delete on" in message
        and event.title in message
        and "2026-12-02 08:30" in message
        for message in messages
    )


def test_real_run_logs_human_readable_events(caplog):
    service = FakeCalendarService()
    event = make_event()
    with caplog.at_level(logging.INFO):
        sync(service, [event])
    messages = logged(caplog)
    assert all(
        "+01:00" not in message and "+02:00" not in message for message in messages
    )
    assert any(
        "Inserted on" in message
        and event.title in message
        and "2026-12-02 08:30" in message
        for message in messages
    )

    changed = make_event(location="Room 2")
    with caplog.at_level(logging.INFO):
        caplog.clear()
        sync(service, [changed])
    messages = logged(caplog)
    assert all(
        "+01:00" not in message and "+02:00" not in message for message in messages
    )
    assert any(
        "Patched on" in message
        and changed.title in message
        and "2026-12-02 08:30" in message
        for message in messages
    )

    with caplog.at_level(logging.INFO):
        caplog.clear()
        sync(service, [])
    messages = logged(caplog)
    assert all(
        "+01:00" not in message and "+02:00" not in message for message in messages
    )
    assert any(
        "Deleted on" in message
        and event.title in message
        and "2026-12-02 08:30" in message
        for message in messages
    )
