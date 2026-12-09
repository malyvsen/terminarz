import urllib.request

import pytest
from uj_open import scraping


class _Headers:
    def get_content_charset(self) -> str:
        return "utf-8"


class _Response:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.headers = _Headers()

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def _patch_urlopen(monkeypatch: pytest.MonkeyPatch, behavior) -> dict[str, int]:
    calls = {"count": 0}

    def fake(request: object, timeout: object = None) -> _Response:
        calls["count"] += 1
        result = behavior(calls["count"])
        if isinstance(result, Exception):
            raise result
        return _Response(result)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return calls


def test_fetch_retries_transient_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(scraping.time, "sleep", sleeps.append)
    calls = _patch_urlopen(
        monkeypatch,
        lambda n: TimeoutError("timed out") if n == 1 else b"hello",
    )

    assert scraping._fetch("https://example.test/x") == "hello"
    assert calls["count"] == 2
    assert sleeps == [scraping.FETCH_RETRY_DELAYS[0]]


def test_fetch_reraises_after_expected_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(scraping.time, "sleep", sleeps.append)
    calls = _patch_urlopen(monkeypatch, lambda n: TimeoutError("still timing out"))

    with pytest.raises(TimeoutError):
        scraping._fetch("https://example.test/y")
    assert calls["count"] == scraping.FETCH_ATTEMPTS
    assert len(sleeps) == scraping.FETCH_ATTEMPTS - 1


def test_fetch_does_not_retry_non_transient(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(scraping.time, "sleep", sleeps.append)
    calls = _patch_urlopen(monkeypatch, lambda n: ValueError("bad parse"))

    with pytest.raises(ValueError):
        scraping._fetch("https://example.test/z")
    assert calls["count"] == 1
    assert sleeps == []
