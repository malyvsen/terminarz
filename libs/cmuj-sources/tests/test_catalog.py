import pytest
import yaml
from cmuj_sources import get_catalog, load_catalog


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


def _write_catalog(tmp_path, sources):
    path = tmp_path / "catalog.yml"
    path.write_text(yaml.safe_dump({"sources": sources}), encoding="utf-8")
    return path


def _source(**overrides):
    base = {
        "key": "entry-1",
        "url": "https://example.test/file.pdf",
        "kind": "rotation-matrix",
        "academic_year": "2026/2027",
        "year": "IV",
        "groups": [],
    }
    base.update(overrides)
    return base


def test_checked_in_catalog_loads():
    catalog = load_catalog()
    assert len(catalog.entries) == 15
    by_key = {entry.key for entry in catalog.entries}
    assert "year-IV-2026-2027" in by_key
    assert "neurology-rozpis-wl-1-2" in by_key


def test_duplicate_keys_rejected(tmp_path):
    path = _write_catalog(tmp_path, [_source(), _source()])
    with pytest.raises(ValueError, match="Duplicate catalog key"):
        load_catalog(path)


def test_duplicate_current_scope_rejected(tmp_path):
    first = _source(key="a", groups=["1"], current=True)
    second = _source(key="b", groups=["1"], current=True)
    path = _write_catalog(tmp_path, [first, second])
    with pytest.raises(ValueError, match="Duplicate current"):
        load_catalog(path)


def test_overlapping_groups_may_both_be_current(tmp_path):
    first = _source(key="a", kind="interna", groups=["1", "2"], current=True)
    second = _source(key="b", kind="interna", groups=["2", "3"], current=True)
    catalog = load_catalog(_write_catalog(tmp_path, [first, second]))
    assert len(catalog.entries) == 2


def test_unknown_kind_rejected(tmp_path):
    path = _write_catalog(tmp_path, [_source(kind="nope")])
    with pytest.raises(ValueError, match="unknown kind"):
        load_catalog(path)


def test_file_url_escaping_rejected(tmp_path):
    path = _write_catalog(tmp_path, [_source(url="file:data/../secret.xlsx")])
    with pytest.raises(ValueError, match="escapes"):
        load_catalog(path)
    other = _write_catalog(tmp_path, [_source(url="file:/etc/passwd")])
    with pytest.raises(ValueError, match="data/"):
        load_catalog(other)


def test_current_for_group_skips_index_and_calendar():
    catalog = load_catalog()
    entries = catalog.current_for_group("IV", "11A")
    kinds = {entry.kind for entry in entries}
    assert "master-index" not in kinds
    assert "kalendarz" not in kinds
    assert "neurology-rozpis" in kinds
