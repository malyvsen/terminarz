"""Per-provider manual corrections applied after collection, before sync."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date as Date
from datetime import datetime
from datetime import time as Time

from .models import Event, SourceLocator
from .time import WARSAW, to_warsaw

logger = logging.getLogger(__name__)

OVERRIDE_SOURCE_URL = "manual:override"
DEFAULT_OVERRIDE_KIND = "override"

__all__ = [
    "DEFAULT_OVERRIDE_KIND",
    "OVERRIDE_SOURCE_URL",
    "AddRule",
    "AdjustRule",
    "AdjustSet",
    "DropRule",
    "EventMatcher",
    "OverrideRule",
    "apply_overrides",
    "matches",
]


@dataclass(frozen=True)
class EventMatcher:
    subject: str | None = None
    title: str | None = None
    kind: str | None = None
    date: Date | None = None
    from_date: Date | None = None
    to_date: Date | None = None
    weekday: int | None = None
    start: Time | None = None

    def __post_init__(self) -> None:
        if all(
            value is None
            for value in (
                self.subject,
                self.title,
                self.kind,
                self.date,
                self.from_date,
                self.to_date,
                self.weekday,
                self.start,
            )
        ):
            raise ValueError("override match needs at least one selector")
        if self.weekday is not None and not 0 <= self.weekday <= 6:
            raise ValueError(f"weekday must be 0 (mon)..6 (sun), got {self.weekday!r}")
        if (
            self.from_date is not None
            and self.to_date is not None
            and self.to_date < self.from_date
        ):
            raise ValueError("override match `to` must not precede `from`")


def _contains(haystack: str, needle: str) -> bool:
    return needle.strip().casefold() in haystack.strip().casefold()


def matches(event: Event, matcher: EventMatcher) -> bool:
    day = to_warsaw(event.start).date()
    if matcher.subject is not None and not _contains(event.subject, matcher.subject):
        return False
    if matcher.title is not None and not _contains(event.title, matcher.title):
        return False
    if matcher.kind is not None and event.kind != matcher.kind:
        return False
    if matcher.date is not None and day != matcher.date:
        return False
    if matcher.from_date is not None and day < matcher.from_date:
        return False
    if matcher.to_date is not None and day > matcher.to_date:
        return False
    if matcher.weekday is not None and day.weekday() != matcher.weekday:
        return False
    if matcher.start is not None:
        wall_start = to_warsaw(event.start).time()
        if wall_start.tzinfo is not None:
            wall_start = wall_start.replace(tzinfo=None)
        if wall_start != _naive_clock(matcher.start):
            return False
    return True


@dataclass(frozen=True)
class AddRule:
    date: Date
    start: Time
    end: Time
    subject: str
    title: str
    kind: str
    location: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        for field_name in ("subject", "title", "kind"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"add.{field_name} must be a non-empty string")
        if self.end <= self.start:
            raise ValueError("add.end must be strictly after add.start")


@dataclass(frozen=True)
class AdjustSet:
    date: Date | None = None
    start: Time | None = None
    end: Time | None = None
    subject: str | None = None
    title: str | None = None
    kind: str | None = None
    location: str | None = None
    description: str | None = None

    def __post_init__(self) -> None:
        for field_name in ("subject", "title", "kind"):
            value = getattr(self, field_name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"set.{field_name} must be a non-empty string")
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError("set.end must be strictly after set.start")

    def is_empty(self) -> bool:
        return all(
            value is None
            for value in (
                self.date,
                self.start,
                self.end,
                self.subject,
                self.title,
                self.kind,
                self.location,
                self.description,
            )
        )


@dataclass(frozen=True)
class AdjustRule:
    match: EventMatcher
    set: AdjustSet

    def __post_init__(self) -> None:
        if self.set.is_empty():
            raise ValueError("adjust rule needs at least one `set` field")


@dataclass(frozen=True)
class DropRule:
    match: EventMatcher


OverrideRule = AddRule | AdjustRule | DropRule


def _naive_clock(value: Time) -> Time:
    return value.replace(tzinfo=None) if value.tzinfo is not None else value


def _adjusted(event: Event, update: AdjustSet) -> Event:
    warsaw_start = to_warsaw(event.start)
    warsaw_end = to_warsaw(event.end)
    target_day = update.date if update.date is not None else warsaw_start.date()
    start_clock = (
        _naive_clock(update.start) if update.start is not None else warsaw_start.time()
    )
    end_clock = (
        _naive_clock(update.end) if update.end is not None else warsaw_end.time()
    )
    new_start = datetime.combine(target_day, start_clock, tzinfo=WARSAW)
    new_end = datetime.combine(target_day, end_clock, tzinfo=WARSAW)
    if new_end <= new_start:
        raise ValueError("adjusted end must be strictly after adjusted start")
    changes = {"start": new_start, "end": new_end}
    for field_name in (
        "subject",
        "title",
        "kind",
        "location",
        "description",
    ):
        value = getattr(update, field_name)
        if value is not None:
            changes[field_name] = value
    return replace(event, **changes)


def apply_overrides(
    events: Sequence[Event], rules: Sequence[OverrideRule], provider: str
) -> list[Event]:
    """Apply per-provider rules in order; later rules see earlier results."""

    result = list(events)
    for rule in rules:
        if isinstance(rule, AddRule):
            added = Event(
                provider=provider,
                title=rule.title,
                start=datetime.combine(
                    rule.date, _naive_clock(rule.start), tzinfo=WARSAW
                ),
                end=datetime.combine(rule.date, _naive_clock(rule.end), tzinfo=WARSAW),
                subject=rule.subject,
                kind=rule.kind,
                source=SourceLocator(url=OVERRIDE_SOURCE_URL),
                location=rule.location,
                description=rule.description,
            )
            result.append(added)
            logger.info(
                "%s: override add %s on %s %s-%s",
                provider,
                added.subject,
                to_warsaw(added.start).date().isoformat(),
                _naive_clock(rule.start).strftime("%H:%M"),
                _naive_clock(rule.end).strftime("%H:%M"),
            )
        elif isinstance(rule, AdjustRule):
            for index, event in enumerate(result):
                if event.provider != provider or not matches(event, rule.match):
                    continue
                updated = _adjusted(event, rule.set)
                result[index] = updated
                logger.info(
                    "%s: override adjust %s on %s",
                    provider,
                    updated.subject,
                    to_warsaw(updated.start).date().isoformat(),
                )
        elif isinstance(rule, DropRule):
            kept: list[Event] = []
            for event in result:
                if event.provider == provider and matches(event, rule.match):
                    logger.info(
                        "%s: override drop %s on %s",
                        provider,
                        event.subject,
                        to_warsaw(event.start).date().isoformat(),
                    )
                    continue
                kept.append(event)
            result = kept
        else:
            raise ValueError(f"unknown override rule {rule!r}")
    return result
