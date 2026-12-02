"""File downloading for remote URLs and repo-local `file:` URLs under `data/`."""

import logging
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlparse, urlsplit, urlunsplit

from .catalog import CatalogEntry

logger = logging.getLogger(__name__)

__all__ = [
    "MissingLocalFileError",
    "UnsafePathError",
    "fetch",
    "quote_url",
]


class UnsafePathError(ValueError):
    pass


class MissingLocalFileError(FileNotFoundError):
    def __init__(self, entry: CatalogEntry, path: Path) -> None:
        super().__init__(f"Missing local file for {entry.key}: {path}")
        self.entry = entry
        self.path = path


def _cache_name(entry: CatalogEntry) -> str:
    suffix = Path(urlparse(entry.url).path).suffix or ".bin"
    return f"{entry.key}{suffix}"


def quote_url(url: str) -> str:
    """Percent-encode non-ASCII characters in a catalog URL path."""

    parts = urlsplit(url)
    return urlunsplit(
        (parts.scheme, parts.netloc, quote(parts.path), parts.query, parts.fragment)
    )


def fetch(entry: CatalogEntry, cache_dir: Path, repo_root: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    if entry.url.startswith("file:"):
        return _fetch_local(entry, repo_root)
    target = cache_dir / _cache_name(entry)
    logger.info("Downloading %s to %s", entry.key, target)
    with urllib.request.urlopen(quote_url(entry.url)) as response:  # noqa: S310
        target.write_bytes(response.read())
    return target


def _fetch_local(entry: CatalogEntry, repo_root: Path) -> Path:
    rel = entry.url[len("file:") :]
    if not rel.startswith("data/"):
        raise UnsafePathError(f"Local URL must stay under data/: {entry.url!r}")
    candidate = (repo_root / rel).resolve()
    data_root = (repo_root / "data").resolve()
    if candidate != data_root and data_root not in candidate.parents:
        raise UnsafePathError(f"Local URL escapes data/: {entry.url!r}")
    if not candidate.is_file():
        raise MissingLocalFileError(entry, candidate)
    logger.info("Using local file for %s: %s", entry.key, candidate)
    return candidate
