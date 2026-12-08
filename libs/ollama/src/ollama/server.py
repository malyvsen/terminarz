"""Local Ollama server lifecycle: detect, launch, and own the runtime server."""

import logging
import subprocess
import time
import urllib.request
from collections.abc import Callable
from typing import Protocol

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_STARTUP_TIMEOUT_S",
    "OllamaMissingError",
    "Server",
    "ServerNotReadyError",
    "SpawnedProcess",
    "ensure_server",
]

DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_STARTUP_TIMEOUT_S = 30.0
_POLL_INTERVAL_S = 0.2


class OllamaMissingError(RuntimeError):
    pass


class ServerNotReadyError(RuntimeError):
    pass


class SpawnedProcess(Protocol):
    def terminate(self) -> None: ...
    def wait(self, timeout: float | None = ...) -> int: ...
    def kill(self) -> None: ...


class Server:
    """Handle to the local Ollama server.

    Only closes (terminates) servers this process spawned itself; a
    pre-existing server is left running.
    """

    def __init__(self, host: str, process: SpawnedProcess | None) -> None:
        self._host = host
        self._process = process

    @property
    def host(self) -> str:
        return self._host

    @property
    def owned(self) -> bool:
        return self._process is not None

    def close(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        logger.info("Stopping ollama server started by this run")
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()

    def __enter__(self) -> Server:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _probe(host: str) -> bool:
    try:
        with urllib.request.urlopen(  # noqa: S310
            f"{host}/api/version", timeout=5
        ) as response:
            return response.status == 200
    except Exception:
        return False


def _spawn() -> SpawnedProcess:
    try:
        return subprocess.Popen(  # noqa: S603
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        raise OllamaMissingError(
            "ollama binary not found; install Ollama and run `ollama serve`"
        ) from None


def ensure_server(
    host: str = DEFAULT_HOST,
    timeout_s: float = DEFAULT_STARTUP_TIMEOUT_S,
    spawn: Callable[[], SpawnedProcess] | None = None,
    is_ready: Callable[[], bool] | None = None,
) -> Server:
    """Return a handle to a ready server, spawning one when needed."""
    ready = is_ready or (lambda: _probe(host))
    if ready():
        logger.info("Found running ollama server at %s", host)
        return Server(host, None)
    do_spawn = spawn or _spawn
    logger.info("Starting `ollama serve`")
    try:
        process = do_spawn()
    except FileNotFoundError:
        raise OllamaMissingError(
            "ollama binary not found; install Ollama and run `ollama serve`"
        ) from None
    deadline = time.monotonic() + timeout_s
    while not ready():
        if time.monotonic() >= deadline:
            process.terminate()
            raise ServerNotReadyError(
                f"ollama server did not become ready within {timeout_s:g}s; "
                "run `ollama serve` manually and retry"
            )
        time.sleep(_POLL_INTERVAL_S)
    logger.info("Ollama server is ready")
    return Server(host, process)
