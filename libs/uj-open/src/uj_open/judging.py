"""Judge seam: deterministic code defaults to unknown/non-recurring.

The local-LLM judge (added next) plugs in through the `Judge` protocol;
until then every raw record maps as a single non-recurring occurrence.
"""

from collections.abc import Callable
from dataclasses import dataclass

from .models import RawEvent

__all__ = ["Judge", "Judgment", "default_judge"]


@dataclass(frozen=True)
class Judgment:
    recurring: bool = False


Judge = Callable[[RawEvent], Judgment]


def default_judge(raw: RawEvent) -> Judgment:
    _ = raw
    return Judgment()
