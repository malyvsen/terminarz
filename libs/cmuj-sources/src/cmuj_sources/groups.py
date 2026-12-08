"""Group matching: exact, bare-dean-number coverage, quoted subgroups."""

import re

SUBGROUP_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")

__all__ = [
    "SUB_LETTERS",
    "covers",
    "dean_number",
    "exercise_letter",
    "neurology_code",
    "parse_subgroup",
]

SUB_LETTERS = {"1": "A", "2": "B", "3": "C"}


def dean_number(group: str) -> str:
    match = re.match(r"^(\d+)", str(group).strip())
    return match.group(1) if match else str(group).strip()


def covers(entry_groups: tuple[str, ...] | list[str], student_group: str) -> bool:
    if not entry_groups:
        return True
    wanted = str(student_group).strip()
    normalized = [str(item).strip() for item in entry_groups]
    if wanted in normalized:
        return True
    return dean_number(wanted) in normalized


def parse_subgroup(subgroup: str | None) -> tuple[str, str, str | None]:
    """Parse quoted `N.N` or `N.N.N` subgroups into (dean, exercise, unit)."""

    if subgroup is None:
        raise ValueError("Subgroup is required for this source")
    text = str(subgroup).strip()
    match = SUBGROUP_RE.match(text)
    if not match:
        raise ValueError(f"Invalid subgroup {subgroup!r}; use N.N or N.N.N")
    return (match.group(1), match.group(2), match.group(3))


def exercise_letter(subgroup: str | None) -> str | None:
    """Map canonical `N.M[.K]` to its okulistyka/neurology letter via `M`."""

    if not subgroup:
        return None
    _, exercise, _ = parse_subgroup(subgroup)
    return SUB_LETTERS.get(exercise, exercise)


def neurology_code(dean_group: str, subgroup: str | None) -> str:
    """Combine bare dean `N` with the exercise letter from `N.M[.K]`."""

    letter = exercise_letter(subgroup)
    if letter is None:
        raise ValueError("Subgroup is required for this source")
    return f"{dean_number(dean_group)}{letter}"
