"""Candidate selection and effective-setting capture for model evaluation.

Rules enforced here:

- The effective configuration is loaded with ``load_role_config`` so a local
  override (``config/model_roles.local.yaml``) takes precedence over the
  checked-in example. The example file is never edited by evaluation.
- A candidate is any explicitly requested, *installed* local model. It is
  mapped into the role being evaluated by building an in-memory copy of the
  effective configuration (``candidate_config``); no configuration file is
  written for this.
- Validation stays local-only: loopback-only endpoints, remote-model
  rejection, and no-download behavior are preserved (``require_installed_model``
  and ``reject_remote_model``).
- Reports receive only allowlisted effective settings (``effective_settings``);
  private configuration contents and absolute personal paths must never be
  serialized.
"""

from __future__ import annotations

import copy

from ..core.models import (
    ROOT,
    ConfigError,
    ModelNotInstalledError,
    RemoteModelRejectedError,
    fetch_installed_models,
    fetch_model_metadata,
    load_role_config,
    num_predict_for,
    reject_remote_model,
    request_json,
    require_installed_model,
    validate_role_config,
)

# Evaluation role -> configuration role key (which configured role the
# candidate plays for this evaluation).
ROLE_CONFIG_KEY: dict[str, str] = {
    "classifier": "coordinator",
    "assistant": "coordinator",
    "coding": "coder",
}

# Evaluation role -> the output-limit key used by the runtime for that role.
# The classifier uses the "classify" limit (short), specialists use the
# per-route limit.
OUTPUT_LIMIT_KEY: dict[str, str] = {
    "classifier": "classify",
    "assistant": "assistant",
    "coding": "coding",
}

# Roles evaluated against a model. receipt/clarify are deterministic (no
# model) and are not evaluated here; the production graph handles them.
EVALUATED_ROLES: tuple[str, ...] = ("classifier", "assistant", "coding")


def load_effective_config(path=None) -> dict:
    """Load and validate the effective role configuration.

    Uses ``load_role_config``: an explicit path, else the local override, else
    the checked-in example.
    """

    config = load_role_config(path)
    validate_role_config(config)
    return config


def effective_config_source(path=None) -> str:
    """Which configuration file supplied the effective settings (name only)."""

    if path is not None:
        return "custom"
    if (ROOT / "config" / "model_roles.local.yaml").is_file():
        return "local_override"
    return "example"


def candidate_config(config: dict, candidate: str, eval_role: str) -> dict:
    """In-memory config copy that maps ``candidate`` into ``eval_role``.

    Never edits the example or local override file: the override exists only
    for the lifetime of this evaluation. ``validate_role_config`` runs on the
    copy so a bad override still fails fast.
    """

    if eval_role not in ROLE_CONFIG_KEY:
        raise ConfigError(f"Role {eval_role!r} is not a model-backed evaluation role")
    override = copy.deepcopy(config)
    override["roles"] = dict(config["roles"])
    override["roles"][ROLE_CONFIG_KEY[eval_role]] = candidate
    validate_role_config(override)
    return override


def fetch_installed_details(base_url: str) -> dict[str, dict]:
    """Installed models with identity/metadata from ``/api/tags`` (read-only).

    File size is recorded as file size only - it is not runtime memory usage.
    """

    data = request_json(base_url, "/api/tags")
    details: dict[str, dict] = {}
    for model in data.get("models", []):
        name = model.get("name")
        if not name:
            continue
        model_details = model.get("details") or {}
        details[name] = {
            "digest": model.get("digest", ""),
            "file_size_bytes": model.get("size"),
            "parameter_size": model_details.get("parameter_size"),
            "quantization_level": model_details.get("quantization_level"),
            "model_context_limit": model_details.get("context_length"),
        }
    return details


def probe_candidate(
    config: dict,
    candidate: str,
    *,
    installed: dict[str, str] | None = None,
    metadata: dict | None = None,
) -> tuple[dict, dict]:
    """Require ``candidate`` to be installed and served locally (no download).

    Returns ``(installed_record, metadata)``. Raises
    ``ModelNotInstalledError`` or ``RemoteModelRejectedError``; nothing is
    downloaded and no hosted service is contacted.
    """

    if installed is None:
        installed = fetch_installed_models(config["base_url"])
    require_installed_model(installed, candidate)
    if metadata is None:
        metadata = fetch_model_metadata(config["base_url"], candidate)
    reject_remote_model(metadata, candidate)
    return {"model": candidate, "digest": installed[candidate]}, metadata


def candidate_model_info(candidate: str, installed_record: dict, metadata: dict) -> dict:
    """Sanitized identity/metadata for one candidate (allowlisted keys)."""

    info = {
        "model": candidate,
        "digest": installed_record.get("digest"),
        "parameter_size": installed_record.get("parameter_size"),
        "quantization_level": installed_record.get("quantization_level"),
        "model_context_limit": installed_record.get("model_context_limit"),
        "file_size_bytes": installed_record.get("file_size_bytes"),
    }
    capabilities = metadata.get("capabilities")
    if isinstance(capabilities, list) and capabilities:
        info["capabilities"] = [str(item) for item in capabilities]
    return info


def effective_settings(
    config: dict,
    eval_role: str,
    candidate: str,
    *,
    config_source: str,
    residency_mode: str,
) -> dict:
    """Allowlisted effective settings actually used for this evaluation.

    Only these keys are recorded; the full configuration (which may contain
    anything) is never serialized.
    """

    execution = config.get("execution") or {}
    return {
        "role": eval_role,
        "model": candidate,
        "role_config_key": ROLE_CONFIG_KEY[eval_role],
        "output_limit_tokens": num_predict_for(
            config, OUTPUT_LIMIT_KEY[eval_role]
        ),
        "context_limit_tokens": execution.get("num_ctx"),
        "temperature": execution.get("temperature"),
        "keep_alive_seconds": execution.get("keep_alive"),
        "think": False,  # reasoning() disabled in build_chat_model
        "parallel_model_calls": execution.get("parallel_model_calls"),
        "config_source": config_source,
        "residency_mode": residency_mode,
    }


def _value_contains(value, needle: str) -> bool:
    if isinstance(value, dict):
        return any(_value_contains(v, needle) for v in value.values())
    if isinstance(value, list):
        return any(_value_contains(v, needle) for v in value)
    if isinstance(value, str):
        return needle in value
    return False


def assert_no_path_leak(report: dict, needle: str) -> None:
    """Test/verification helper: fail when ``needle`` appears in a report.

    Used to guarantee that absolute personal paths (e.g. a configuration path)
    and other private strings never reach serialized reports.
    """

    if _value_contains(report, needle):
        raise ValueError(f"Report leaks protected value {needle!r}")


__all__ = [
    "EVALUATED_ROLES",
    "OUTPUT_LIMIT_KEY",
    "ROLE_CONFIG_KEY",
    "assert_no_path_leak",
    "candidate_config",
    "candidate_model_info",
    "effective_config_source",
    "effective_settings",
    "fetch_installed_details",
    "load_effective_config",
    "probe_candidate",
]
