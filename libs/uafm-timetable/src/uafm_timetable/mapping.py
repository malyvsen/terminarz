"""Text normalization and teaching-form tokens for the group grid."""

import re

__all__ = [
    "FORM_TOKENS",
    "normalize_text",
]


def normalize_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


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
