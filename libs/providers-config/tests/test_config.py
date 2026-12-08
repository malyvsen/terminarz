import pytest
from providers_config import load_providers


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
