"""Parse Wykłady day pages via their machine-readable /gen/event.ics links."""

import html as html_lib
import re
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta

from schedule_types.time import WARSAW

__all__ = ["RawLecture", "clean_text", "parse_day", "parse_moment"]

_ICS_RE = re.compile(r"/gen/event\.ics\?[^\"'\s<>]+")
_DETAIL_RE = re.compile(r"/kalendarz/-/journal_content/[^\s\"'<>]+")


@dataclass(frozen=True)
class RawLecture:
    title: str
    start: datetime
    end: datetime
    location: str
    description: str
    detail_url: str | None


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html_lib.unescape(html_lib.unescape(raw))
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_moment(raw: str | None, *, field: str) -> datetime:
    value = (raw or "").strip()
    if not value:
        raise ValueError(f"Missing {field} in event.ics link")
    for pattern in ("%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            naive = datetime.strptime(value, pattern)
        except ValueError:
            continue
        return naive.replace(tzinfo=WARSAW)
    raise ValueError(f"Bad {field} {raw!r}: expected YYYYMMDD[THHMMSS]")


def parse_day(page_html: str, page_url: str) -> list[RawLecture]:
    unescaped = html_lib.unescape(page_html)
    blocks = re.split(r"post-excerpt--calendar", unescaped)
    lectures: list[RawLecture] = []
    seen: set[str] = set()
    for block in blocks[1:]:
        ics_match = _ICS_RE.search(block)
        if ics_match is None:
            continue
        ics_path = ics_match.group(0)
        if ics_path in seen:
            continue
        seen.add(ics_path)
        detail_match = _DETAIL_RE.search(block)
        detail_url = (
            f"https://www.uj.edu.pl{detail_match.group(0)}"
            if detail_match
            else page_url
        )
        lectures.append(_from_ics_link(ics_path, detail_url))
    # Fallback for minimal fixtures without the full event container markup.
    if not lectures:
        for ics_match in _ICS_RE.finditer(unescaped):
            ics_path = ics_match.group(0)
            if ics_path in seen:
                continue
            seen.add(ics_path)
            lectures.append(_from_ics_link(ics_path, page_url))
    return lectures


def _from_ics_link(ics_path: str, detail_url: str) -> RawLecture:
    query = urllib.parse.urlparse(ics_path).query
    # The live pages double-encode some entities; unescape before parsing.
    params = urllib.parse.parse_qs(html_lib.unescape(query))

    def first(name: str) -> str:
        return params.get(name, [""])[0]

    start = parse_moment(first("start"), field="start")
    raw_end = first("end").strip()
    if raw_end:
        end = parse_moment(raw_end, field="end")
    elif "T" in (first("start").strip()):
        end = start + timedelta(hours=1)
    else:
        end = start + timedelta(days=1)
    if end <= start:
        raise ValueError(f"End before start in {ics_path!r}")
    return RawLecture(
        title=clean_text(first("summary")),
        start=start,
        end=end,
        location=clean_text(first("location")),
        description=clean_text(first("description")),
        detail_url=detail_url,
    )
