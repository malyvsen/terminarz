"""Dziekanat credentials sourced from the environment."""

import os

USERNAME_VAR = "UAFM_USERNAME"
PASSWORD_VAR = "UAFM_PASSWORD"
TOTP_VAR = "UAFM_TOTP_SECRET"

__all__ = ["TOTP_VAR", "Credentials", "load_credentials"]


class Credentials:
    def __init__(self, username: str, password: str, totp_secret: str) -> None:
        self.username = username
        self.password = password
        self.totp_secret = totp_secret


def load_credentials(env: dict[str, str] | None = None) -> Credentials:
    source = env if env is not None else dict(os.environ)
    username = (source.get(USERNAME_VAR) or "").strip()
    if not username:
        raise ValueError(f"Missing {USERNAME_VAR}; set it in the environment")
    password = source.get(PASSWORD_VAR) or ""
    if not password:
        raise ValueError(f"Missing {PASSWORD_VAR}; set it in the environment")
    secret = (source.get(TOTP_VAR) or "").strip().replace(" ", "")
    if not secret:
        raise ValueError(f"Missing {TOTP_VAR}; set it in the environment")
    return Credentials(username, password, secret)
