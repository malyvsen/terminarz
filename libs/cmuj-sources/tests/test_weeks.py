from datetime import date

import pytest
from cmuj_sources import UnknownWeekError, load_weeks


def test_checked_in_weeks_load():
    weeks = load_weeks()
    assert weeks.academic_year == "2026/2027"
    assert weeks.dates_for("five_day", 1)[0] == date(2026, 10, 2)
    assert len(weeks.dates_for("four_day", 18)) == 4


def test_unknown_week_raises():
    weeks = load_weeks()
    with pytest.raises(UnknownWeekError):
        weeks.dates_for("five_day", 999)
    with pytest.raises(UnknownWeekError):
        weeks.dates_for("four_day", 999)
