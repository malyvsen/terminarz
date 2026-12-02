from pathlib import Path

DATA = Path(__file__).parent / "data"


def _blocklist() -> list[str]:
    path = DATA / "name_blocklist.txt"
    assert path.exists(), "name blocklist must be checked in"
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            entries.append(stripped)
    return entries


def _fixture_texts() -> dict[str, str]:
    texts: dict[str, str] = {}
    for pdf in sorted(DATA.glob("*.pdf")):
        import pdfplumber

        with pdfplumber.open(str(pdf)) as doc:
            texts[pdf.name] = "\n".join(
                (page.extract_text() or "") for page in doc.pages
            )
    return texts


def test_no_fixture_contains_blocklisted_name():
    blocked = _blocklist()
    assert isinstance(blocked, list)
    for name, text in _fixture_texts().items():
        for entry in blocked:
            assert entry.lower() not in text.lower(), f"{entry} in {name}"
