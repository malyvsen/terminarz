"""Detect, launch, and own the local Ollama server plus JSON completion."""

from .client import ModelMissingError, complete_json
from .server import (
    DEFAULT_HOST,
    DEFAULT_STARTUP_TIMEOUT_S,
    OllamaMissingError,
    Server,
    ServerNotReadyError,
    SpawnedProcess,
    ensure_server,
)

__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_STARTUP_TIMEOUT_S",
    "ModelMissingError",
    "OllamaMissingError",
    "Server",
    "ServerNotReadyError",
    "SpawnedProcess",
    "complete_json",
    "ensure_server",
]
