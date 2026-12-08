import pytest
from providers_config import UjOpenConfig, load_providers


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
