import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from ollama import (
    ModelMissingError,
    OllamaMissingError,
    ServerNotReadyError,
    complete_json,
    ensure_server,
)


class _State:
    def __init__(self) -> None:
        self.tags = {"models": [{"name": "test-model:latest"}]}
        self.generate_response = {"admission": "free"}
        self.last_generate: dict | None = None


class _Handler(BaseHTTPRequestHandler):
    state: _State = _State()

    def _send(self, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/api/version":
            self._send({"version": "0.0.0-test"})
        elif self.path == "/api/tags":
            self._send(self.state.tags)
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        if self.path != "/api/generate":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        self.state.last_generate = json.loads(self.rfile.read(length) or b"{}")
        self._send({"response": json.dumps(self.state.generate_response)})

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture()
def stub():
    state = _State()
    _Handler.state = state
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield (f"http://127.0.0.1:{server.server_port}", state)
    finally:
        server.shutdown()
        thread.join()


class _Proc:
    def __init__(self) -> None:
        self.terminated = False
        self.termination_count = 0

    def terminate(self) -> None:
        self.terminated = True
        self.termination_count += 1

    def wait(self, timeout: float | None = None) -> int:
        _ = timeout
        return 0

    def kill(self) -> None:
        self.terminated = True


def test_reuses_running_server_without_spawning(stub):
    host, _ = stub

    def _boom():
        raise AssertionError("must not spawn")

    with ensure_server(host=host, spawn=_boom) as server:
        assert not server.owned


def test_spawns_when_absent_and_owns_process():
    proc = _Proc()
    calls = {"ready": 0}

    def _flapping() -> bool:
        calls["ready"] += 1
        return calls["ready"] > 1

    server = ensure_server(is_ready=_flapping, spawn=lambda: proc)
    assert server.owned
    server.close()
    assert proc.terminated
    server.close()
    assert proc.termination_count == 1


def test_deadline_terminates_spawn():
    proc = _Proc()
    with pytest.raises(ServerNotReadyError, match="ollama serve"):
        ensure_server(is_ready=lambda: False, timeout_s=0, spawn=lambda: proc)
    assert proc.terminated


def test_missing_binary_fails_fast():
    def _missing() -> _Proc:
        raise FileNotFoundError("no ollama")

    with pytest.raises(OllamaMissingError, match="ollama serve"):
        ensure_server(is_ready=lambda: False, spawn=_missing)


def test_complete_json_uses_constrained_settings(stub):
    host, state = stub
    result = complete_json("test-model", "{}", host=host)
    assert result == {"admission": "free"}
    assert state.last_generate is not None
    assert state.last_generate["model"] == "test-model"
    assert state.last_generate["stream"] is False
    assert state.last_generate["format"] == "json"
    assert state.last_generate["think"] is False
    assert state.last_generate["options"]["temperature"] == 0


def test_complete_json_missing_model_fails_fast(stub):
    host, state = stub
    state.tags = {"models": []}
    with pytest.raises(ModelMissingError, match="ollama pull test-model"):
        complete_json("test-model", "{}", host=host)


def test_complete_json_rejects_non_json(stub):
    host, state = stub
    state.generate_response = "just text"  # type: ignore[assignment]
    with pytest.raises(ValueError, match="did not return"):
        complete_json("test-model", "{}", host=host)


def test_complete_json_unreachable_fails_fast():
    with pytest.raises(RuntimeError, match="ollama serve"):
        complete_json("test-model", "{}", host="http://127.0.0.1:1")
