"""Pinned CMUJ source catalog with loud validation."""

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KINDS = frozenset(
    {
        "master-index",
        "rotation-matrix",
        "neurology-rozpis",
        "interna",
        "chirurgia",
        "okulistyka",
        "okulistyka-seminaria",
        "kalendarz",
    }
)
ACADEMIC_YEAR_RE = re.compile(r"^\d{4}/\d{4}$")

__all__ = ["Catalog", "CatalogEntry", "DEFAULT_CATALOG_PATH", "load_catalog"]

DEFAULT_CATALOG_PATH = Path(__file__).parent / "catalog.yml"


@dataclass(frozen=True)
class CatalogEntry:
    key: str
    url: str
    kind: str
    academic_year: str
    groups: tuple[str, ...] = ()
    year: str | None = None
    subject: str | None = None
    current: bool = False
    teaching_system: str | None = None
    subject_codes: dict[str, str] = field(default_factory=dict)
    note: str = ""


@dataclass(frozen=True)
class Catalog:
    entries: tuple[CatalogEntry, ...]

    def by_key(self, key: str) -> CatalogEntry:
        for entry in self.entries:
            if entry.key == key:
                return entry
        raise KeyError(f"Unknown catalog key: {key}")

    def current_for_group(self, year: str, group: str) -> list[CatalogEntry]:
        group_text = str(group)
        matching = []
        for entry in self.entries:
            if not entry.current or entry.kind in ("master-index", "kalendarz"):
                continue
            if entry.year is not None and entry.year != year:
                continue
            if entry.groups and group_text not in entry.groups:
                continue
            matching.append(entry)
        return matching


def _as_groups(raw) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"groups must be a list, got {raw!r}")
    normalized = [str(item) for item in raw]
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"duplicate groups in {raw!r}")
    return tuple(normalized)


def _as_subject_codes(raw) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"subject_codes must be a mapping, got {raw!r}")
    return {str(key): str(value) for key, value in raw.items()}


def _validate_url(url: str, key: str) -> None:
    if url.startswith("https://"):
        return
    if url.startswith("file:"):
        rel = url[len("file:") :]
        if not rel.startswith("data/"):
            raise ValueError(
                f"Entry {key}: file URL must stay under data/, got {url!r}"
            )
        parts = rel.split("/")
        if ".." in parts or "" in parts[1:]:
            raise ValueError(f"Entry {key}: file: URL escapes data/, got {url!r}")
        return
    raise ValueError(f"Entry {key}: unsupported URL scheme in {url!r}")


def load_catalog(path: Path | str = DEFAULT_CATALOG_PATH) -> Catalog:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("sources"), list):
        raise ValueError("Catalog must map 'sources' to a list")
    entries: list[CatalogEntry] = []
    seen_keys: set[str] = set()
    for index, item in enumerate(raw["sources"]):
        if not isinstance(item, dict):
            raise ValueError(f"Source #{index} must be a mapping")
        key = str(item.get("key") or "")
        if not key:
            raise ValueError(f"Source #{index} is missing a key")
        if key in seen_keys:
            raise ValueError(f"Duplicate catalog key: {key}")
        seen_keys.add(key)
        url = str(item.get("url") or "")
        if not url:
            raise ValueError(f"Entry {key}: missing url")
        _validate_url(url, key)
        kind = str(item.get("kind") or "")
        if kind not in KINDS:
            raise ValueError(f"Entry {key}: unknown kind {kind!r}")
        academic_year = str(item.get("academic_year") or "")
        if not ACADEMIC_YEAR_RE.match(academic_year):
            raise ValueError(f"Entry {key}: bad academic_year {academic_year!r}")
        year_raw = item.get("year")
        subject_raw = item.get("subject")
        teaching_raw = item.get("teaching_system")
        entries.append(
            CatalogEntry(
                key=key,
                url=url,
                kind=kind,
                academic_year=academic_year,
                groups=_as_groups(item.get("groups", [])),
                year=str(year_raw) if year_raw is not None else None,
                subject=str(subject_raw) if subject_raw is not None else None,
                current=bool(item.get("current", False)),
                teaching_system=str(teaching_raw) if teaching_raw is not None else None,
                subject_codes=_as_subject_codes(item.get("subject_codes")),
                note=str(item.get("note") or ""),
            )
        )
    _check_current_scope(entries)
    return Catalog(entries=tuple(entries))


def _check_current_scope(entries: list[CatalogEntry]) -> None:
    seen: dict[tuple[str, str, str | None, frozenset[str]], str] = {}
    for entry in entries:
        if not entry.current:
            continue
        scope = (
            entry.kind,
            entry.academic_year,
            entry.year,
            frozenset(entry.groups),
        )
        if scope in seen:
            raise ValueError(
                f"Duplicate current entry for {scope}: {seen[scope]} and {entry.key}"
            )
        seen[scope] = entry.key
