"""Provider configuration from the gitignored `.state/providers.yml` file."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_STATE_DIR = Path(".state")
PROVIDERS_FILENAME = "providers.yml"

__all__ = [
    "DEFAULT_STATE_DIR",
    "CmujConfig",
    "ProvidersConfig",
    "UafmConfig",
    "UjOpenConfig",
    "load_providers",
]


@dataclass(frozen=True)
class UafmConfig:
    username: str
    password: str
    totp_secret: str
    calendar: str = "UAFM"
    otp_device: str | None = None


@dataclass(frozen=True)
class CmujConfig:
    subgroup: str
    year: str = "IV"
    calendar: str = "CMUJ"


DEFAULT_UJ_OPEN_CALENDAR = "Otwarte wykłady UJ"
DEFAULT_UJ_OPEN_CENTER = (50.06143, 19.93658)
DEFAULT_UJ_OPEN_RADIUS_KM = 2.0


@dataclass(frozen=True)
class UjOpenConfig:
    calendar: str = DEFAULT_UJ_OPEN_CALENDAR
    center: tuple[float, float] = DEFAULT_UJ_OPEN_CENTER
    radius_km: float = DEFAULT_UJ_OPEN_RADIUS_KM


@dataclass(frozen=True)
class ProvidersConfig:
    uafm: UafmConfig | None = None
    cmuj: CmujConfig | None = None
    uj_open: UjOpenConfig | None = None

    def ids(self) -> list[str]:
        found = []
        if self.uafm is not None:
            found.append("uafm")
        if self.cmuj is not None:
            found.append("cmuj")
        if self.uj_open is not None:
            found.append("uj_open")
        return found


def _required_text(section: dict, key: str, path: Path, *, spaceless=False) -> str:
    text = str(section.get(key) or "").strip()
    if spaceless:
        text = text.replace(" ", "")
    if not text:
        raise ValueError(f"Invalid uafm section in {path}: {key!r} is required")
    return text


def _optional_text(section: dict, key: str) -> str | None:
    text = str(section.get(key) or "").strip()
    return text or None


def _uj_open_calendar(section: dict) -> str:
    text = str(section.get("calendar") or DEFAULT_UJ_OPEN_CALENDAR).strip()
    return text or DEFAULT_UJ_OPEN_CALENDAR


def _uj_open_center(section: dict) -> tuple[float, float]:
    if section.get("center") is None:
        return DEFAULT_UJ_OPEN_CENTER
    raw_center = section["center"]
    lat: Any = None
    lon: Any = None
    if isinstance(raw_center, dict):
        lat = raw_center.get("lat", raw_center.get("latitude"))
        lon = raw_center.get("lon", raw_center.get("longitude"))
    elif isinstance(raw_center, (list, tuple)):
        if len(raw_center) == 2:
            lat, lon = raw_center
    elif isinstance(raw_center, str):
        parts = raw_center.replace(";", ",").split(",")
        if len(parts) == 2:
            lat, lon = (part.strip() for part in parts)
    if lat is None or lon is None:
        raise ValueError("Invalid uj_open section: center must be [lat, lon]")
    try:
        center = (float(lat), float(lon))
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid uj_open section: center must be [lat, lon]") from exc
    if not (-90 <= center[0] <= 90 and -180 <= center[1] <= 180):
        raise ValueError("Invalid uj_open section: center out of range")
    return center


def _uj_open_radius(section: dict) -> float:
    if section.get("radius_km") is None:
        return DEFAULT_UJ_OPEN_RADIUS_KM
    try:
        radius = float(section["radius_km"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid uj_open section: radius_km must be a number") from exc
    if not radius > 0:
        raise ValueError("Invalid uj_open section: radius_km must be positive")
    return radius


def load_providers(state_dir: Path | str = DEFAULT_STATE_DIR) -> ProvidersConfig:
    path = Path(state_dir) / PROVIDERS_FILENAME
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}; copy providers.example.yml to {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid providers file {path}: top level must be a mapping")
    uafm = None
    cmuj = None
    uj_open = None
    if "uafm" in raw and raw["uafm"] is not None:
        section = raw["uafm"]
        if not isinstance(section, dict):
            raise ValueError("Invalid uafm section: must be a mapping")
        uafm = UafmConfig(
            username=_required_text(section, "username", path),
            password=_required_text(section, "password", path),
            totp_secret=_required_text(section, "totp_secret", path, spaceless=True),
            calendar=str(section.get("calendar") or "UAFM"),
            otp_device=_optional_text(section, "otp_device"),
        )
    if "cmuj" in raw and raw["cmuj"] is not None:
        section = raw["cmuj"]
        if not isinstance(section, dict):
            raise ValueError("Invalid cmuj section: must be a mapping")
        subgroup = str(section.get("subgroup") or "").strip()
        if not subgroup:
            raise ValueError("Invalid cmuj section: subgroup is required")
        cmuj = CmujConfig(
            subgroup=subgroup,
            year=str(section.get("year") or "IV"),
            calendar=str(section.get("calendar") or "CMUJ"),
        )
    if "uj_open" in raw and raw["uj_open"] is not None:
        section = raw["uj_open"]
        if not isinstance(section, dict):
            raise ValueError("Invalid uj_open section: must be a mapping")
        uj_open = UjOpenConfig(
            calendar=_uj_open_calendar(section),
            center=_uj_open_center(section),
            radius_km=_uj_open_radius(section),
        )
    return ProvidersConfig(uafm=uafm, cmuj=cmuj, uj_open=uj_open)
