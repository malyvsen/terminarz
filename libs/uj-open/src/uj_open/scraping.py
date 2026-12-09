"""Listing sweep and detail-page parsing for the UJ public calendar.

Only the standard library is used: the main view covers roughly ten days
ahead, so collection steps `?day=YYYYMMDD` weekly through the window and
unions the article IDs before fetching each detail page. Multi-day articles
linking an external program page have that page cleaned for the LLM reader.
"""

import html as html_module
import http.client
import logging
import re
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date as Date
from datetime import time as Time

logger = logging.getLogger(__name__)

__all__ = [
    "BASE_URL",
    "DetailFetcher",
    "ListingFetcher",
    "ProgramFetcher",
    "RawEvent",
    "clean_page_text",
    "detail_url",
    "extract_article_ids",
    "fetch_detail_html",
    "fetch_listing_html",
    "fetch_program_html",
    "is_program_candidate",
    "listing_url",
    "parse_detail",
    "program_url",
]

BASE_URL = "https://www.uj.edu.pl"
_PORTLET = "56_INSTANCE_5De61CKaqzOl"
_GROUP_ID = "10172"

FETCH_ATTEMPTS = 3
FETCH_RETRY_DELAYS = (1.0, 2.0)

_TRANSIENT_FETCH_ERRORS = (
    TimeoutError,
    socket.timeout,
    ConnectionError,
    urllib.error.URLError,
    http.client.HTTPException,
)


@dataclass(frozen=True)
class RawEvent:
    article_id: str
    url: str
    title: str
    date_start: Date
    date_end: Date
    start_clock: Time | None
    end_clock: Time | None
    venue: str = ""
    organizer: str = ""
    contact: str = ""
    website: str = ""
    description: str = ""


ListingFetcher = Callable[[Date], str]
DetailFetcher = Callable[[str], str]
ProgramFetcher = Callable[[str], str]

_HREF_RE = re.compile(r"/kalendarz/-/journal_content/[^\s\"'<>]+")
_TITLE_RE = re.compile(
    r'page-sub-heading__title">(.*?)</h2>',
    re.DOTALL,
)
_FIELD_RE = re.compile(
    r'event-section__list-title">(.*?)</span>\s*'
    r'<span[^>]*class="event-section__list-content"[^>]*>(.*?)</span>',
    re.DOTALL,
)
_DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
_BODY_DIV_RE = re.compile(r"<div[^>]*article__content[^>]*>")
_CLOCK_RE = re.compile(r"(\d{1,2})[.:](\d{2})")
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.DOTALL)


def listing_url(day: Date) -> str:
    return f"{BASE_URL}/kalendarz?day={day.strftime('%Y%m%d')}"


def detail_url(article_id: str) -> str:
    return f"{BASE_URL}/kalendarz/-/journal_content/{_PORTLET}/{_GROUP_ID}/{article_id}"


def _fetch(url: str) -> str:
    for attempt in range(1, FETCH_ATTEMPTS + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except _TRANSIENT_FETCH_ERRORS as exc:
            if attempt >= FETCH_ATTEMPTS:
                raise
            delay = FETCH_RETRY_DELAYS[min(attempt - 1, len(FETCH_RETRY_DELAYS) - 1)]
            logger.warning(
                "Retrying UJ fetch %s (attempt %d/%d failed): %s",
                url,
                attempt,
                FETCH_ATTEMPTS,
                exc,
            )
            time.sleep(delay)
    raise AssertionError("unreachable")


def fetch_listing_html(day: Date) -> str:
    return _fetch(listing_url(day))


def fetch_detail_html(article_id: str) -> str:
    return _fetch(detail_url(article_id))


def fetch_program_html(url: str) -> str:
    return _fetch(url)


def program_url(raw: RawEvent) -> str | None:
    """The linked program page when the article website is an http(s) URL."""
    text = raw.website.strip()
    if text.casefold().startswith(("http://", "https://")):
        return text
    return None


def is_program_candidate(raw: RawEvent) -> bool:
    """Multi-day articles with a start time and a linked http(s) program page."""
    return (
        raw.date_start != raw.date_end
        and raw.start_clock is not None
        and program_url(raw) is not None
    )


def extract_article_ids(html: str) -> set[str]:
    found: set[str] = set()
    for href in _HREF_RE.findall(html):
        tail = href.rstrip("/").split("/")[-1].split("?")[0].split("#")[0]
        if tail.isdigit():
            found.add(tail)
    return found


def _clean(value: str) -> str:
    text = _TAG_RE.sub("", value)
    text = html_module.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def clean_page_text(html: str) -> str:
    """Program page HTML as plain text, without scripts or styles."""
    return _plain_text(html)


def _plain_text(html: str) -> str:
    text = _SCRIPT_STYLE_RE.sub("", html)
    text = text.replace("</p>", "\n").replace("<br", "\n<br")
    text = _TAG_RE.sub("", text)
    text = html_module.unescape(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def _body_text(html: str) -> str:
    # Anchor to the real content div: a bare "article__content" substring
    # first matches a <style> CSS selector far above the actual article body.
    match = _BODY_DIV_RE.search(html)
    segment = html[match.end() :] if match is not None else html
    end = segment.find("</article>")
    if end >= 0:
        segment = segment[:end]
    return _plain_text(segment)


def _parse_date_range(raw: str, article_id: str) -> tuple[Date, Date]:
    found = _DATE_RE.findall(raw)
    if not found:
        raise ValueError(f"Bad Data {raw!r} in UJ article {article_id}")
    days = [Date(int(year), int(month), int(day)) for day, month, year in found]
    if len(days) == 1:
        return (days[0], days[0])
    if len(days) == 2:
        first, second = days
        if second < first:
            raise ValueError(f"Bad Data range {raw!r} in UJ article {article_id}")
        return (first, second)
    raise ValueError(f"Bad Data range {raw!r} in UJ article {article_id}")


def _parse_clock(raw: str, article_id: str) -> Time:
    match = _CLOCK_RE.search(raw.strip())
    if match is None:
        raise ValueError(f"Bad clock {raw!r} in UJ article {article_id}")
    hour, minute = (int(part) for part in match.groups())
    try:
        return Time(hour, minute)
    except ValueError:
        raise ValueError(f"Bad clock {raw!r} in UJ article {article_id}") from None


def parse_detail(article_id: str, url: str, html: str) -> RawEvent:
    title_match = _TITLE_RE.search(html)
    if title_match is None or not _clean(title_match.group(1)):
        raise ValueError(f"Missing title in UJ article {article_id}")
    title = _clean(title_match.group(1))
    fields = {
        _clean(name).rstrip(":"): _clean(value)
        for name, value in _FIELD_RE.findall(html)
    }
    if "Data" not in fields:
        raise ValueError(f"Missing Data in UJ article {article_id}")
    date_start, date_end = _parse_date_range(fields["Data"], article_id)
    start_clock = (
        _parse_clock(fields["Czas rozpoczęcia"], article_id)
        if fields.get("Czas rozpoczęcia")
        else None
    )
    end_clock = (
        _parse_clock(fields["Czas zakończenia"], article_id)
        if fields.get("Czas zakończenia")
        else None
    )
    return RawEvent(
        article_id=article_id,
        url=url,
        title=title,
        date_start=date_start,
        date_end=date_end,
        start_clock=start_clock,
        end_clock=end_clock,
        venue=fields.get("Miejsce", ""),
        organizer=fields.get("Organizator", ""),
        contact=fields.get("Kontakt", ""),
        website=fields.get("Witryna internetowa wydarzenia", ""),
        description=_body_text(html),
    )
