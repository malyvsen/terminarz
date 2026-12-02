import urllib.request

import pytest
from cmuj_sources import MissingLocalFileError, UnsafePathError, fetch, quote_url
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


def test_non_ascii_url_is_percent_encoded(tmp_path, monkeypatch):
    entry = _entry(url="https://example.test/Chirurgia_IV_2026–2027.pdf")
    assert quote_url(entry.url).endswith("Chirurgia_IV_2026%E2%80%932027.pdf")

    seen: list[str] = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"remote-bytes"

    def _capture(url):
        seen.append(str(url))
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", _capture)
    fetch(entry, tmp_path / "cache", tmp_path)
    assert seen == [quote_url(entry.url)]
