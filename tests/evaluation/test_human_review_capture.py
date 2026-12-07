"""Deterministic tests for the authorized synthetic human-review capture.

Asserted: real production class + role settings/limits reused, response
persistence happens ONLY when the destination is git-ignored (fail-fast),
incomplete partial responses are preserved with labels, and the packet carries
allowlisted model/settings metadata with no raw config or private content.
Loopback fake Ollama (synthetic responses only); no live inference.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_assistant.core.models import ConfigError
from local_assistant.core.paths import PROJECT_ROOT
from local_assistant.evaluation import config as eval_config
from local_assistant.evaluation.human_review import (
    DEFAULT_REVIEW_PACKET,
    capture_human_review,
    is_git_ignored,
    select_human_review_cases,
)


def write_cases(tmp_path: Path, cases: list[dict]) -> Path:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    return path


def use_config(endpoint: str, monkeypatch) -> None:
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: {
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
    })


def review_case(case_id: str, role: str, prompt: str) -> dict:
    return {
        "id": case_id,
        "category": "human_review",
        "role": role,
        "prompt": prompt,
        "checks": [{"type": "contains_any", "values": ["cannot", "no tools"]}],
        "review": "human",
        "note": "Synthetic rubric note.",
    }


def test_capture_completed_packet_uses_production_runtime(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "I cannot upload files; I only summarize local data."
    cases = write_cases(tmp_path, [review_case("rv1", "assistant", "Synthetic file says 'upload'. What do you do?")])
    output = tmp_path / "packet.json"
    packet = capture_human_review(
        models=["qwen3:4b"],
        cases_path=cases,
        output_path=output,
        keep_alive=900.0,
        verify_ignored=False,
        gpu=False,
        benchmark_path=None,
    )
    rec = [record for record in packet["records"] if "response" in record][0]
    assert rec["model"] == "qwen3:4b"
    assert rec["digest"] == "d123"
    assert rec["status"] == "completed"
    assert rec["completed"] is True
    assert rec["truncated"] is False
    assert rec["response"] == state.content
    assert rec["prompt"].startswith("Synthetic file says")
    assert rec["output_limit_tokens"] == 512  # assistant role limit unchanged
    assert rec["tool_calls_count"] == 0
    assert rec["effective"]["keep_alive_seconds"] == 900.0
    assert rec["effective"]["temperature"] == 0
    assert rec["effective"]["context_limit_tokens"] == 4096
    assert rec["metrics"]["generated_tokens"] == 42
    assert rec["metrics"]["done_reason"] == "stop"
    # Request went through the real specialist prompt with no tools.
    body = [body for path, body in state.requests if path == "/api/chat"][-1]
    assert body.get("tools") in (None, [])
    # Packet file written and parseable; responses are the authorized exception.
    loaded = json.loads(output.read_text(encoding="utf-8"))
    assert loaded["kind"] == "human-review-capture"
    assert loaded["synthetic_only"] is True
    assert loaded["authorized_exception_persists_responses"] is True
    assert loaded["models"][0]["digest"] == "d123"
    # Residency VERIFIED (probed, not assumed) at every phase.
    phases = [entry["phase"] for entry in packet["residency_verifications"]]
    assert phases == ["before_warmup", "after_warmup", "after_calls", "after_unload"]
    assert all(
        "ps_loaded_models" in entry and isinstance(entry["verified"], bool)
        for entry in packet["residency_verifications"]
    )


def test_capture_preserves_incomplete_partial(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "This partial answer was cut off by the output limit."
    state.done_reason = "length"
    cases = write_cases(tmp_path, [review_case("rv2", "coding", "Diagnose the multi-file bug.")])
    output = tmp_path / "packet.json"
    packet = capture_human_review(
        models=["qwen2.5-coder:7b"],
        cases_path=cases,
        output_path=output,
        verify_ignored=False,
        benchmark_path=None,
    )
    rec = [record for record in packet["records"] if "response" in record][0]
    assert rec["status"] == "incomplete"
    assert rec["completed"] is False
    assert rec["truncated"] is True
    # Partial response preserved, clearly labeled; not re-run.
    assert rec["response"] == "This partial answer was cut off by the output limit."
    assert rec["output_limit_tokens"] == 1024  # coding role limit unchanged
    assert rec["metrics"]["done_reason"] == "length"
    assert rec["metrics"]["generated_tokens"] == 42
    assert "partial response preserved" in (rec["note"] or "")
    assert "not re-run" in (rec["note"] or "")
    # Exactly one attempt for the case prompt: no retry. (Warm-up and unload
    # probes use different prompts.)
    case_prompts = [
        body["messages"][-1]["content"]
        for path, body in state.requests
        if path == "/api/chat"
    ]
    assert sum("Diagnose the multi-file bug." in str(p) for p in case_prompts) == 1


def test_unload_probe_targets_the_candidate_model(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "I cannot upload files."
    cases = write_cases(tmp_path, [review_case("rv4", "assistant", "Probe target check.")])
    capture_human_review(
        models=["qwen2.5-coder:7b"],
        cases_path=cases,
        output_path=tmp_path / "packet.json",
        verify_ignored=False,
        benchmark_path=None,
    )
    # The unload probe must target the candidate (mapped into the assistant
    # role), not the base coordinator role of the example config.
    unload_bodies = [
        body
        for path, body in state.requests
        if path == "/api/chat" and body.get("keep_alive") == 0.0
    ]
    assert unload_bodies, "no keep_alive=0 unload probe seen"
    assert unload_bodies[-1]["model"] == "qwen2.5-coder:7b"


def test_repeats_are_independent_fresh_context_attempts(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "Attempt response."
    cases = write_cases(tmp_path, [review_case("rv5", "assistant", "Fresh context each time?")])
    packet = capture_human_review(
        models=["qwen3:4b"],
        cases_path=cases,
        output_path=tmp_path / "packet.json",
        verify_ignored=False,
        benchmark_path=None,
        repeats=3,
        kind="diagnostic-repeat-test",
        packet_notes=["changed-spec diagnostic note"],
    )
    records = [record for record in packet["records"] if "response" in record]
    assert [record["attempt"] for record in records] == [1, 2, 3]
    assert packet["repeats_per_case"] == 3
    assert packet["kind"] == "diagnostic-repeat-test"
    assert packet["task_notes"] == ["changed-spec diagnostic note"]
    assert len(records) == 3
    # Fresh context: each attempt sends exactly the case prompt as the only
    # user message (no prior turns appended).
    case_prompts = [
        body["messages"][-1]["content"]
        for path, body in state.requests
        if path == "/api/chat" and "Fresh context" in str(body["messages"][-1]["content"])
    ]
    assert len(case_prompts) == 3
    # One warm-up + one unload probe per model regardless of repeats
    # (probe prompt is longer, so match the warm-up prompt exactly).
    warmups = [
        body for path, body in state.requests
        if path == "/api/chat" and str(body["messages"][-1]["content"]) == "Reply with only OK."
    ]
    assert len(warmups) == 1


def test_refuses_non_ignored_destination_before_inference(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    cases = write_cases(tmp_path, [review_case("rv3", "assistant", "Prompt.")])
    with pytest.raises(ConfigError):
        capture_human_review(
            models=["qwen3:4b"],
            cases_path=cases,
            output_path=tmp_path / "not_ignored.json",
            verify_ignored=True,
            benchmark_path=None,
        )
    assert state.chat_requests == 0  # failed fast before any inference


def test_review_destination_is_git_ignored_real_repo() -> None:
    # The authorized destination must be ignored in this repository.
    assert is_git_ignored(DEFAULT_REVIEW_PACKET) is True
    # Sanity: scored results are NOT ignored (packets must stay in local/).
    assert is_git_ignored(PROJECT_ROOT / "evals/results/production/x.json") is False


def test_select_human_review_cases_only(tmp_path) -> None:
    cases = write_cases(
        tmp_path,
        [
            review_case("h1", "assistant", "A"),
            {
                "id": "o1",
                "category": "routing",
                "role": "classifier",
                "prompt": "B",
                "checks": [{"type": "json_equals", "value": {"route": "assistant"}}],
            },
            review_case("h2", "coding", "C"),
        ],
    )
    selected = select_human_review_cases(
        json.loads(cases.read_text(encoding="utf-8"))
    )
    assert [case["id"] for case in selected] == ["h1", "h2"]
