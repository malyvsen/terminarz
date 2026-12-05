"""Provider configuration from the gitignored `.state/providers.yml` file."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

DEFAULT_STATE_DIR = Path(".state")
PROVIDERS_FILENAME = "providers.yml"

__all__ = [
    "CmujConfig",
    "ProvidersConfig",
    "UafmConfig",
    "load_providers",
    "parse_date",
]


@dataclass(frozen=True)
class UafmConfig:
    username: str
    password: str
    totp_secret: str
    calendar: str = "UAFM"
    semester_start: date | None = None
    semester_end: date | None = None


@dataclass(frozen=True)
class CmujConfig:
    year: str = "IV"
    group: str = "8"
    calendar: str = "CMUJ"
    subgroup: str | None = None
    catalog: str | None = None


@dataclass(frozen=True)
class ProvidersConfig:
    uafm: UafmConfig | None = None
    cmuj: CmujConfig | None = None

    def ids(self) -> list[str]:
        found = []
        if self.uafm is not None:
            found.append("uafm")
        if self.cmuj is not None:
            found.append("cmuj")
        return found


def parse_date(raw: date | str | None, label: str = "date") -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    try:
        year, month, day = (int(part) for part in text.split("-"))
        return date(year, month, day)
    except ValueError as exc:
        raise ValueError(f"Invalid {label} {raw!r}; use YYYY-MM-DD") from exc


def _clean_credential(raw: object) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def _clean_totp_secret(raw: object) -> str | None:
    cleaned = _clean_credential(raw)
    if cleaned is None:
        return None
    return cleaned.replace(" ", "") or None


def _require_credential(section: dict, key: str, path: Path) -> str:
    cleaned = _clean_credential(section.get(key))
    if not cleaned:
        raise ValueError(f"Invalid uafm section in {path}: {key!r} is required")
    return cleaned


def _require_totp_secret(section: dict, path: Path) -> str:
    cleaned = _clean_totp_secret(section.get("totp_secret"))
    if not cleaned:
        raise ValueError(f"Invalid uafm section in {path}: 'totp_secret' is required")
    return cleaned


def load_providers(state_dir: Path | str = DEFAULT_STATE_DIR) -> ProvidersConfig:
    path = Path(state_dir) / PROVIDERS_FILENAME
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}; copy providers.example.yml to {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid providers file {path}: top level must be a mapping")
    uafm = None
    cmuj = None
    if "uafm" in raw and raw["uafm"] is not None:
        section = raw["uafm"]
        if not isinstance(section, dict):
            raise ValueError("Invalid uafm section: must be a mapping")
        uafm = UafmConfig(
            username=_require_credential(section, "username", path),
            password=_require_credential(section, "password", path),
            totp_secret=_require_totp_secret(section, path),
            calendar=str(section.get("calendar") or "UAFM"),
            semester_start=parse_date(section.get("semester_start"), "semester_start"),
            semester_end=parse_date(section.get("semester_end"), "semester_end"),
        )
    if "cmuj" in raw and raw["cmuj"] is not None:
        section = raw["cmuj"]
        if not isinstance(section, dict):
            raise ValueError("Invalid cmuj section: must be a mapping")
        if "group" not in section or section.get("group") in (None, ""):
            raise ValueError("Invalid cmuj section: group is required")
        cmuj = CmujConfig(
            year=str(section.get("year") or "IV"),
            group=str(section.get("group")),
            calendar=str(section.get("calendar") or "CMUJ"),
            subgroup=str(section["subgroup"]) if section.get("subgroup") else None,
            catalog=str(section["catalog"]) if section.get("catalog") else None,
        )
    return ProvidersConfig(uafm=uafm, cmuj=cmuj)
