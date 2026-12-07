"""Validated loading of local Ollama role models.

This module is read-only with respect to model storage and remote services:
it never downloads models, never falls back to a hosted provider, and never
follows redirects or proxies. Its ``validate_role_config`` is the single
source of role-configuration validation, reused by the workflow CLI.

The inference clients (synchronous and asynchronous) are built with
environment-derived proxies disabled and finite connect/read timeouts; a
failed request raises ``InferenceError`` with no fallback and no automatic
retry.

Configuration files are JSON-compatible (the repository avoids extra YAML
dependencies), so they are parsed with ``json.loads``.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from langchain_ollama import ChatOllama

from .paths import PROJECT_ROOT

ROOT = PROJECT_ROOT
DEFAULT_CONFIG_PATHS = (
    ROOT / "config" / "model_roles.local.yaml",
    ROOT / "config" / "model_roles.example.yaml",
)

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_CONNECT_TIMEOUT_SECONDS = 10
DEFAULT_READ_TIMEOUT_SECONDS = 300
DEFAULT_NUM_PREDICT = 256


class LocalModelError(Exception):
    """Base error for local model loading."""


class ConfigError(LocalModelError):
    """The role configuration is unsupported."""


class ModelNotInstalledError(LocalModelError):
    """A configured model is not installed locally; nothing was downloaded."""


class RemoteModelRejectedError(LocalModelError):
    """The configured model is served remotely and is therefore rejected."""


class InferenceError(LocalModelError):
    """Local inference failed (timeout, connection, or other transport error).

    No cloud fallback and no automatic retry happen; the caller must decide
    whether to retry explicitly.
    """


class IncompleteResultError(InferenceError):
    """A response was cut off by the per-role output limit.

    ``partial_reply`` carries the truncated message so callers can display or
    log it, but an incomplete result is never treated as a completed stage.
    """

    def __init__(self, message: str, partial_reply: object | None = None):
        super().__init__(message)
        self.partial_reply = partial_reply


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Redirects are forbidden for local inference")


def _no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _NoRedirect(),
    )


def load_role_config(path: Path | None = None) -> dict:
    """Load the first existing role configuration.

    ``config/model_roles.local.yaml`` overrides the checked-in example when
    present. Raises ``ConfigError`` when no candidate exists or the file is
    not parseable.
    """

    candidates = [path] if path is not None else DEFAULT_CONFIG_PATHS
    for candidate in candidates:
        if candidate.is_file():
            try:
                config = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                raise ConfigError(
                    f"Cannot parse role config {candidate}: {type(error).__name__}"
                ) from error
            return config
    searched = ", ".join(str(candidate) for candidate in candidates)
    raise ConfigError(f"No role configuration found (tried: {searched})")


def validate_role_config(config: dict) -> None:
    """Reject every configuration that is not local, sequential Ollama."""

    provider = config.get("provider")
    if provider != "ollama":
        raise ConfigError("Only local Ollama is supported (provider must be 'ollama')")

    base_url = config.get("base_url")
    endpoint = urlsplit(base_url or "")
    if endpoint.scheme != "http" or endpoint.hostname not in LOOPBACK_HOSTS:
        raise ConfigError("Only loopback HTTP Ollama endpoints are allowed")
    if (
        endpoint.username
        or endpoint.password
        or endpoint.query
        or endpoint.fragment
        or endpoint.path not in {"", "/"}
    ):
        raise ConfigError("Endpoint must be a plain loopback origin")

    if config.get("cloud_fallback") is not False:
        raise ConfigError("Only local Ollama without cloud fallback is supported")

    execution = config.get("execution") or {}
    if execution.get("parallel_model_calls") != 1:
        raise ConfigError("Initial workflow requires sequential model calls")

    for key in ("connect_timeout_seconds", "read_timeout_seconds"):
        value = execution.get(key)
        if value is not None and (
            not isinstance(value, (int, float)) or value <= 0
        ):
            raise ConfigError(f"{key} must be a positive number")
    role_limits = execution.get("role_num_predict") or {}
    if role_limits and any(
        not isinstance(value, int) or value <= 0
        for value in role_limits.values()
    ):
        raise ConfigError("role_num_predict values must be positive integers")

    roles = config.get("roles") or {}
    if not roles:
        raise ConfigError("At least one model role is required")
    evaluation_models = config.get("evaluation_models") or []
    models = list(roles.values()) + list(evaluation_models)
    if not models or any(
        not isinstance(model, str) or not model.strip() or "cloud" in model.lower()
        for model in models
    ):
        raise ConfigError("Model IDs must be nonempty local model names")


def request_json(base_url: str, path: str, *, timeout: int = REQUEST_TIMEOUT_SECONDS) -> dict:
    """Read-only JSON request against a local Ollama endpoint."""

    opener = _no_proxy_opener()
    request = urllib.request.Request(
        base_url.rstrip("/") + path,
        headers={"Content-Type": "application/json"},
    )
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def fetch_installed_models(base_url: str) -> dict[str, str]:
    """Return installed model names to digests (``/api/tags``)."""

    data = request_json(base_url, "/api/tags")
    return {
        model.get("name"): model.get("digest", "")
        for model in data.get("models", [])
        if model.get("name")
    }


def fetch_model_metadata(base_url: str, model_name: str) -> dict:
    """Return local metadata for one model (``/api/show``), never downloading."""

    body = json.dumps({"model": model_name}).encode("utf-8")
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/show",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    opener = _no_proxy_opener()
    with opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.load(response)


def require_installed_model(installed: dict[str, str], model_name: str) -> None:
    """Raise when ``model_name`` is not in the local installation map."""

    if model_name not in installed:
        raise ModelNotInstalledError(
            f"Model {model_name!r} is not installed locally; no download was "
            "attempted. Install it with Ollama locally, then retry."
        )


def reject_remote_model(metadata: dict, model_name: str) -> None:
    """Raise when the local endpoint reports a remotely served model."""

    if metadata.get("remote_model") or metadata.get("remote_host"):
        raise RemoteModelRejectedError(
            f"Model {model_name!r} is served remotely and is not allowed."
        )


def ensure_model_installed(
    config: dict,
    model_name: str,
    *,
    installed: dict[str, str] | None = None,
    metadata: dict | None = None,
) -> dict[str, str]:
    """Require ``model_name`` to be installed and served locally.

    ``installed`` and ``metadata`` may be injected (e.g. from tests); when
    omitted they are fetched from loopback ``/api/tags`` and ``/api/show``.
    Raises without ever downloading.
    """

    validate_role_config(config)
    if installed is None:
        installed = fetch_installed_models(config["base_url"])
    require_installed_model(installed, model_name)
    if metadata is None:
        metadata = fetch_model_metadata(config["base_url"], model_name)
    reject_remote_model(metadata, model_name)
    return {model_name: installed[model_name]}


def client_timeout(config: dict) -> httpx.Timeout:
    """Finite httpx timeout from configuration (connect/read/write/pool)."""

    execution = config.get("execution") or {}
    connect = float(
        execution.get("connect_timeout_seconds", DEFAULT_CONNECT_TIMEOUT_SECONDS)
    )
    read = float(
        execution.get("read_timeout_seconds", DEFAULT_READ_TIMEOUT_SECONDS)
    )
    return httpx.Timeout(connect=connect, read=read, write=read, pool=connect)


def num_predict_for(config: dict, role: str) -> int:
    """Per-role output limit with a universal fallback."""

    execution = config.get("execution") or {}
    limits = execution.get("role_num_predict") or {}
    return int(limits.get(role, execution.get("num_predict", DEFAULT_NUM_PREDICT)))


def build_chat_model(
    config: dict,
    model_name: str,
    *,
    installed: dict[str, str] | None = None,
    metadata: dict | None = None,
    num_predict: int | None = None,
) -> ChatOllama:
    """Build a configured local ``ChatOllama`` for one model.

    Validation and installation checks happen before the model is created, so
    a bad configuration or missing model fails fast and no inference class is
    constructed for it. Both the synchronous and asynchronous clients disable
    environment proxies, forbid redirects, and use finite timeouts.
    """

    ensure_model_installed(config, model_name, installed=installed, metadata=metadata)
    execution = config["execution"]
    if num_predict is None:
        num_predict = execution.get("num_predict", DEFAULT_NUM_PREDICT)
    return ChatOllama(
        model=model_name,
        base_url=config["base_url"],
        temperature=execution.get("temperature", 0),
        num_ctx=execution.get("num_ctx", 4096),
        keep_alive=execution.get("keep_alive", 0),
        num_predict=num_predict,
        # Qwen3 reasons by default; disable to avoid consuming the output
        # budget on reasoning (measured: think=null -> ~300-350 eval tokens
        # before any answer). The synthetic harness uses think=False.
        reasoning=False,
        # The ollama-python client defaults to following redirects and
        # trusting environment proxies; local-only inference forbids both.
        # client_kwargs apply to the sync client and merge into the async
        # client as well.
        client_kwargs={
            "follow_redirects": False,
            "trust_env": False,
            "timeout": client_timeout(config),
        },
    )


def create_role_models(
    config: dict,
    *,
    installed: dict[str, str] | None = None,
    metadata: dict | None = None,
) -> dict[str, ChatOllama]:
    """Build one validated model per configured role."""

    validate_role_config(config)
    return {
        role: build_chat_model(config, model_name, installed=installed, metadata=metadata)
        for role, model_name in config["roles"].items()
    }
