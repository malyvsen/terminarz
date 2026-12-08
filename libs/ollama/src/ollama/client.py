"""JSON completion against the local Ollama generate API (stdlib only)."""

import json
import logging
import urllib.request

from .server import DEFAULT_HOST

logger = logging.getLogger(__name__)

__all__ = ["ModelMissingError", "complete_json"]

_GENERATE_TIMEOUT_S = 180.0
_TAGS_TIMEOUT_S = 30.0


class ModelMissingError(RuntimeError):
    pass


def _post(host: str, path: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{host}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=_GENERATE_TIMEOUT_S) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def _get(host: str, path: str) -> dict:
    with urllib.request.urlopen(f"{host}{path}", timeout=_TAGS_TIMEOUT_S) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def _known_models(host: str) -> set[str]:
    try:
        tags = _get(host, "/api/tags")
    except Exception as exc:
        raise RuntimeError(
            f"Ollama server at {host} is unreachable; run `ollama serve`"
        ) from exc
    models = tags.get("models", [])
    if not isinstance(models, list):
        return set()
    return {
        str(item.get("name", ""))
        for item in models
        if isinstance(item, dict) and item.get("name")
    }


def complete_json(model: str, prompt: str, host: str = DEFAULT_HOST) -> dict:
    """Complete `prompt` as JSON with the probed constrained settings."""
    known = _known_models(host)
    if model not in known and f"{model}:latest" not in known:
        raise ModelMissingError(
            f"ollama model {model!r} is not available; run `ollama pull {model}`"
        )
    try:
        payload = _post(
            host,
            "/api/generate",
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "think": False,
                "options": {"temperature": 0},
            },
        )
    except Exception as exc:
        raise RuntimeError(
            f"Ollama completion failed for model {model!r}; run `ollama serve`"
        ) from exc
    raw = payload.get("response", "")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError, TypeError:
        raise ValueError(f"Ollama model {model!r} did not return JSON") from None
    if not isinstance(parsed, dict):
        raise ValueError(f"Ollama model {model!r} did not return a JSON object")
    return parsed
