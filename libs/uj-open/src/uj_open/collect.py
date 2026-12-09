"""Weekly listing sweep plus judged mapping into `Event`s.

Multi-day articles with a linked program page materialize one occurrence per
meeting date the LLM reads off that page.
"""

import logging
from datetime import date as Date
from datetime import timedelta
from pathlib import Path

from schedule_types import Event

from .judging import (
    DEFAULT_MODEL,
    JUDGMENT_CACHE_FILENAME,
    Judge,
    Judgment,
    ProgramJudge,
    ProgramJudgment,
    events_for_judged,
    events_for_program,
    load_cache,
    resolve_judgment,
    resolve_program_judgment,
    save_cache,
)
from .mapping import DEFAULT_MAX_DURATION_HOURS
from .scraping import (
    DetailFetcher,
    ListingFetcher,
    ProgramFetcher,
    RawEvent,
    clean_page_text,
    detail_url,
    extract_article_ids,
    fetch_detail_html,
    fetch_listing_html,
    fetch_program_html,
    is_program_candidate,
    parse_detail,
    program_url,
)

logger = logging.getLogger(__name__)

__all__ = ["collect_uj_open"]


def collect_uj_open(
    start: Date,
    end: Date,
    state_dir: Path,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
    skip_paid: bool = True,
    model: str = DEFAULT_MODEL,
    fetch_listing: ListingFetcher | None = None,
    fetch_detail: DetailFetcher | None = None,
    judge: Judge | None = None,
    fetch_program: ProgramFetcher | None = None,
    program_judge: ProgramJudge | None = None,
) -> list[Event]:
    do_list = fetch_listing or fetch_listing_html
    do_detail = fetch_detail or fetch_detail_html
    do_program = fetch_program or fetch_program_html
    cache_path = state_dir / JUDGMENT_CACHE_FILENAME
    cache = load_cache(cache_path)
    events: list[Event] = []
    for article_id in _sweep_ids(start, end, do_list):
        try:
            html = do_detail(article_id)
            raw = parse_detail(article_id, detail_url(article_id), html)
        except Exception as exc:
            logger.warning("Skipping UJ article %s: %s", article_id, exc)
            continue
        judgment = resolve_judgment(raw, cache, judge, model)
        program = _resolve_program(
            raw,
            cache,
            judgment,
            skip_paid,
            do_program,
            program_judge,
            model,
        )
        if program is None:
            events.extend(
                events_for_judged(
                    raw, judgment, start, end, max_duration_hours, skip_paid
                )
            )
        else:
            events.extend(
                events_for_program(
                    raw, program, judgment, start, end, max_duration_hours, skip_paid
                )
            )
    if cache:
        save_cache(cache_path, cache)
    logger.info("Collected %d UJ Otwarty events", len(events))
    return events


def _resolve_program(
    raw: RawEvent,
    cache: dict[str, dict],
    judgment: Judgment,
    skip_paid: bool,
    fetch_program: ProgramFetcher,
    program_judge: ProgramJudge | None,
    model: str,
) -> ProgramJudgment | None:
    if (skip_paid and judgment.admission == "paid") or not is_program_candidate(raw):
        return None
    url = program_url(raw)
    assert url is not None
    try:
        page_text = clean_page_text(fetch_program(url))
        return resolve_program_judgment(raw, page_text, cache, program_judge, model)
    except Exception as exc:
        logger.warning(
            "Falling back to drop behavior for UJ article %s: program page failed: %s",
            raw.article_id,
            exc,
        )
        return None


def _sweep_ids(start: Date, end: Date, fetch_listing: ListingFetcher) -> list[str]:
    found: set[str] = set()
    day = start
    while day <= end:
        try:
            found |= extract_article_ids(fetch_listing(day))
        except Exception as exc:
            logger.warning("Skipping UJ listing for %s: %s", day, exc)
        day += timedelta(days=7)
    return sorted(found)
