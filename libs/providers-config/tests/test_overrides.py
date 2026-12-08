from datetime import date, time

import pytest
from providers_config import load_providers
from schedule_types import DEFAULT_OVERRIDE_KIND, AddRule, AdjustRule, DropRule


def _write_providers(state_dir, body: str):
    (state_dir / "providers.yml").write_text(body, encoding="utf-8")


def _uafm_header():
    return "uafm:\n  username: student1\n  password: secret\n  totp_secret: JBSW\n"


def test_add_rule_defaults(tmp_path):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - add:\n"
        "        date: 2026-12-15\n"
        '        start: "12:30"\n'
        '        end: "14:00"\n'
        "        subject: Emisja głosu\n",
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    (rule,) = config.uafm.overrides
    assert isinstance(rule, AddRule)
    assert rule.rule_date == date(2026, 12, 15)
    assert rule.start == time(12, 30)
    assert rule.end == time(14, 0)
    assert rule.subject == "Emisja głosu"
    assert rule.title == "Emisja głosu"
    assert rule.kind == DEFAULT_OVERRIDE_KIND


def test_adjust_rule_round_trip(tmp_path):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - match:\n"
        "        subject: emisja głosu\n"
        "        from: 2026-12-07\n"
        "      set:\n"
        '        start: "15:00"\n'
        '        end: "17:25"\n',
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    (rule,) = config.uafm.overrides
    assert isinstance(rule, AdjustRule)
    assert rule.match.subject == "emisja głosu"
    assert rule.match.from_date == date(2026, 12, 7)
    assert rule.set.start == time(15, 0)
    assert rule.set.end == time(17, 25)


def test_drop_rule_round_trip(tmp_path):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - match:\n"
        "        subject: dykcja\n"
        "        weekday: tue\n",
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    (rule,) = config.uafm.overrides
    assert isinstance(rule, DropRule)
    assert rule.match.subject == "dykcja"
    assert rule.match.weekday == 1


@pytest.mark.parametrize("clock", ['"25:00"', '"nope"', "12", "750"])
def test_bad_clock_fails_fast(tmp_path, clock):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - add:\n"
        "        date: 2026-12-15\n"
        f"        start: {clock}\n"
        '        end: "14:00"\n'
        "        subject: Emisja\n",
    )
    with pytest.raises(ValueError, match=r"uafm.*overrides\[0\].*clock"):
        load_providers(tmp_path)


def test_bad_weekday_fails_fast(tmp_path):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - match:\n"
        "        subject: emisja\n"
        "        weekday: funday\n",
    )
    with pytest.raises(ValueError, match=r"uafm.*overrides\[0\].*weekday"):
        load_providers(tmp_path)


def test_unknown_keys_fail_fast(tmp_path):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - match:\n"
        "        subject: emisja\n"
        "        nope: 1\n",
    )
    with pytest.raises(ValueError, match=r"uafm.*overrides\[0\].*unknown match key"):
        load_providers(tmp_path)


def test_top_level_unknown_key_fails_fast(tmp_path):
    _write_providers(tmp_path, _uafm_header() + "  overrides:\n    - bogus: 1\n")
    with pytest.raises(ValueError, match=r"uafm.*overrides\[0\].*unknown key"):
        load_providers(tmp_path)


def test_selector_less_match_fails_fast(tmp_path):
    _write_providers(tmp_path, _uafm_header() + "  overrides:\n    - match: {}\n")
    with pytest.raises(
        ValueError, match=r"uafm.*overrides\[0\].*at least one selector"
    ):
        load_providers(tmp_path)


def test_end_before_start_fails_fast(tmp_path):
    _write_providers(
        tmp_path,
        _uafm_header() + "  overrides:\n"
        "    - match:\n"
        "        subject: emisja\n"
        "      set:\n"
        '        start: "17:25"\n'
        '        end: "15:00"\n',
    )
    with pytest.raises(ValueError, match=r"uafm.*overrides\[0\].*strictly after"):
        load_providers(tmp_path)
