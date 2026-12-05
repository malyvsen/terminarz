import pyotp
import pytest
from otp.cli import main
from otp.core import generate_code
from providers_config import ProvidersConfig, UafmConfig


def _config() -> ProvidersConfig:
    return ProvidersConfig(
        uafm=UafmConfig(
            username="student1", password="secret", totp_secret="JBSWY3DPEHPK3PXP"
        )
    )


class _FixedTOTP:
    def __init__(self, seen: dict, secret: str) -> None:
        seen["secret"] = secret

    def now(self) -> str:
        return "123456"


def test_totp_vector():
    assert pyotp.TOTP("JBSWY3DPEHPK3PXP").at(0) == "282760"


def test_generates_current_uafm_code(monkeypatch):
    seen = {}
    monkeypatch.setattr(pyotp, "TOTP", lambda secret: _FixedTOTP(seen, secret))
    assert generate_code("uafm", _config()) == "123456"
    assert seen["secret"] == "JBSWY3DPEHPK3PXP"


def test_missing_uafm_section_fails_fast():
    with pytest.raises(ValueError, match="uafm"):
        generate_code("uafm", ProvidersConfig())


def test_unknown_provider_lists_supported():
    with pytest.raises(ValueError, match="uafm"):
        generate_code("nope", _config())


def test_cli_defaults_to_uafm(tmp_path, capsys, monkeypatch):
    (tmp_path / "providers.yml").write_text(
        "uafm:\n"
        "  username: student1\n"
        "  password: secret\n"
        "  totp_secret: JBSWY3DPEHPK3PXP\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(pyotp, "TOTP", lambda secret: _FixedTOTP({}, secret))
    assert main(["--state-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip() == "123456"


def test_cli_unknown_provider_fails(tmp_path, capsys):
    (tmp_path / "providers.yml").write_text(
        "uafm:\n"
        "  username: student1\n"
        "  password: secret\n"
        "  totp_secret: JBSWY3DPEHPK3PXP\n",
        encoding="utf-8",
    )
    assert main(["nope", "--state-dir", str(tmp_path)]) == 1
    assert "uafm" in capsys.readouterr().err
