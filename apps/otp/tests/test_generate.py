import pyotp
import pytest
from otp import generate_code, main
from providers_config import ProvidersConfig, UafmConfig

SECRET = "JBSWY3DPEHPK3PXP"

PROVIDERS_YML = f"""\
uafm:
  username: student1
  password: secret
  totp_secret: {SECRET}
"""


def _config() -> ProvidersConfig:
    return ProvidersConfig(
        uafm=UafmConfig(username="student1", password="secret", totp_secret=SECRET)
    )


def _write_providers(state_dir, body: str):
    (state_dir / "providers.yml").write_text(body, encoding="utf-8")


class _FixedTOTP:
    def __init__(self, seen: dict, secret: str) -> None:
        seen["secret"] = secret

    def now(self) -> str:
        return "123456"


def _fix_totp(monkeypatch: pytest.MonkeyPatch) -> dict:
    seen: dict = {}
    monkeypatch.setattr(pyotp, "TOTP", lambda secret: _FixedTOTP(seen, secret))
    return seen


def test_totp_vector():
    assert pyotp.TOTP(SECRET).at(0) == "282760"


def test_generates_current_uafm_code(monkeypatch):
    seen = _fix_totp(monkeypatch)
    assert generate_code("uafm", _config()) == "123456"
    assert seen["secret"] == SECRET


def test_missing_uafm_section_fails_fast():
    with pytest.raises(ValueError, match="uafm"):
        generate_code("uafm", ProvidersConfig())


def test_unknown_provider_lists_supported():
    with pytest.raises(ValueError, match="uafm"):
        generate_code("nope", _config())


def test_cli_defaults_to_uafm(tmp_path, capsys, monkeypatch):
    _write_providers(tmp_path, PROVIDERS_YML)
    _fix_totp(monkeypatch)
    assert main(["--state-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip() == "123456"


def test_cli_unknown_provider_fails(tmp_path, capsys):
    _write_providers(tmp_path, PROVIDERS_YML)
    assert main(["nope", "--state-dir", str(tmp_path)]) == 1
    assert "uafm" in capsys.readouterr().err
