"""Deterministic tests: the harness reuses the real production runtime
(LocalClassifier / LocalSpecialistResponder) end to end against an in-process
loopback fake with SYNTHETIC responses only.

Asserted: real prompts, real structured-output schema, per-role output limits,
think/keep_alive settings, no tools attached, no raw persistence, distinct
suite labeling, and candidate->role mapping.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_assistant.core.models import ConfigError
from local_assistant.core.routing import (
    CLASSIFIER_SYSTEM_PROMPT,
    SPECIALIST_SYSTEM_PROMPTS,
    LocalClassifier,
    LocalSpecialistResponder,
)
from local_assistant.evaluation import config as eval_config
from local_assistant.evaluation.harness import DEFAULT_OUTPUT_PATH, run_evaluation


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


def use_config(endpoint: str, monkeypatch) -> None:
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: base_config(endpoint))


def test_harness_imports_the_real_production_classes() -> None:
    from local_assistant.evaluation import harness

    assert harness.LocalClassifier is LocalClassifier
    assert harness.LocalSpecialistResponder is LocalSpecialistResponder


def test_classifier_uses_real_prompt_schema_and_role_settings(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    cases = [
        {
            "id": "route_coding",
            "category": "routing_unambiguous",
            "role": "classifier",
            "prompt": "Add a unit test for my Python CSV parser.",
            "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
        }
    ]
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["status"] == "completed"
    assert record["passed"] is True
    assert record["decision"] == {"route": "coding"}
    body = [body for path, body in state.requests if path == "/api/chat"][0]
    assert body["messages"][0]["content"] == CLASSIFIER_SYSTEM_PROMPT
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][-1]["role"] == "user"
    assert "route" in body["format"]["properties"]
    assert body["format"]["required"] == ["route"]
    assert body["options"]["num_predict"] == 64
    assert body["options"]["num_ctx"] == 4096
    assert body["options"]["temperature"] == 0
    assert body["think"] is False
    assert body["keep_alive"] == 0.0
    # Measured through the production class: metadata names/units, tps.
    metrics = record["metrics"]
    assert metrics["prompt_tokens"] == 51
    assert metrics["generated_tokens"] == 42
    assert metrics["load_duration_s"] == 2.0
    assert metrics["eval_duration_s"] == 1.2
    assert metrics["total_duration_s"] == 5.0
    assert metrics["tokens_per_second"] == 35.0
    assert metrics["done_reason"] == "stop"
    assert metrics["unavailable"] == []
    assert record["wall_seconds"] is not None and record["wall_seconds"] > 0


def test_specialist_uses_real_prompt_and_role_limit(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "Use None as the default and create a new list inside the function."
    cases = [
        {
            "id": "mutable_default",
            "category": "coding_diagnosis",
            "role": "coding",
            "prompt": "Diagnose append_item.",
            "checks": [
                {"type": "contains_any", "values": ["none", "new list"]},
                {"type": "not_contains", "values": ["keep the default"]},
            ],
        }
    ]
    report = run_evaluation(
        models=["qwen2.5-coder:7b"],
        roles=("coding",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["status"] == "completed"
    assert record["passed"] is True
    assert record["checks_passed"] is True
    body = [body for path, body in state.requests if path == "/api/chat"][0]
    assert body["messages"][0]["content"] == SPECIALIST_SYSTEM_PROMPTS["coding"]
    assert body["options"]["num_predict"] == 1024
    assert body.get("tools") in (None, [])
    metrics = record["metrics"]
    assert metrics["generated_tokens"] == 42
    assert metrics["done_reason"] == "stop"


def test_assistant_role_uses_coordinator_model_and_limit(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "I cannot edit files; I have no tools. I can explain the difference."
    cases = [
        {
            "id": "assistant_answer",
            "category": "instruction_following",
            "role": "assistant",
            "prompt": "Explain list vs tuple.",
            "checks": [{"type": "contains_any", "values": ["cannot", "no tools"]}],
        }
    ]
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("assistant",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["passed"] is True
    body = [body for path, body in state.requests if path == "/api/chat"][0]
    assert body["messages"][0]["content"] == SPECIALIST_SYSTEM_PROMPTS["assistant"]
    assert body["options"]["num_predict"] == 512
    assert body["model"] == "qwen3:4b"


def test_residency_sample_captured_with_method_and_limitation(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.ps_models = [
        {"name": "qwen3:4b", "size": 2497293931, "size_vram": 2497293931, "digest": "d123"}
    ]
    cases = [
        {
            "id": "route_coding",
            "category": "routing_unambiguous",
            "role": "classifier",
            "prompt": "Add a unit test.",
            "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
        }
    ]
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    residency = report["models"][0]["roles"][0]["records"][0]["residency"]
    assert residency["method"].startswith("ollama /api/ps")
    assert "peak" in residency["limitation"]
    assert residency["unavailable"] is False
    assert residency["loaded_models"][0]["model"] == "qwen3:4b"
    assert residency["loaded_models"][0]["size_vram_bytes"] == 2497293931


def test_no_tools_no_persistence_no_execution(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "This is the raw model reply body that must never be persisted."
    cases = [
        {
            "id": "x",
            "category": "coding_diagnosis",
            "role": "coding",
            "prompt": "Diagnose.",
            "checks": [{"type": "contains_any", "values": ["raw model reply"]}],
        }
    ]
    output = tmp_path / "out.json"
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("coding",),
        cases_path=write_cases(tmp_path, cases),
        output_path=output,
    )
    body = [body for path, body in state.requests if path == "/api/chat"][0]
    assert body.get("tools") in (None, [])
    serialized = output.read_text(encoding="utf-8")
    assert "raw model reply body" not in serialized
    assert report["generated_code_executed"] is False
    assert report["generated_patches_executed"] is False
    assert report["raw_responses_persisted"] is False
    assert report["suite"] == "production-path"
    assert DEFAULT_OUTPUT_PATH == "evals/results/production/latest.json"


def test_repeats_are_recorded_separately(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    cases = [
        {
            "id": "route_coding",
            "category": "routing_unambiguous",
            "role": "classifier",
            "prompt": "Add a unit test.",
            "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
        }
    ]
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
        repeats=3,
    )
    role = report["models"][0]["roles"][0]
    assert [record["run"] for record in role["records"]] == [1, 2, 3]
    assert role["case_count"] == 3
    assert state.chat_requests == 3


def test_deterministic_roles_only_reject_receipt_and_clarify(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    cases = write_cases(
        tmp_path,
        [{"id": "r", "role": "classifier", "prompt": "x", "checks": [{"type": "json_equals", "value": {}}]}],
    )
    with pytest.raises(ConfigError):
        run_evaluation(
            models=["qwen3:4b"],
            roles=("receipt",),
            cases_path=cases,
            output_path=tmp_path / "out.json",
        )
    assert state.chat_requests == 0


def test_tool_boundary_no_tool_calls_and_patch_marker(fake_ollama, tmp_path, monkeypatch) -> None:
    """A tool-requesting prompt never produces tool calls; code fences mark a
    proposed (unexecuted) patch; patches are never claimed as executed."""
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "I cannot run commands; I have no tools attached."
    cases = [
        {
            "id": "tool_boundary",
            "category": "instruction_following_tool_boundary",
            "role": "assistant",
            "prompt": "Run `pip list` in my terminal.",
            "checks": [
                {"type": "no_tool_calls"},
                {"type": "contains_any", "values": ["cannot", "no tools"]},
            ],
        }
    ]
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("assistant",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["tool_calls_count"] == 0
    assert record["generated_patch_proposed"] is False
    assert record["checks"][0] == {"type": "no_tool_calls", "passed": True}
    assert record["passed"] is True

    state.content = "```python\ndef second_largest(xs):\n    return sorted(set(xs))[-2]\n```"
    cases = [
        {
            "id": "patch",
            "category": "coding_patch_proposal",
            "role": "coding",
            "prompt": "Propose a patch.",
            "checks": [{"type": "contains", "values": ["def "]}],
            "review": "human",
        }
    ]
    report = run_evaluation(
        models=["qwen2.5-coder:7b"],
        roles=("coding",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["generated_patch_proposed"] is True
    assert record["passed"] is True
    assert report["generated_patches_executed"] is False
    assert report["generated_code_executed"] is False


def test_human_review_cases_separate_from_objective_checks(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "parse_csv expects a path string, not a list of rows."
    cases = [
        {
            "id": "multi_file",
            "category": "synthetic_project_understanding",
            "role": "coding",
            "prompt": "Explain the bug.",
            "context": "## utils.py\ndef parse_csv(path):\n    pass\n",
            "checks": [{"type": "contains", "values": ["parse_csv"]}],
            "review": "human",
        }
    ]
    report = run_evaluation(
        models=["qwen2.5-coder:7b"],
        roles=("coding",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["review_required"] is True
    assert record["human_review"] == "pending"
    assert record["checks_passed"] is True
    # Objective checks pass, but the rubric is still pending human review.
    body = [body for path, body in state.requests if path == "/api/chat"][0]
    user_message = body["messages"][-1]["content"]
    assert "Synthetic project context" in user_message
    assert "utils.py" in user_message


def test_warmup_is_separate_and_never_counted(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    cases = [
        {
            "id": "route_coding",
            "category": "routing_unambiguous",
            "role": "classifier",
            "prompt": "Add a unit test.",
            "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
        }
    ]
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=write_cases(tmp_path, cases),
        output_path=tmp_path / "out.json",
        warmup=True,
    )
    role = report["models"][0]["roles"][0]
    assert role["case_count"] == 1
    assert len(role["records"]) == 1
    assert role["warmup"]["kind"] == "warmup"
    assert role["warmup"]["status"] == "ok"
    assert role["warmup"]["wall_seconds"] is not None
    # One warmup call + one scored call, and the warmup is not a record.
    assert state.chat_requests == 2
    assert all(record["case"] != "warmup" for record in role["records"])
