"""Text normalization: room canonicalization and subject suffix cleanup."""

import re

FORM_TOKENS = {
    "war",
    "warsztat",
    "wyk",
    "wykład",
    "wyklad",
    "ćw",
    "cw",
    "ćwiczenia",
    "cwiczenia",
    "kon",
    "konwersatorium",
    "lab",
    "laboratorium",
    "sem",
    "seminarium",
    "lek",
    "lektorat",
    "proj",
    "projekt",
}

_TRAILING_PAREN_KIND = re.compile(
    r"\s*[\(\[]\s*(war|wyk\w*|ćw|cw|kon\w*|lab\w*|sem\w*|lek\w*|proj\w*)\s*[\)\]]\s*$",
    re.IGNORECASE,
)
_TRAILING_DASH_KIND = re.compile(
    r"\s*[-–—:]\s*(war|wyk\w*|ćw|cw|kon\w*|lab\w*|sem\w*)\s*$",
    re.IGNORECASE,
)

__all__ = [
    "canonicalize_room",
    "clean_subject",
    "normalize_groups",
    "normalize_text",
]


def normalize_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_groups(raw: str | None) -> str:
    spaced = normalize_text(raw)
    if not spaced:
        return ""
    parts = [re.sub(r"\s+", "", part.strip()) for part in spaced.split(",")]
    return ", ".join(part for part in parts if part)


def canonicalize_room(raw: str | None) -> str:
    return normalize_text(raw)


def clean_subject(raw: str | None, form: str = "") -> str:
    subject = normalize_text(raw)
    subject = _TRAILING_PAREN_KIND.sub("", subject).strip()
    subject = _TRAILING_DASH_KIND.sub("", subject).strip()
    token = normalize_text(form).lower().rstrip(".")
    if token and token in FORM_TOKENS:
        pattern = re.compile(rf"\s+{re.escape(token)}\.?$", re.IGNORECASE)
        subject = pattern.sub("", subject).strip()
    return subject
