"""Group matching: exact, bare-dean-number coverage, quoted subgroups."""

import re

SUBGROUP_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")

__all__ = ["covers", "dean_number", "parse_subgroup"]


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
