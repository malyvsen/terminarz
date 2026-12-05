import pytest
from sync.config import load_providers


def _write_providers(path, body: str):
    path.write_text(body, encoding="utf-8")


def test_parses_uafm_credentials(tmp_path):
    _write_providers(
        tmp_path / "providers.yml",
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


def test_missing_credentials_fail_fast(tmp_path):
    _write_providers(tmp_path / "providers.yml", "uafm:\n  calendar: UAFM\n")
    with pytest.raises(ValueError, match="uafm.*username"):
        load_providers(tmp_path)


def test_blank_credentials_fail_fast(tmp_path):
    _write_providers(
        tmp_path / "providers.yml",
        'uafm:\n  username: "  "\n  password: ""\n  totp_secret: "   "\n',
    )
    with pytest.raises(ValueError, match="uafm"):
        load_providers(tmp_path)


def test_individual_keys_fail_fast(tmp_path):
    base = {"username": "student1", "password": "secret", "totp_secret": "JBSW"}
    for missing in base:
        section = "\n".join(
            f"  {key}: {value}" for key, value in base.items() if key != missing
        )
        _write_providers(tmp_path / "providers.yml", f"uafm:\n{section}\n")
        with pytest.raises(ValueError, match=f"uafm.*{missing}"):
            load_providers(tmp_path)


def test_credentials_are_stripped(tmp_path):
    _write_providers(
        tmp_path / "providers.yml",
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
