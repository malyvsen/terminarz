"""Kind dispatch with not-yet-ended post-filter and placeholder suppression."""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from schedule_types import Event, ensure_aware

from ..catalog import CatalogEntry
from ..weeks import TeachingWeeks
from .chirurgia import parse_chirurgia_tables
from .interna import parse_interna_tables
from .matrix import extract_matrix_events
from .neurology import parse_neurology_workbook
from .okulistyka import parse_okulistyka_document, parse_okulistyka_seminaria

logger = logging.getLogger(__name__)

__all__ = ["parse_source_file", "suppress_placeholders"]


def suppress_placeholders(
    placeholders: list[Event], details: list[Event]
) -> list[Event]:
    kept: list[Event] = []
    for placeholder in placeholders:
        overlapped = any(
            detail.start < placeholder.end
            and placeholder.start < detail.end
            and detail.group == placeholder.group
            for detail in details
        )
        if not overlapped:
            kept.append(placeholder)
    return kept


def parse_source_file(
    path: str,
    entry: CatalogEntry,
    weeks: TeachingWeeks,
    student_year: str,
    student_group: str,
    subgroup: str | None,
    now: datetime,
    file_legend: dict[str, str] | None = None,
    tables: Sequence[Sequence[Sequence[str | None]]]
    | list[dict[str, Any]]
    | None = None,
) -> list[Event]:
    ensure_aware(now)
    if entry.kind == "rotation-matrix":
        _ = tables
        _ = file_legend
        events = extract_matrix_events(path, entry, weeks, student_group)
    elif entry.kind == "neurology-rozpis":
        events = parse_neurology_workbook(path, entry, student_group)
    elif entry.kind == "interna":
        if tables is None:
            from .interna import parse_interna_pdf

            records = parse_interna_pdf(path, entry, weeks)
        else:
            records = cast(list[dict[str, Any]], tables)
        events = parse_interna_tables(records, entry, student_group, subgroup)
    elif entry.kind == "chirurgia":
        if tables is None:
            from .chirurgia import parse_chirurgia_pdf

            records = parse_chirurgia_pdf(path, entry)
        else:
            records = cast(list[dict[str, Any]], tables)
        events = parse_chirurgia_tables(records, entry, student_group)
    elif entry.kind == "okulistyka":
        events = parse_okulistyka_document(path, entry, student_group, subgroup)
    elif entry.kind == "okulistyka-seminaria":
        events = parse_okulistyka_seminaria(path, entry, student_group)
    else:
        raise ValueError(f"Kind {entry.kind} never parses into events")
    upcoming = [event for event in events if event.end > now]
    logger.info(
        "Parsed %d events from %s (%d upcoming)", len(events), entry.key, len(upcoming)
    )
    _ = student_year
    return upcoming
