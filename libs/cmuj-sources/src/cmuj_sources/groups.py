"""Canonical dean/subgroup model: dean `N` identity, `N.M[.K]` subgroups."""

import re

SUBGROUP_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")

__all__ = [
    "SUB_LETTERS",
    "covers",
    "exercise_letter",
    "neurology_code",
    "parse_subgroup",
]

SUB_LETTERS = {"1": "A", "2": "B", "3": "C"}


def covers(entry_groups: tuple[str, ...] | list[str], dean_group: str) -> bool:
    if not entry_groups:
        return True
    wanted = dean_group.strip()
    return wanted in [str(item).strip() for item in entry_groups]


def parse_subgroup(subgroup: str) -> tuple[str, str, str | None]:
    """Split canonical `N.M[.K]` into (dean, exercise, unit)."""

    text = subgroup.strip()
    match = SUBGROUP_RE.match(text)
    if not match:
        raise ValueError(f"Invalid subgroup {subgroup!r}; use N.M or N.M.K")
    return (match.group(1), match.group(2), match.group(3))


def exercise_letter(subgroup: str) -> str:
    """Map canonical `N.M[.K]` to its okulistyka/neurology letter via `M`."""

    _, exercise, _ = parse_subgroup(subgroup)
    return SUB_LETTERS.get(exercise, exercise)


def neurology_code(dean_group: str, subgroup: str) -> str:
    """Combine bare dean `N` with the exercise letter from `N.M[.K]`."""

    return f"{dean_group.strip()}{exercise_letter(subgroup)}"
