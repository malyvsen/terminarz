"""Dziekanat credentials from the `uafm` section of providers.yml."""

__all__ = ["Credentials"]


class Credentials:
    def __init__(self, username: str, password: str, totp_secret: str) -> None:
        self.username = username
        self.password = password
        self.totp_secret = totp_secret
