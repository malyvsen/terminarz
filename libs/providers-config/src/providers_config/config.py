"""Provider configuration from the gitignored `.state/providers.yml` file."""

from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime
from datetime import time as Time
from pathlib import Path

import yaml
from schedule_types import (
    DEFAULT_OVERRIDE_KIND,
    AddRule,
    AdjustRule,
    AdjustSet,
    DropRule,
    EventMatcher,
    OverrideRule,
)
from uj_open import DEFAULT_MODEL

DEFAULT_STATE_DIR = Path(".state")
PROVIDERS_FILENAME = "providers.yml"

_WEEKDAYS = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}

_KNOWN_PROVIDERS = ("uafm", "cmuj", "uj-open")
_MATCH_KEYS = {"subject", "title", "kind", "date", "from", "to", "weekday", "start"}
_UAFM_FIELDS = (
    "username",
    "password",
    "totp_secret",
    "calendar",
    "otp_device",
    "overrides",
)
_CMUJ_FIELDS = ("subgroup", "year", "calendar", "overrides")
_UJ_OPEN_FIELDS = (
    "calendar",
    "max_duration_hours",
    "skip_paid",
    "model",
    "overrides",
)
_EVENT_FIELDS = {
    "date",
    "start",
    "end",
    "subject",
    "title",
    "kind",
    "location",
    "description",
}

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
    overrides: tuple[OverrideRule, ...] = ()


@dataclass(frozen=True)
class CmujConfig:
    subgroup: str
    year: str = "IV"
    calendar: str = "CMUJ"
    overrides: tuple[OverrideRule, ...] = ()


@dataclass(frozen=True)
class UjOpenConfig:
    calendar: str = "UJ Otwarty"
    max_duration_hours: float = 3.0
    skip_paid: bool = True
    model: str = DEFAULT_MODEL
    overrides: tuple[OverrideRule, ...] = ()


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
            found.append("uj-open")
        return found

    def overrides_for(self, provider: str) -> tuple[OverrideRule, ...]:
        section = getattr(self, _section_attr(provider), None)
        overrides = getattr(section, "overrides", ())
        return tuple(overrides)


def _section_attr(provider: str) -> str:
    return provider.replace("-", "_")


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


def _uj_open_duration(section: dict, path: Path) -> float:
    raw = section.get("max_duration_hours")
    if raw is None:
        return 3.0
    if isinstance(raw, bool) or not isinstance(raw, int | float) or raw <= 0:
        raise ValueError(
            f"Invalid uj-open section in {path}: "
            "max_duration_hours must be a positive number"
        )
    return float(raw)


def _uj_open_skip_paid(section: dict, path: Path) -> bool:
    raw = section.get("skip_paid")
    if raw is None:
        return True
    if not isinstance(raw, bool):
        raise ValueError(
            f"Invalid uj-open section in {path}: skip_paid must be true or false"
        )
    return raw


def _uj_open_model(section: dict, path: Path) -> str:
    model = str(section.get("model") or DEFAULT_MODEL).strip()
    if not model:
        raise ValueError(f"Invalid uj-open section in {path}: model must be non-empty")
    return model


def _parse_clock(raw: object, where: str) -> Time:
    if isinstance(raw, Time):
        return raw.replace(tzinfo=None)
    if not isinstance(raw, str):
        raise ValueError(f'{where}: clock {raw!r} must be quoted "HH:MM"')
    text = raw.strip()
    try:
        hour_text, minute_text = text.split(":")
        return Time(int(hour_text), int(minute_text))
    except ValueError:
        raise ValueError(f'{where}: clock {raw!r} must be "HH:MM"') from None


def _parse_day(raw: object, where: str) -> Date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, Date):
        return raw
    if isinstance(raw, str):
        try:
            return Date.fromisoformat(raw.strip())
        except ValueError:
            raise ValueError(f"{where}: date {raw!r} must be YYYY-MM-DD") from None
    raise ValueError(f"{where}: date {raw!r} must be YYYY-MM-DD")


def _non_empty_text(raw: object, key: str, where: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{where}: {key} must be a non-empty string")
    return raw.strip()


def _parse_match(raw: object, where: str) -> EventMatcher:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: match must be a mapping")
    unknown = set(raw) - _MATCH_KEYS
    if unknown:
        raise ValueError(f"{where}: unknown match key {sorted(unknown)[0]!r}")
    kwargs: dict = {}
    if raw.get("subject") is not None:
        kwargs["subject"] = _non_empty_text(raw["subject"], "subject", where)
    if raw.get("title") is not None:
        kwargs["title"] = _non_empty_text(raw["title"], "title", where)
    if raw.get("kind") is not None:
        kwargs["kind"] = _non_empty_text(raw["kind"], "kind", where)
    if raw.get("date") is not None:
        kwargs["date"] = _parse_day(raw["date"], where)
    if raw.get("from") is not None:
        kwargs["from_date"] = _parse_day(raw["from"], where)
    if raw.get("to") is not None:
        kwargs["to_date"] = _parse_day(raw["to"], where)
    if raw.get("weekday") is not None:
        name = str(raw["weekday"]).strip().casefold()
        if name not in _WEEKDAYS:
            raise ValueError(
                f"{where}: weekday {raw['weekday']!r} must be one of mon..sun"
            )
        kwargs["weekday"] = _WEEKDAYS[name]
    if raw.get("start") is not None:
        kwargs["start"] = _parse_clock(raw["start"], where)
    try:
        return EventMatcher(**kwargs)
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from None


def _parse_add(raw: object, where: str) -> AddRule:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: add must be a mapping")
    unknown = set(raw) - _EVENT_FIELDS
    if unknown:
        raise ValueError(f"{where}: unknown add key {sorted(unknown)[0]!r}")
    for key in ("date", "start", "end", "subject"):
        if raw.get(key) is None:
            raise ValueError(f"{where}: add.{key} is required")
    rule_day = _parse_day(raw["date"], where)
    start = _parse_clock(raw["start"], where)
    end = _parse_clock(raw["end"], where)
    subject = _non_empty_text(raw["subject"], "subject", where)
    title_raw = raw.get("title")
    if title_raw is not None:
        title = _non_empty_text(title_raw, "title", where)
    else:
        title = subject
    kind_raw = raw.get("kind")
    kind = (
        _non_empty_text(kind_raw, "kind", where)
        if kind_raw is not None
        else DEFAULT_OVERRIDE_KIND
    )
    location = "" if raw.get("location") is None else str(raw["location"])
    description = "" if raw.get("description") is None else str(raw["description"])
    try:
        return AddRule(
            date=rule_day,
            start=start,
            end=end,
            subject=subject,
            title=title,
            kind=kind,
            location=location,
            description=description,
        )
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from None


def _parse_set(raw: object, where: str) -> AdjustSet:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: set must be a mapping")
    unknown = set(raw) - _EVENT_FIELDS
    if unknown:
        raise ValueError(f"{where}: unknown set key {sorted(unknown)[0]!r}")
    kwargs: dict = {}
    if raw.get("date") is not None:
        kwargs["date"] = _parse_day(raw["date"], where)
    if raw.get("start") is not None:
        kwargs["start"] = _parse_clock(raw["start"], where)
    if raw.get("end") is not None:
        kwargs["end"] = _parse_clock(raw["end"], where)
    for key in ("subject", "title", "kind"):
        if raw.get(key) is not None:
            kwargs[key] = _non_empty_text(raw[key], key, where)
    for key in ("location", "description"):
        if raw.get(key) is not None:
            kwargs[key] = str(raw[key])
    try:
        return AdjustSet(**kwargs)
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from None


def _parse_overrides(
    raw: object, provider: str, path: Path
) -> tuple[OverrideRule, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(
            f"Invalid {provider} section in {path}: overrides must be a list"
        )
    rules: list[OverrideRule] = []
    for index, item in enumerate(raw):
        where = f"Invalid {provider} overrides[{index}] in {path}"
        if not isinstance(item, dict):
            raise ValueError(f"{where}: must be a mapping")
        unknown = set(item) - {"add", "match", "set", "drop"}
        if unknown:
            raise ValueError(f"{where}: unknown key {sorted(unknown)[0]!r}")
        if "add" in item:
            if "match" in item or "set" in item or "drop" in item:
                raise ValueError(
                    f"{where}: `add` cannot be combined with `match`/`set`/`drop`"
                )
            rules.append(_parse_add(item["add"], where))
        elif "match" in item:
            matcher = _parse_match(item["match"], where)
            has_set = "set" in item
            has_drop = "drop" in item
            if has_set and has_drop:
                raise ValueError(f"{where}: `set` cannot be combined with `drop`")
            if has_drop:
                if item["drop"] is not True:
                    raise ValueError(f"{where}: `drop` must be true")
                rules.append(DropRule(match=matcher))
            elif has_set:
                update = _parse_set(item["set"], where)
                try:
                    rules.append(AdjustRule(match=matcher, set=update))
                except ValueError as exc:
                    raise ValueError(f"{where}: {exc}") from None
            else:
                raise ValueError(f"{where}: `match` needs `set` or `drop`")
        else:
            if "set" in item or "drop" in item:
                raise ValueError(f"{where}: `set`/`drop` needs `match`")
            raise ValueError(f"{where}: needs `add` or `match`")
    return tuple(rules)


def _check_section_keys(
    section: dict, provider: str, valid: tuple[str, ...], path: Path
) -> None:
    unknown = set(section) - set(valid)
    if unknown:
        bad = sorted(unknown)[0]
        raise ValueError(
            f"Invalid {provider} section in {path}: unknown key {bad!r} "
            f"(valid: {', '.join(valid)})"
        )


def load_providers(state_dir: Path | str = DEFAULT_STATE_DIR) -> ProvidersConfig:
    path = Path(state_dir) / PROVIDERS_FILENAME
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}; copy providers.example.yml to {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid providers file {path}: top level must be a mapping")
    unknown_top = set(raw) - set(_KNOWN_PROVIDERS)
    if unknown_top:
        bad = sorted(unknown_top)[0]
        hint = ""
        if bad.replace("_", "-") in _KNOWN_PROVIDERS:
            hint = f" (did you mean '{bad.replace('_', '-')}'?)"
        raise ValueError(
            f"Invalid providers file {path}: unknown provider {bad!r}{hint} "
            f"(valid: {', '.join(_KNOWN_PROVIDERS)})"
        )
    uafm = None
    cmuj = None
    if "uafm" in raw and raw["uafm"] is not None:
        section = raw["uafm"]
        if not isinstance(section, dict):
            raise ValueError(f"Invalid uafm section in {path}: must be a mapping")
        _check_section_keys(section, "uafm", _UAFM_FIELDS, path)
        uafm = UafmConfig(
            username=_required_text(section, "username", path),
            password=_required_text(section, "password", path),
            totp_secret=_required_text(section, "totp_secret", path, spaceless=True),
            calendar=str(section.get("calendar") or "UAFM"),
            otp_device=_optional_text(section, "otp_device"),
            overrides=_parse_overrides(section.get("overrides"), "uafm", path),
        )
    if "cmuj" in raw and raw["cmuj"] is not None:
        section = raw["cmuj"]
        if not isinstance(section, dict):
            raise ValueError(f"Invalid cmuj section in {path}: must be a mapping")
        _check_section_keys(section, "cmuj", _CMUJ_FIELDS, path)
        subgroup = str(section.get("subgroup") or "").strip()
        if not subgroup:
            raise ValueError(f"Invalid cmuj section in {path}: subgroup is required")
        cmuj = CmujConfig(
            subgroup=subgroup,
            year=str(section.get("year") or "IV"),
            calendar=str(section.get("calendar") or "CMUJ"),
            overrides=_parse_overrides(section.get("overrides"), "cmuj", path),
        )
    uj_open = None
    if "uj-open" in raw and raw["uj-open"] is not None:
        section = raw["uj-open"]
        if not isinstance(section, dict):
            raise ValueError(f"Invalid uj-open section in {path}: must be a mapping")
        _check_section_keys(section, "uj-open", _UJ_OPEN_FIELDS, path)
        uj_open = UjOpenConfig(
            calendar=str(section.get("calendar") or "UJ Otwarty"),
            max_duration_hours=_uj_open_duration(section, path),
            skip_paid=_uj_open_skip_paid(section, path),
            model=_uj_open_model(section, path),
            overrides=_parse_overrides(section.get("overrides"), "uj-open", path),
        )
    return ProvidersConfig(uafm=uafm, cmuj=cmuj, uj_open=uj_open)
