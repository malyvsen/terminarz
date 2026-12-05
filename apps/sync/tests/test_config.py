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


def test_missing_credentials_parse_as_none(tmp_path):
    _write_providers(tmp_path / "providers.yml", "uafm:\n  calendar: UAFM\n")
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.username is None
    assert config.uafm.password is None
    assert config.uafm.totp_secret is None


def test_blank_credentials_parse_as_missing(tmp_path):
    _write_providers(
        tmp_path / "providers.yml",
        'uafm:\n  username: "  "\n  password: ""\n  totp_secret: "   "\n',
    )
    config = load_providers(tmp_path)
    assert config.uafm is not None
    assert config.uafm.username is None
    assert config.uafm.password is None
    assert config.uafm.totp_secret is None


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
