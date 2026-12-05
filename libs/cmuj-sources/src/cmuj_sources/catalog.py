"""Pinned CMUJ source catalog with loud validation."""

import re
from dataclasses import dataclass, field
from typing import Literal

Kind = Literal[
    "master-index",
    "rotation-matrix",
    "neurology-rozpis",
    "interna",
    "chirurgia",
    "okulistyka",
    "okulistyka-seminaria",
    "kalendarz",
]
TeachingSystem = Literal["four_day"]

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

__all__ = [
    "CATALOG",
    "Catalog",
    "CatalogEntry",
    "Kind",
    "TeachingSystem",
    "get_catalog",
]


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


@dataclass(frozen=True)
class CatalogEntry:
    key: str
    url: str
    kind: Kind
    academic_year: str
    groups: tuple[str, ...] = ()
    year: str | None = None
    subject: str | None = None
    current: bool = False
    teaching_system: TeachingSystem | None = None
    subject_codes: dict[str, str] = field(default_factory=dict)
    note: str = ""

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("Catalog entry is missing a key")
        if not self.url:
            raise ValueError(f"Entry {self.key}: missing url")
        _validate_url(self.url, self.key)
        if self.kind not in KINDS:
            raise ValueError(f"Entry {self.key}: unknown kind {self.kind!r}")
        if not ACADEMIC_YEAR_RE.match(self.academic_year):
            raise ValueError(
                f"Entry {self.key}: bad academic_year {self.academic_year!r}"
            )
        if len(set(self.groups)) != len(self.groups):
            raise ValueError(f"duplicate groups in {list(self.groups)!r}")
        if self.teaching_system is not None and self.teaching_system != "four_day":
            raise ValueError(
                f"Entry {self.key}: unknown teaching system {self.teaching_system!r}"
            )


@dataclass(frozen=True)
class Catalog:
    entries: tuple[CatalogEntry, ...]

    def __post_init__(self) -> None:
        seen_keys: set[str] = set()
        for entry in self.entries:
            if entry.key in seen_keys:
                raise ValueError(f"Duplicate catalog key: {entry.key}")
            seen_keys.add(entry.key)
        seen: dict[tuple[str, str, str | None, frozenset[str]], str] = {}
        for entry in self.entries:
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
                    f"Duplicate current entry for {scope}: "
                    f"{seen[scope]} and {entry.key}"
                )
            seen[scope] = entry.key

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


_INTERNA_CODES: dict[str, str] = {
    "I KK": (
        "I Klinika Kardiologii i Elektrokardiologii Interwencyjnej"
        " oraz Nadciśnienia Tętniczego"
    ),
    "II KK": "II Klinika Kardiologii",
    "Gastro": "Katedra Gastroenterologii i Hepatologii / Klinika Toksykologii",
    "KChSN": "Klinika Chorób Serca i Naczyń",
    "KChW": "Klinika Choroby Wieńcowej i Niewydolności Serca",
    "KElek": "Klinika Elektrokardiologii",
    "KKI": "Klinika Kardiologii Interwencyjnej",
    "Pulm-SU": "Klinika Pulmonologii",
    "Pulm-KSS": "Ośrodek Transplantologii i Chorób Śródmiąższowych Płuc",
    "OWWS": "Ośrodek Wad Wrodzonych Serca u Młodocianych i Dorosłych",
}

_ALL_DEAN_GROUPS: tuple[str, ...] = (
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
    "11",
    "12",
    "13",
    "14",
)

CATALOG = Catalog(
    entries=(
        CatalogEntry(
            key="master-index",
            url="https://wl.cm.uj.edu.pl/dydaktyka/kierunek-lekarski",
            kind="master-index",
            academic_year="2026/2027",
            groups=(),
            note=(
                "Defines which year file vs Interna/Chirurgia/Kardiologia"
                " override applies."
            ),
        ),
        CatalogEntry(
            key="year-IV-2026-2027",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/IV-rok_2026-2027.pdf",
            kind="rotation-matrix",
            academic_year="2026/2027",
            year="IV",
            current=True,
            groups=(),
            note="Block rotation matrix, group rows by teaching-week columns.",
        ),
        CatalogEntry(
            key="neurology-rozpis-wl-8-11",
            url="https://neurologia.wl.uj.edu.pl/documents/24927662/100253714/Rozpis+zaje%CC%A8c%CC%81+z+grupami+WL+8+i+1+1+%282%29+-+wersja+dla+studento%CC%81w.xlsx/ecdccd31-f14a-4d85-9896-d976bb32d8eb",
            kind="neurology-rozpis",
            academic_year="2026/2027",
            year="IV",
            subject="Neurologia",
            current=True,
            groups=("8A", "8B", "8C", "11A", "11B", "11C"),
            note="Link says WL 8 i 11; row-3 subgroup headers are the truth.",
        ),
        CatalogEntry(
            key="neurology-rozpis-wl-1-2",
            url="file:data/2026-2027/neurologia/rozpis-wl-1-2.xlsx",
            kind="neurology-rozpis",
            academic_year="2026/2027",
            year="IV",
            subject="Neurologia",
            current=True,
            groups=("1A", "1B", "1C", "2A", "2B", "2C"),
            note=(
                "Direct send, no public URL (department page links only"
                " the WL 8/11 file). Sheet 'Gr 9 i 10 WL' of 'Rozpis zajęć"
                " z grupami WL 2 i 1 (4).xlsx': WL2 block in columns C-H,"
                " WL1 block in columns J-O, sharing date/time in A-B."
            ),
        ),
        CatalogEntry(
            key="interna-iv-sem1",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/09/IV-rok_2026-2027-Interna_I-sem.pdf",
            kind="interna",
            academic_year="2026/2027",
            year="IV",
            subject="Choroby wewnętrzne",
            current=True,
            groups=("1", "2", "3", "4", "5", "6", "7", "8"),
            teaching_system="four_day",
            subject_codes=dict(_INTERNA_CODES),
            note=(
                "Winter semester (groups 1-8, blocks from weeks I/VI/XI/XVI)."
                " Unit names seeded from the II-sem legend; the I-sem legend"
                " swaps the KChW/KChSN names and truncates the I KK name."
            ),
        ),
        CatalogEntry(
            key="interna-iv-sem2",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/09/IV-rok_2026-2027-Interna_II-sem.pdf",
            kind="interna",
            academic_year="2026/2027",
            year="IV",
            subject="Choroby wewnętrzne",
            current=True,
            groups=("7", "8", "9", "10", "11", "12", "13", "14"),
            teaching_system="four_day",
            subject_codes=dict(_INTERNA_CODES),
            note=(
                "Summer semester (groups 7-8 finish the winter block, 9-10"
                " from week IV, 11-12 from IX, 13-14 from XIV)."
            ),
        ),
        CatalogEntry(
            key="chirurgia-iv",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/09/Chirurgia_IV_2026–2027.pdf",
            kind="chirurgia",
            academic_year="2026/2027",
            year="IV",
            subject="Chirurgia",
            current=True,
            groups=_ALL_DEAN_GROUPS,
            note=(
                "Date-explicit block table (rows are subjects,"
                " cells are dean group numbers)."
            ),
        ),
        CatalogEntry(
            key="okulistyka-iv-harmonogram",
            url="https://okulistyka.cm-uj.krakow.pl/cm/uploads/2026/09/HARMONOGRAM-ZAJEC-DLA-kierunku-lekarskiego-2025-2027-2.docx",
            kind="okulistyka",
            academic_year="2026/2027",
            year="IV",
            subject="Okulistyka",
            current=True,
            groups=_ALL_DEAN_GROUPS,
            note=(
                "Probed 2026-12-02: department dydaktyka page links both files;"
                " 14 tables in dean order 4,7,9,10,12,2,14,13,6,5,8,3,11,1,"
                " each 6 station rows x 10 day columns."
            ),
        ),
        CatalogEntry(
            key="okulistyka-iv-seminaria",
            url="https://okulistyka.cm-uj.krakow.pl/cm/uploads/2026/09/SEMINARIA-Z-OKULISTYKI-dla-kierunku-lekarskiego-2026-2027-2.docx",
            kind="okulistyka-seminaria",
            academic_year="2026/2027",
            year="IV",
            subject="Okulistyka",
            current=True,
            groups=_ALL_DEAN_GROUPS,
            note=(
                "Probed 2026-12-02: same page and table order; 5 seminar rows"
                " per dean group, shared slots repeat across rows."
            ),
        ),
        CatalogEntry(
            key="kalendarz-2026-2027-5day",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/Kalendarz_2026-2027.pdf",
            kind="kalendarz",
            academic_year="2026/2027",
            groups=(),
            note="5-day teaching weeks for years I, II, IV, V.",
        ),
        CatalogEntry(
            key="kalendarz-2026-2027-4day",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/Kalendarz_2026-2027_IIIrok_IVrokinterna-1.pdf",
            kind="kalendarz",
            academic_year="2026/2027",
            groups=(),
            note="4-day teaching weeks for year III and year IV interna block.",
        ),
        CatalogEntry(
            key="kalendarz-2026-2027-cyclic-5day",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/Kalendarz_2026-2027_cykliczny_tygodnie.pdf",
            kind="kalendarz",
            academic_year="2026/2027",
            groups=(),
            note="Cyclic schedule in 5-day teaching weeks.",
        ),
        CatalogEntry(
            key="kalendarz-2026-2027-cyclic-4day",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/Kalendarz_2026-2027_cykliczny_tygodnie_IIIrok_IVrokinterna.pdf",
            kind="kalendarz",
            academic_year="2026/2027",
            groups=(),
            note="Cyclic schedule in 4-day teaching weeks.",
        ),
        CatalogEntry(
            key="kalendarz-2026-2027-vi-al",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/Kalendarz_2026-2027_VIrok_AL.pdf",
            kind="kalendarz",
            academic_year="2026/2027",
            groups=(),
            note="Year VI A-L path.",
        ),
        CatalogEntry(
            key="kalendarz-2026-2027-vi-mz",
            url="https://wl.cm.uj.edu.pl/cm/uploads/2026/08/Kalendarz_2026-2027_VIrok_MZ.pdf",
            kind="kalendarz",
            academic_year="2026/2027",
            groups=(),
            note="Year VI M-Z path.",
        ),
    )
)


def get_catalog() -> Catalog:
    return CATALOG
