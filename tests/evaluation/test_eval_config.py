"""Deterministic tests: candidate selection, local-config overrides,
effective-setting metadata, and report sanitization.

No real Ollama service is contacted; every request goes to the in-process
loopback fake (synthetic responses only).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_assistant.core.models import ConfigError
from local_assistant.evaluation import config as eval_config
from local_assistant.evaluation.config import (
    candidate_config,
    effective_config_source,
    load_effective_config,
)
from local_assistant.evaluation.harness import CaseError, load_cases, run_evaluation
from local_assistant.core.paths import PROJECT_ROOT


def base_config(endpoint: str) -> dict:
    return {
        "schema_version": 1,
        "provider": "ollama",
        "base_url": endpoint,
        "cloud_fallback": False,
        "execution": {
            "parallel_model_calls": 1,
            "num_ctx": 4096,
            "temperature": 0,
            "keep_alive": 0,
            "num_predict": 256,
            "connect_timeout_seconds": 10,
            "read_timeout_seconds": 30,
            "role_num_predict": {"classify": 64, "assistant": 512, "coding": 1024},
        },
        "roles": {
            "coordinator": "qwen3:4b",
            "coder": "qwen2.5-coder:7b",
            "reviewer": "qwen3:4b",
        },
        "evaluation_models": ["qwen3:4b", "qwen2.5-coder:7b"],
    }


def write_cases(tmp_path: Path, cases: list[dict]) -> Path:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    return path


CASES = [
    {
        "id": "c1",
        "category": "routing_unambiguous",
        "role": "classifier",
        "prompt": "Add a unit test.",
        "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
    },
    {
        "id": "c2",
        "category": "coding_diagnosis",
        "role": "coding",
        "prompt": "Diagnose.",
        "checks": [{"type": "contains_any", "values": ["none", "new list"]}],
    },
]


def test_harness_uses_load_role_config_local_override(
    fake_ollama, tmp_path, monkeypatch
) -> None:
    state, endpoint = fake_ollama
    override = base_config(endpoint)
    override["execution"]["temperature"] = 0.25
    override["execution"]["keep_alive"] = 90.0
    override["execution"]["read_timeout_seconds"] = 30
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: override)
    cases_path = write_cases(tmp_path, CASES)
    output = tmp_path / "out.json"
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=cases_path,
        output_path=output,
    )
    chat_bodies = [body for path, body in state.requests if path == "/api/chat"]
    assert len(chat_bodies) == 1
    options = chat_bodies[0]["options"]
    assert options["temperature"] == 0.25
    assert chat_bodies[0]["keep_alive"] == 90.0
    assert options["num_ctx"] == 4096
    assert options["num_predict"] == 64
    # Local override was honored without touching the example file.
    example = (PROJECT_ROOT / "config" / "model_roles.example.yaml").read_text(encoding="utf-8")
    assert "0.25" not in example
    assert report["models"][0]["status"] == "completed"


def test_explicit_installed_candidate_outside_evaluation_models_allowed(
    fake_ollama, tmp_path, monkeypatch
) -> None:
    state, endpoint = fake_ollama
    state.add_model("qwen2.5-coder:3b", "d789", "3.1B")
    config = base_config(endpoint)
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: config)
    cases_path = write_cases(tmp_path, CASES)
    example_path = PROJECT_ROOT / "config" / "model_roles.example.yaml"
    example_before = example_path.read_bytes()
    report = run_evaluation(
        models=["qwen2.5-coder:3b"],
        roles=("coding",),
        cases_path=cases_path,
        output_path=tmp_path / "out.json",
    )
    model_row = report["models"][0]
    assert model_row["status"] == "completed"
    assert model_row["model"] == "qwen2.5-coder:3b"
    chat_bodies = [body for path, body in state.requests if path == "/api/chat"]
    assert chat_bodies[0]["model"] == "qwen2.5-coder:3b"
    assert chat_bodies[0]["options"]["num_predict"] == 1024
    # The example configuration was not edited to add the candidate.
    assert example_path.read_bytes() == example_before


def test_missing_candidate_rejected_without_download(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: base_config(endpoint))
    report = run_evaluation(
        models=["does-not-exist:9b"],
        roles=("classifier",),
        cases_path=write_cases(tmp_path, CASES),
        output_path=tmp_path / "out.json",
    )
    model_row = report["models"][0]
    assert model_row["status"] == "missing_not_downloaded"
    assert "no download" in model_row["note"].lower()
    assert state.chat_requests == 0


def test_remote_model_rejected_without_inference(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    state.show_remote = True
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: base_config(endpoint))
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=write_cases(tmp_path, CASES),
        output_path=tmp_path / "out.json",
    )
    assert report["models"][0]["status"] == "remote_model_rejected"
    assert state.chat_requests == 0


def test_hosted_endpoint_rejected_before_requests(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    config = base_config(endpoint)
    config["base_url"] = "https://api.example.com"
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: config)
    with pytest.raises(ConfigError):
        run_evaluation(
            models=["qwen3:4b"],
            roles=("classifier",),
            cases_path=write_cases(tmp_path, CASES),
            output_path=tmp_path / "out.json",
        )
    assert state.chat_requests == 0


def test_effective_settings_and_sanitization(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    config = base_config(endpoint)
    config["private_notes"] = "C:\\Users\\Someone\\secret\\profiles.json"
    config_path = tmp_path / "model_roles.local.yaml"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    cases_path = write_cases(tmp_path, CASES)
    output = tmp_path / "report.json"
    run_evaluation(
        config_path=config_path,
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=cases_path,
        output_path=output,
    )
    report = json.loads(output.read_text(encoding="utf-8"))
    effective = report["models"][0]["roles"][0]["effective"]
    assert effective["role"] == "classifier"
    assert effective["model"] == "qwen3:4b"
    assert effective["role_config_key"] == "coordinator"
    assert effective["output_limit_tokens"] == 64
    assert effective["context_limit_tokens"] == 4096
    assert effective["temperature"] == 0
    assert effective["keep_alive_seconds"] == 0
    assert effective["think"] is False
    assert effective["parallel_model_calls"] == 1
    assert effective["config_source"] == "custom"
    assert effective["residency_mode"] == "default_unloaded"
    # Model identity metadata recorded from /api/tags + /api/show.
    info = report["models"][0]
    assert info["digest"] == "d123"
    assert info["parameter_size"] == "4.0B"
    assert info["quantization_level"] == "Q4_K_M"
    assert info["model_context_limit"] == 262144
    assert info["file_size_bytes"] == 2497293931
    # Private config contents and absolute paths never serialized.
    serialized = output.read_text(encoding="utf-8")
    assert "private_notes" not in serialized
    assert "secret" not in serialized
    assert "Someone" not in serialized
    assert str(config_path) not in serialized


def test_assert_no_path_leak_detects_private_values() -> None:
    from local_assistant.evaluation.config import assert_no_path_leak

    assert_no_path_leak({"a": {"b": ["fine", "ok"]}}, "needle")
    with pytest.raises(ValueError):
        assert_no_path_leak({"a": {"b": ["C:\\Users\\private\\path"]}}, "private")


def test_candidate_config_maps_role_and_validates() -> None:
    config = base_config("http://127.0.0.1:11434")
    override = candidate_config(config, "qwen2.5-coder:3b", "coding")
    assert override["roles"]["coder"] == "qwen2.5-coder:3b"
    assert override["roles"]["coordinator"] == "qwen3:4b"
    assert config["roles"]["coder"] == "qwen2.5-coder:7b"  # original untouched
    with pytest.raises(ConfigError):
        candidate_config(config, "qwen3:4b", "receipt")


def test_config_source_markers(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(eval_config, "ROOT", tmp_path)
    assert effective_config_source() == "example"
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "model_roles.local.yaml").write_text("{}", encoding="utf-8")
    assert effective_config_source() == "local_override"


def test_keep_alive_override_is_explicit_and_confined(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: base_config(endpoint))
    cases_path = write_cases(
        tmp_path,
        [
            {
                "id": "assistant_one",
                "category": "instruction_following",
                "role": "assistant",
                "prompt": "Explain.",
                "checks": [{"type": "contains_any", "values": ["explain"]}],
            }
        ],
    )
    run_evaluation(
        models=["qwen3:4b"],
        roles=("assistant",),
        cases_path=cases_path,
        output_path=tmp_path / "out.json",
        keep_alive=900.0,
    )
    chat_bodies = [body for path, body in state.requests if path == "/api/chat"]
    assert chat_bodies[0]["keep_alive"] == 900.0
    example = (PROJECT_ROOT / "config" / "model_roles.example.yaml").read_text(encoding="utf-8")
    assert "900" not in example


def test_production_case_file_is_valid() -> None:
    cases = load_cases(PROJECT_ROOT / "evals" / "cases" / "production.json")
    assert len(cases) >= 6
    for case in cases:
        assert case["role"] in {"classifier", "assistant", "coding"}


def test_duplicate_case_id_rejected(tmp_path) -> None:
    cases = [
        {"id": "dup", "role": "classifier", "prompt": "x", "checks": [{"type": "json_equals", "value": {}}]},
        {"id": "dup", "role": "classifier", "prompt": "y", "checks": [{"type": "json_equals", "value": {}}]},
    ]
    with pytest.raises(CaseError):
        load_cases(write_cases(tmp_path, cases))


def test_unknown_check_type_rejected(tmp_path) -> None:
    cases = [
        {"id": "x", "role": "classifier", "prompt": "x", "checks": [{"type": "execute_code", "value": {}}]},
    ]
    with pytest.raises(CaseError):
        load_cases(write_cases(tmp_path, cases))


def test_load_effective_config_uses_custom_path(tmp_path) -> None:
    config_path = tmp_path / "custom.yaml"
    config_path.write_text(json.dumps(base_config("http://127.0.0.1:11434")), encoding="utf-8")
    config = load_effective_config(config_path)
    assert config["provider"] == "ollama"
    assert effective_config_source(config_path) == "custom"
