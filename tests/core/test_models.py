"""Deterministic tests for validated local model loading.

No real Ollama service is contacted; the only network-like tests use a local
loopback HTTP server started in-process, and redirects are asserted to fail.
"""

from pathlib import Path
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from local_assistant.core.models import (
    ROOT,
    ConfigError,
    ModelNotInstalledError,
    RemoteModelRejectedError,
    build_chat_model,
    create_role_models,
    ensure_model_installed,
    fetch_installed_models,
    fetch_model_metadata,
    load_role_config,
    reject_remote_model,
    request_json,
    require_installed_model,
    validate_role_config,
)


@pytest.fixture
def base_config() -> dict:
    return {
        "schema_version": 1,
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "cloud_fallback": False,
        "execution": {
            "parallel_model_calls": 1,
            "num_ctx": 4096,
            "temperature": 0,
            "keep_alive": 0,
            "max_repair_attempts": 2,
        },
        "roles": {"coordinator": "qwen3:4b", "coder": "qwen2.5-coder:7b"},
        "evaluation_models": ["qwen3:4b", "qwen2.5-coder:7b"],
    }


def _with(base_config: dict, **overrides) -> dict:
    config = json.loads(json.dumps(base_config))
    config.update(overrides)
    return config


def test_example_config_is_valid_and_loadable() -> None:
    config = load_role_config()
    validate_role_config(config)
    assert set(config["roles"]) >= {"coordinator", "coder", "legacy_chatbot"}
    assert config["provider"] == "ollama"
    assert config["cloud_fallback"] is False


def test_load_role_config_prefers_local_override(tmp_path: Path) -> None:
    local = tmp_path / "model_roles.local.yaml"
    local.write_text(json.dumps({"schema_version": 1, "marker": "local"}), encoding="utf-8")
    assert load_role_config(local)["marker"] == "local"


def test_load_role_config_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_role_config(tmp_path / "absent.yaml")


@pytest.mark.parametrize(
    "overrides",
    [
        {"base_url": "http://api.example.com:11434"},
        {"base_url": "https://127.0.0.1:11434"},
        {"base_url": "http://user:pass@127.0.0.1:11434"},
        {"base_url": "http://127.0.0.1:11434/ollama"},
        {"base_url": "http://127.0.0.1:11434?token=secret"},
        {"base_url": "http://127.0.0.1:11434#frag"},
        {"cloud_fallback": True},
        {"execution": {"parallel_model_calls": 2}},
        {"execution": {"parallel_model_calls": 1, "connect_timeout_seconds": -1}},
        {"execution": {"parallel_model_calls": 1, "read_timeout_seconds": 0}},
        {"execution": {"parallel_model_calls": 1, "role_num_predict": {"classify": 0}}},
        {"roles": {}},
        {"roles": {"coordinator": "gpt-4o-cloud"}},
    ],
)
def test_validate_rejects_unsupported_config(base_config: dict, overrides: dict) -> None:
    with pytest.raises(ConfigError):
        validate_role_config(_with(base_config, **overrides))


def test_validate_accepts_localhost_and_ipv6_names(base_config: dict) -> None:
    validate_role_config(_with(base_config, base_url="http://localhost:11434"))
    validate_role_config(_with(base_config, base_url="http://[::1]:11434"))


def test_require_installed_model_reports_missing_without_download() -> None:
    with pytest.raises(ModelNotInstalledError) as excinfo:
        require_installed_model({"llama3.2:latest": "digest"}, "qwen3:4b")
    message = str(excinfo.value)
    assert "not installed" in message
    assert "no download" in message


def test_reject_remote_model_flags() -> None:
    with pytest.raises(RemoteModelRejectedError):
        reject_remote_model({"remote_model": "gpt-4o", "remote_host": "api.example.com"}, "qwen3:4b")
    with pytest.raises(RemoteModelRejectedError):
        reject_remote_model({"remote_model": "x"}, "qwen3:4b")


def test_ensure_model_installed_passes_local_metadata(base_config: dict) -> None:
    result = ensure_model_installed(
        base_config,
        "qwen3:4b",
        installed={"qwen3:4b": "abc123"},
        metadata={"model": "qwen3:4b"},
    )
    assert result == {"qwen3:4b": "abc123"}


def test_ensure_model_installed_rejects_remote(base_config: dict) -> None:
    with pytest.raises(RemoteModelRejectedError):
        ensure_model_installed(
            base_config,
            "qwen3:4b",
            installed={"qwen3:4b": "abc123"},
            metadata={"remote_model": "qwen3:4b", "remote_host": "10.0.0.5"},
        )


def test_build_chat_model_factory_uses_configured_settings(base_config: dict) -> None:
    model = build_chat_model(
        base_config,
        "qwen3:4b",
        installed={"qwen3:4b": "abc123"},
        metadata={"model": "qwen3:4b"},
    )
    assert model.model == "qwen3:4b"
    assert model.temperature == 0
    assert model.num_ctx == 4096
    assert model.keep_alive in {0, "0"}
    assert model.num_predict == 256
    assert model.reasoning is False
    assert model._client._client.follow_redirects is False
    assert model._client._client.trust_env is False
    assert model._client._client.timeout.connect == 10
    assert model._client._client.timeout.read == 300
    # The same client kwargs must reach the asynchronous client too.
    assert model._async_client._client.follow_redirects is False
    assert model._async_client._client.trust_env is False
    assert model._async_client._client.timeout.connect == 10
    assert model._async_client._client.timeout.read == 300


def test_build_chat_model_honors_configured_num_predict(base_config: dict) -> None:
    config = _with(base_config, execution={**base_config["execution"], "num_predict": 64})
    model = build_chat_model(
        config,
        "qwen3:4b",
        installed={"qwen3:4b": "abc123"},
        metadata={"model": "qwen3:4b"},
    )
    assert model.num_predict == 64
    explicit = build_chat_model(
        config,
        "qwen3:4b",
        installed={"qwen3:4b": "abc123"},
        metadata={"model": "qwen3:4b"},
        num_predict=128,
    )
    assert explicit.num_predict == 128


def test_build_chat_model_applies_configured_timeouts(base_config: dict) -> None:
    config = _with(
        base_config,
        execution={
            **base_config["execution"],
            "connect_timeout_seconds": 5,
            "read_timeout_seconds": 60,
        },
    )
    model = build_chat_model(
        config,
        "qwen3:4b",
        installed={"qwen3:4b": "abc123"},
        metadata={"model": "qwen3:4b"},
    )
    assert model._client._client.timeout.connect == 5
    assert model._client._client.timeout.read == 60
    assert model._async_client._client.timeout.connect == 5
    assert model._async_client._client.timeout.read == 60


def test_create_role_models_builds_one_validated_model_per_role(base_config: dict) -> None:
    models = create_role_models(
        base_config,
        installed={"qwen3:4b": "a", "qwen2.5-coder:7b": "b"},
        metadata={"model": "dummy"},
    )
    assert set(models) == {"coordinator", "coder"}
    assert models["coordinator"].model == "qwen3:4b"
    assert models["coder"].model == "qwen2.5-coder:7b"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._json(200, {"models": [{"name": "llama3.2:latest", "digest": "d1"}]})
        elif self.path == "/removed":
            self._json(200, {"models": []})
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "http://api.example.com/evil")
            self.end_headers()
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/show":
            self._json(200, {"model": "llama3.2:latest", "details": {"size": 100}})
        else:
            self._json(404, {"error": "not found"})


@pytest.fixture
def local_endpoint():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_fetch_installed_models_is_read_only(local_endpoint: str) -> None:
    installed = fetch_installed_models(local_endpoint)
    assert installed == {"llama3.2:latest": "d1"}


def test_fetch_model_metadata_via_show(local_endpoint: str) -> None:
    metadata = fetch_model_metadata(local_endpoint, "llama3.2:latest")
    assert metadata["model"] == "llama3.2:latest"


def test_redirects_are_forbidden(local_endpoint: str) -> None:
    with pytest.raises(ValueError):
        request_json(local_endpoint, "/redirect")


def test_ensure_model_installed_uses_live_endpoint(local_endpoint: str) -> None:
    config = {
        "schema_version": 1,
        "provider": "ollama",
        "base_url": local_endpoint,
        "cloud_fallback": False,
        "execution": {"parallel_model_calls": 1, "num_ctx": 4096, "temperature": 0, "keep_alive": 0},
        "roles": {"coordinator": "llama3.2:latest"},
        "evaluation_models": ["llama3.2:latest"],
    }
    assert ensure_model_installed(config, "llama3.2:latest") == {
        "llama3.2:latest": "d1"
    }


def test_example_config_file_matches_repository() -> None:
    config_path = ROOT / "config" / "model_roles.example.yaml"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    validate_role_config(config)


class _CaptureHandler(BaseHTTPRequestHandler):
    captured = {}

    def log_message(self, *args):
        pass

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json(200, {"models": [{"name": "qwen3:4b", "digest": "d"}]})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        _CaptureHandler.captured = json.loads(self.rfile.read(length))
        self._json(200, {
            "model": "qwen3:4b",
            "message": {"role": "assistant", "content": '{"route": "assistant"}'},
            "done": True, "done_reason": "stop",
            "total_duration": 1, "load_duration": 1, "prompt_eval_count": 1,
            "prompt_eval_duration": 1, "eval_count": 1, "eval_duration": 1,
        })


def test_real_classifier_sends_hardened_short_request(base_config: dict) -> None:
    _CaptureHandler.captured = {}
    server = HTTPServer(("127.0.0.1", 0), _CaptureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        from langchain_core.messages import HumanMessage

        from local_assistant.core.routing import LocalClassifier

        endpoint = f"http://127.0.0.1:{server.server_address[1]}"
        config = _with(
            base_config,
            base_url=endpoint,
            execution={
                **base_config["execution"],
                "role_num_predict": {"classify": 64, "assistant": 512, "coding": 1024},
            },
        )
        classifier = LocalClassifier(config)
        decision = classifier.classify("hi", [HumanMessage(content="hi")])
        assert decision.route == "assistant"
        body = _CaptureHandler.captured
        assert body["think"] is False
        assert body["options"]["num_predict"] == 64
        assert body["options"]["num_ctx"] == 4096
        assert body["keep_alive"] == 0.0
        assert body["format"] is not None
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _SlowHandler(BaseHTTPRequestHandler):
    """Responds to /api/tags and /api/show fast, but /api/chat delays."""

    requests = 0

    def log_message(self, *args):
        pass

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json(200, {"models": [{"name": "qwen3:4b", "digest": "d"}]})

    def do_POST(self):
        _SlowHandler.requests += 1
        import time

        time.sleep(3)
        self._json(200, {"models": []})


def test_inference_client_read_timeout_is_finite_and_does_not_retry(base_config: dict) -> None:
    _SlowHandler.requests = 0
    server = HTTPServer(("127.0.0.1", 0), _SlowHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        endpoint = f"http://127.0.0.1:{server.server_address[1]}"
        config = _with(
            base_config,
            base_url=endpoint,
            execution={
                **base_config["execution"],
                "connect_timeout_seconds": 2,
                "read_timeout_seconds": 1,
            },
        )
        import time as time_mod
        from langchain_core.messages import HumanMessage, SystemMessage

        started = time_mod.perf_counter()
        model = build_chat_model(
            config,
            "qwen3:4b",
            installed={"qwen3:4b": "d"},
            metadata={},
        )
        with pytest.raises(httpx.ReadTimeout):
            model.invoke(
                [
                    SystemMessage(content="classify"),
                    HumanMessage(content="synthetic"),
                ]
            )
        elapsed = time_mod.perf_counter() - started
        # Finite: the read timeout (1s) fired, not an indefinite hang.
        assert elapsed < 6
        # No uncontrolled retry: exactly one request reached the server.
        assert _SlowHandler.requests == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
