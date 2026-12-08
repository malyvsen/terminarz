"""Plain-HTTP download of the dziekanat iCal export using browser cookies."""

import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

__all__ = ["download_export"]


def download_export(
    cookies: Sequence[Mapping[str, str]],
    url: str,
    dest: Path | str,
) -> Path:
    target = Path(dest)
    header = "; ".join(f"{cookie['name']}={cookie['value']}" for cookie in cookies)
    request = Request(url, headers={"Cookie": header} if header else {})
    try:
        with urlopen(request) as response:
            body = response.read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise RuntimeError(f"iCal export download failed for {url}: {exc}") from exc
    if "BEGIN:VCALENDAR" not in body:
        raise ValueError(
            f"iCal export from {url} is not a calendar (missing BEGIN:VCALENDAR)"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
    logger.info("Downloaded iCal export to %s", target)
    return target
