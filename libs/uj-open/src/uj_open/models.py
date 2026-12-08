"""Raw UJ calendar records before Event mapping."""

from dataclasses import dataclass
from datetime import date as Date
from datetime import time as Time

__all__ = ["RawEvent"]


@dataclass(frozen=True)
class RawEvent:
    article_id: str
    url: str
    title: str
    date_start: Date
    date_end: Date
    start_clock: Time | None
    end_clock: Time | None
    venue: str = ""
    organizer: str = ""
    contact: str = ""
    website: str = ""
    description: str = ""
