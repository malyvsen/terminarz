import pytest
from providers_config import UjOpenConfig, load_providers
from schedule_types import DropRule


def _write_providers(state_dir, body: str):
    (state_dir / "providers.yml").write_text(body, encoding="utf-8")


def test_uj_open_defaults(tmp_path):
    _write_providers(tmp_path, "uj-open: {}\n")
    config = load_providers(tmp_path)
    assert config.uj_open == UjOpenConfig()
    assert config.uj_open is not None
    assert config.uj_open.calendar == "UJ Otwarty"
    assert config.uj_open.max_duration_hours == 3.0
    assert config.uj_open.skip_paid is True
    assert config.uj_open.model == "qwen3.8:27b"
    assert config.ids() == ["uj-open"]
    assert config.overrides_for("uj-open") == ()


def test_uj_open_custom_values(tmp_path):
    _write_providers(
        tmp_path,
        "uj-open:\n"
        "  calendar: Custom\n"
        "  max_duration_hours: 2.5\n"
        "  skip_paid: false\n"
        "  model: other:1b\n",
    )
    config = load_providers(tmp_path)
    assert config.uj_open is not None
    assert config.uj_open.calendar == "Custom"
    assert config.uj_open.max_duration_hours == 2.5
    assert config.uj_open.skip_paid is False
    assert config.uj_open.model == "other:1b"


@pytest.mark.parametrize("value", ["0", "-1", '"three"', "true"])
def test_uj_open_bad_duration_fails_fast(tmp_path, value):
    _write_providers(tmp_path, f"uj-open:\n  max_duration_hours: {value}\n")
    with pytest.raises(ValueError, match=r"uj-open.*max_duration_hours"):
        load_providers(tmp_path)


@pytest.mark.parametrize("value", ['"yes"', "1"])
def test_uj_open_bad_skip_paid_fails_fast(tmp_path, value):
    _write_providers(tmp_path, f"uj-open:\n  skip_paid: {value}\n")
    with pytest.raises(ValueError, match=r"uj-open.*skip_paid"):
        load_providers(tmp_path)


def test_uj_open_overrides_use_hyphen_id(tmp_path):
    _write_providers(
        tmp_path,
        "uj-open:\n"
        "  overrides:\n"
        "    - match:\n"
        "        subject: emisja\n"
        "      drop: true\n",
    )
    config = load_providers(tmp_path)
    (rule,) = config.overrides_for("uj-open")
    assert isinstance(rule, DropRule)
    assert rule.match.subject == "emisja"


def test_uj_open_non_mapping_fails_fast(tmp_path):
    _write_providers(tmp_path, "uj-open: []\n")
    with pytest.raises(ValueError, match=r"uj-open.*mapping"):
        load_providers(tmp_path)


def test_stale_underscore_key_fails_fast(tmp_path):
    _write_providers(
        tmp_path,
        "uj_open:\n  calendar: Otwarte wykłady UJ\n  center: Kraków\n  radius_km: 10\n",
    )
    with pytest.raises(ValueError, match=r"uj_open.*uj-open"):
        load_providers(tmp_path)


@pytest.mark.parametrize("key", ["center", "radius_km", "group"])
def test_uj_open_unknown_section_key_fails_fast(tmp_path, key):
    _write_providers(tmp_path, f"uj-open:\n  {key}: 1\n")
    with pytest.raises(ValueError, match=key):
        load_providers(tmp_path)
