import logging
from datetime import date
from pathlib import Path

import pytest
from uj_open import Judgment, collect_uj_open

SINGLE = """
<h2 class="page-sub-heading__title">Przyk&#322;adowy wyk&#322;ad</h2>
<div class="event-section">
  <div class="event-section__list-item">
    <span class="event-section__list-title">Data:</span>
    <span class="event-section__list-content">09.12.2026</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Czas rozpocz&#281;cia:</span>
    <span class="event-section__list-content">16.00</span>
  </div>
  <div class="event-section__list-item">
    <span class="event-section__list-title">Miejsce:</span>
    <span class="event-section__list-content">Aula Collegium Novum UJ</span>
  </div>
</div>
<div class="article__content">
  <p class="article__description">Zaproszenie na wyk&#322;ad otwarty.</p>
</div>
</article>
"""

LISTING_TWO = """
<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/1">a</a>
<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/2">b</a>
"""


def test_collect_skips_failing_article(tmp_path: Path, caplog) -> None:
    def fake_detail(article_id: str) -> str:
        if article_id == "1":
            raise TimeoutError("slow detail page")
        return SINGLE

    with caplog.at_level(logging.WARNING, logger="uj_open.collect"):
        events = collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 8),
            tmp_path,
            fetch_listing=lambda day: LISTING_TWO,
            fetch_detail=fake_detail,
            judge=lambda raw: Judgment(),
        )

    assert len(events) == 1
    assert events[0].source.row == "2"
    assert any("Skipping UJ article 1" in record.message for record in caplog.records)


def test_collect_skips_failing_listing_day(tmp_path: Path, caplog) -> None:
    good = (
        '<a href="/kalendarz/-/journal_content/56_INSTANCE_5De61CKaqzOl/10172/7">g</a>'
    )

    def fake_listing(day: date) -> str:
        if day == date(2026, 12, 15):
            raise TimeoutError("slow listing page")
        return good

    with caplog.at_level(logging.WARNING, logger="uj_open.collect"):
        events = collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 22),
            tmp_path,
            fetch_listing=fake_listing,
            fetch_detail=lambda article_id: SINGLE,
            judge=lambda raw: Judgment(),
        )

    assert len(events) == 1
    assert events[0].source.row == "7"
    assert any("Skipping UJ listing" in record.message for record in caplog.records)


def test_collect_skips_malformed_article(tmp_path: Path, caplog) -> None:
    def fake_detail(article_id: str) -> str:
        if article_id == "1":
            return "<h2>no usable fields here</h2>"
        return SINGLE

    with caplog.at_level(logging.WARNING, logger="uj_open.collect"):
        events = collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 8),
            tmp_path,
            fetch_listing=lambda day: LISTING_TWO,
            fetch_detail=fake_detail,
            judge=lambda raw: Judgment(),
        )

    assert len(events) == 1
    assert events[0].source.row == "2"
    assert any("Skipping UJ article 1" in record.message for record in caplog.records)


def test_collect_judge_errors_still_raise(tmp_path: Path) -> None:
    def _boom(raw) -> Judgment:
        raise ValueError("judge exploded")

    with pytest.raises(ValueError, match="judge exploded"):
        collect_uj_open(
            date(2026, 12, 8),
            date(2026, 12, 8),
            tmp_path,
            fetch_listing=lambda day: LISTING_TWO,
            fetch_detail=lambda article_id: SINGLE,
            judge=_boom,
        )
