from typing import cast

import pytest
from cmuj_sources import Catalog, CatalogEntry, get_catalog
from cmuj_sources.catalog import Kind


def _entry(
    key: str = "entry-1",
    url: str = "https://example.test/file.pdf",
    kind: Kind = "rotation-matrix",
    academic_year: str = "2026/2027",
    year: str | None = "IV",
    groups: tuple[str, ...] = (),
    current: bool = False,
) -> CatalogEntry:
    return CatalogEntry(
        key=key,
        url=url,
        kind=kind,
        academic_year=academic_year,
        year=year,
        groups=groups,
        current=current,
    )


def test_hardcoded_catalog_has_all_entries():
    catalog = get_catalog()
    assert len(catalog.entries) == 15
    assert {entry.key for entry in catalog.entries} == {
        "master-index",
        "year-IV-2026-2027",
        "neurology-rozpis-wl-8-11",
        "neurology-rozpis-wl-1-2",
        "interna-iv-sem1",
        "interna-iv-sem2",
        "chirurgia-iv",
        "okulistyka-iv-harmonogram",
        "okulistyka-iv-seminaria",
        "kalendarz-2026-2027-5day",
        "kalendarz-2026-2027-4day",
        "kalendarz-2026-2027-cyclic-5day",
        "kalendarz-2026-2027-cyclic-4day",
        "kalendarz-2026-2027-vi-al",
        "kalendarz-2026-2027-vi-mz",
    }


def test_hardcoded_catalog_current_for_group():
    entries = get_catalog().current_for_group("IV", "11A")
    kinds = {entry.kind for entry in entries}
    assert "neurology-rozpis" in kinds
    assert "master-index" not in kinds
    assert "kalendarz" not in kinds


def test_duplicate_keys_rejected():
    with pytest.raises(ValueError, match="Duplicate catalog key"):
        Catalog(entries=(_entry(key="a"), _entry(key="a")))


def test_duplicate_current_scope_rejected():
    first = _entry(key="a", groups=("1",), current=True)
    second = _entry(key="b", groups=("1",), current=True)
    with pytest.raises(ValueError, match="Duplicate current"):
        Catalog(entries=(first, second))


def test_overlapping_groups_may_both_be_current():
    first = _entry(key="a", kind="interna", groups=("1", "2"), current=True)
    second = _entry(key="b", kind="interna", groups=("2", "3"), current=True)
    catalog = Catalog(entries=(first, second))
    assert len(catalog.entries) == 2


def test_unknown_kind_rejected():
    with pytest.raises(ValueError, match="unknown kind"):
        _entry(kind=cast(Kind, "nope"))


def test_file_url_escaping_rejected():
    with pytest.raises(ValueError, match="escapes"):
        _entry(url="file:data/../secret.xlsx")
    with pytest.raises(ValueError, match="data/"):
        _entry(url="file:/etc/passwd")


def test_current_for_group_skips_index_and_calendar():
    catalog = get_catalog()
    entries = catalog.current_for_group("IV", "11A")
    kinds = {entry.kind for entry in entries}
    assert "master-index" not in kinds
    assert "kalendarz" not in kinds
    assert "neurology-rozpis" in kinds
