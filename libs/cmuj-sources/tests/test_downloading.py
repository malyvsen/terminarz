import urllib.request

import pytest
from cmuj_sources import MissingLocalFileError, UnsafePathError, fetch
from cmuj_sources.catalog import CatalogEntry


def _entry(
    key: str = "test-entry",
    url: str = "https://example.test/file.pdf",
    groups: tuple[str, ...] = (),
) -> CatalogEntry:
    return CatalogEntry(
        key=key,
        url=url,
        kind="rotation-matrix",
        academic_year="2026/2027",
        groups=groups,
    )


def test_local_file_resolves(tmp_path):
    repo = tmp_path / "repo"
    target = repo / "data" / "2026-2027" / "file.xlsx"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"local")
    entry = _entry(url="file:data/2026-2027/file.xlsx")
    assert fetch(entry, tmp_path / "cache", repo) == target.resolve()


def test_missing_local_file_reports_groups(tmp_path):
    repo = tmp_path / "repo"
    (repo / "data").mkdir(parents=True)
    entry = _entry(url="file:data/missing.xlsx", groups=("8A",))
    with pytest.raises(MissingLocalFileError) as exc:
        fetch(entry, tmp_path / "cache", repo)
    assert exc.value.entry.groups == ("8A",)


def test_escaping_local_path_rejected(tmp_path):
    repo = tmp_path / "repo"
    (repo / "data").mkdir(parents=True)
    entry = _entry(url="file:data/../secret.xlsx")
    with pytest.raises(UnsafePathError):
        fetch(entry, tmp_path / "cache", repo)


def test_absolute_local_path_rejected(tmp_path):
    entry = _entry(url="file:/etc/passwd")
    with pytest.raises(UnsafePathError):
        fetch(entry, tmp_path / "cache", tmp_path)


def test_remote_download_uses_cache(tmp_path, monkeypatch):
    entry = _entry(url="https://example.test/report.pdf")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"remote-bytes"

    monkeypatch.setattr(urllib.request, "urlopen", lambda url: FakeResponse())
    target = fetch(entry, tmp_path / "cache", tmp_path)
    assert target.read_bytes() == b"remote-bytes"
    assert target.name == "test-entry.pdf"
