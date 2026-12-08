from datetime import date, time

import pytest
from providers_config import UjOpenConfig, load_providers
from schedule_types import DEFAULT_OVERRIDE_KIND, AddRule, AdjustRule, DropRule


def _write_providers(state_dir, body: str):
    (state_dir / "providers.yml").write_text(body, encoding="utf-8")


def test_parses_uafm_credentials(tmp_path):
    _write_providers(
        tmp_path,
        "uafm:\n"
        "  calendar: UAFM\n"
        "  username: student1\n"
        "  password: secret\n"
        "  totp_secret: JBSWY3DPEHPK3PXP\n",
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.username == "student1"
    assert config.uafm.password == "secret"
    assert config.uafm.totp_secret == "JBSWY3DPEHPK3PXP"


@pytest.mark.parametrize("key", ["username", "password", "totp_secret"])
@pytest.mark.parametrize("bad_value", ["", "   "], ids=["missing", "blank"])
def test_required_keys_fail_fast(tmp_path, key, bad_value):
    base = {"username": "student1", "password": "secret", "totp_secret": "JBSW"}
    section = "\n".join(
        f"  {name}: {bad_value if name == key else value}"
        for name, value in base.items()
    )
    _write_providers(tmp_path, f"uafm:\n{section}\n")
    with pytest.raises(ValueError, match=f"uafm.*{key}"):
        load_providers(tmp_path)


def test_credentials_are_stripped(tmp_path):
    _write_providers(
        tmp_path,
        "uafm:\n"
        '  username: "  student1  "\n'
        '  password: "  secret  "\n'
        '  totp_secret: "JBSW Y3DP EHPK 3PXP"\n',
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.username == "student1"
    assert config.uafm.password == "secret"
    assert config.uafm.totp_secret == "JBSWY3DPEHPK3PXP"


def test_otp_device_present(tmp_path):
    _write_providers(
        tmp_path,
        "uafm:\n"
        "  username: student1\n"
        "  password: secret\n"
        "  totp_secret: JBSW\n"
        '  otp_device: "  terminarz  "\n',
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.otp_device == "terminarz"


def test_otp_device_absent(tmp_path):
    _write_providers(
        tmp_path,
        "uafm:\n  username: student1\n  password: secret\n  totp_secret: JBSW\n",
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.otp_device is None


def test_otp_device_blank(tmp_path):
    _write_providers(
        tmp_path,
        "uafm:\n"
        "  username: student1\n"
        "  password: secret\n"
        "  totp_secret: JBSW\n"
        '  otp_device: "   "\n',
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.otp_device is None


def test_uj_open_defaults(tmp_path):
    _write_providers(tmp_path, "uj_open: {}\n")
    config = load_providers(tmp_path)
    assert config.uj_open == UjOpenConfig()
    assert config.uj_open is not None
    assert config.uj_open.calendar == "Otwarte wykłady UJ"
    assert config.uj_open.center == (50.06143, 19.93658)
    assert config.uj_open.radius_km == 2.0
    assert config.ids() == ["uj_open"]


def test_uj_open_custom_values_are_stripped(tmp_path):
    _write_providers(
        tmp_path,
        "uj_open:\n"
        '  calendar: "  Moje  "\n'
        "  center: [50.06, 19.94]\n"
        "  radius_km: 3.5\n",
    )
    config = load_providers(tmp_path)
    assert config.uj_open is not None
    assert config.uj_open.calendar == "Moje"
    assert config.uj_open.center == (50.06, 19.94)
    assert config.uj_open.radius_km == 3.5


def test_uj_open_not_mapping_fails(tmp_path):
    _write_providers(tmp_path, "uj_open: [1, 2]\n")
    with pytest.raises(ValueError, match="uj_open.*mapping"):
        load_providers(tmp_path)


@pytest.mark.parametrize("bad_center", ["nowhere", "[50.0]", "[200, 19.9]"])
def test_uj_open_bad_center_fails(tmp_path, bad_center):
    _write_providers(tmp_path, f"uj_open:\n  center: {bad_center}\n")
    with pytest.raises(ValueError, match="uj_open.*center"):
        load_providers(tmp_path)


@pytest.mark.parametrize("bad_radius", ["far", "0", "-1.5"])
def test_uj_open_bad_radius_fails(tmp_path, bad_radius):
    _write_providers(tmp_path, f"uj_open:\n  radius_km: {bad_radius}\n")
    with pytest.raises(ValueError, match="uj_open.*radius_km"):
        load_providers(tmp_path)


def test_overrides_for_unknown_provider_is_empty(tmp_path):
    _write_providers(tmp_path, "uj_open: {}\n")
    config = load_providers(tmp_path)
    assert config.overrides_for("nope") == ()
    assert config.overrides_for("uj_open") == ()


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
    assert rule.date == date(2026, 12, 15)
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
