"""Current login code for a provider."""

import pyotp
from providers_config import ProvidersConfig

__all__ = ["generate_code"]


def generate_code(provider: str, config: ProvidersConfig) -> str:
    supported = ", ".join(config.ids())
    if provider == "uafm":
        if config.uafm is None:
            raise ValueError(
                f"Provider 'uafm' is not configured; supported providers: {supported}"
            )
        # Same one-liner as uafm_timetable.browser._default_code; duplicated
        # here so this app does not depend on selenium/pdfplumber via
        # uafm-timetable.
        return pyotp.TOTP(config.uafm.totp_secret).now()
    raise ValueError(f"Unknown provider {provider!r}; supported providers: {supported}")
