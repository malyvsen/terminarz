"""Dziekanat login credentials."""

from dataclasses import dataclass

__all__ = ["Credentials"]


@dataclass(frozen=True)
class Credentials:
    username: str
    password: str
    totp_secret: str
    otp_device: str | None = None
