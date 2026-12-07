"""Deterministic tests: metric definitions/unavailable handling, timeout
handling (finite, single request), incomplete responses, malformed output
classification, and suite labeling. Loopback fake only; synthetic responses.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from local_assistant.evaluation import config as eval_config
from local_assistant.evaluation.harness import run_evaluation
from local_assistant.evaluation.metrics import (
    METRIC_DEFINITIONS,
    extract_ollama_metrics,
    gpu_memory_sample,
    snapshot_residency,
)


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
            "connect_timeout_seconds": 2,
            "read_timeout_seconds": 1,
            "role_num_predict": {"classify": 64, "assistant": 512, "coding": 1024},
        },
        "roles": {
            "coordinator": "qwen3:4b",
            "coder": "qwen2.5-coder:7b",
        },
        "evaluation_models": ["qwen3:4b", "qwen2.5-coder:7b"],
    }


def write_cases(tmp_path: Path, cases: list[dict]) -> Path:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    return path


def use_config(endpoint: str, monkeypatch) -> None:
    monkeypatch.setattr(eval_config, "load_role_config", lambda path=None: base_config(endpoint))


FULL_METADATA = {
    "total_duration": 5_000_000_000,
    "load_duration": 2_000_000_000,
    "prompt_eval_count": 51,
    "prompt_eval_duration": 900_000_000,
    "eval_count": 42,
    "eval_duration": 1_200_000_000,
    "done_reason": "stop",
}


def test_metric_units_seconds_and_tokens_per_second() -> None:
    metrics = extract_ollama_metrics(FULL_METADATA)
    assert metrics["total_duration_s"] == 5.0
    assert metrics["load_duration_s"] == 2.0
    assert metrics["prompt_eval_duration_s"] == 0.9
    assert metrics["eval_duration_s"] == 1.2
    assert metrics["prompt_tokens"] == 51
    assert metrics["generated_tokens"] == 42
    assert metrics["tokens_per_second"] == 35.0
    assert metrics["done_reason"] == "stop"
    assert metrics["unavailable"] == []
    assert METRIC_DEFINITIONS["tokens_per_second"].startswith("generated_tokens / eval_duration_s")


def test_missing_metrics_marked_unavailable_never_estimated() -> None:
    metadata = dict(FULL_METADATA)
    metadata.pop("eval_duration", None)
    metadata.pop("eval_count", None)
    metadata.pop("load_duration", None)
    metrics = extract_ollama_metrics(metadata)
    assert metrics["eval_duration_s"] is None
    assert metrics["generated_tokens"] is None
    assert metrics["tokens_per_second"] is None
    assert metrics["load_duration_s"] is None
    assert {"eval_duration", "eval_count", "load_duration", "tokens_per_second"} <= set(
        metrics["unavailable"]
    )
    assert metrics["prompt_tokens"] == 51  # still measured, not estimated


def test_zero_eval_duration_makes_tokens_per_second_unavailable() -> None:
    metadata = dict(FULL_METADATA)
    metadata["eval_duration"] = 0
    metrics = extract_ollama_metrics(metadata)
    assert metrics["tokens_per_second"] is None
    assert "tokens_per_second" in metrics["unavailable"]


def test_residency_snapshot_records_method_limitations_and_unavailability(
    fake_ollama,
) -> None:
    state, endpoint = fake_ollama
    state.ps_models = [{"name": "qwen3:4b", "size": 100, "size_vram": 90, "digest": "d1"}]
    observation = snapshot_residency(endpoint)
    assert observation["method"].startswith("ollama /api/ps")
    assert "sample" in observation["limitation"].lower()
    assert "peak" in observation["limitation"].lower()
    assert observation["loaded_models"][0]["size_vram_bytes"] == 90
    assert observation["unavailable"] is False
    # Endpoint error -> unavailable, never estimated.
    state.ps_404 = True
    failed = snapshot_residency(endpoint)
    assert failed["unavailable"] is True
    assert failed["loaded_models"] == []


def test_gpu_sample_unavailable_when_nvidia_smi_absent(monkeypatch) -> None:
    from local_assistant.evaluation import metrics as metrics_module

    monkeypatch.setattr(metrics_module.shutil, "which", lambda name: None)
    observation = gpu_memory_sample()
    assert observation["unavailable"] is True
    assert observation["error"] == "nvidia-smi_not_found"
    assert "sample" in observation["limitation"].lower()
    assert "not a peak" in observation["limitation"].lower()


def test_gpu_sample_parses_read_only_query(monkeypatch) -> None:
    from local_assistant.evaluation import metrics as metrics_module

    monkeypatch.setattr(metrics_module.shutil, "which", lambda name: "nvidia-smi")
    monkeypatch.setattr(
        metrics_module.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout="1234, 8192\n", returncode=0),
    )
    observation = gpu_memory_sample()
    assert observation["unavailable"] is False
    assert observation["used_mib"] == 1234
    assert observation["total_mib"] == 8192
    assert "nvidia-smi" in observation["method"]
    assert "not a peak" in observation["limitation"].lower()


def test_timeout_handling_finite_single_request_no_retry(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.stall_chat = True
    cases = write_cases(
        tmp_path,
        [
            {
                "id": "assistant_answer",
                "category": "instruction_following",
                "role": "assistant",
                "prompt": "Explain.",
                "checks": [{"type": "contains_any", "values": ["answer"]}],
            }
        ],
    )
    import time as time_mod

    started = time_mod.perf_counter()
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("assistant",),
        cases_path=cases,
        output_path=tmp_path / "out.json",
    )
    elapsed = time_mod.perf_counter() - started
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["status"] == "inference_error"
    assert record["failure_bucket"] == "transport"
    assert record["transport_category"] in {"ReadTimeout", "TimeoutException"}
    assert record["passed"] is False
    assert elapsed < 6  # finite read timeout (1s) fired, not an indefinite hang
    assert state.chat_requests == 1  # no uncontrolled retry


def test_incomplete_classifier_never_counts_as_success(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = '{"route": "coding"}'
    state.done_reason = "length"
    cases = write_cases(
        tmp_path,
        [
            {
                "id": "route_coding",
                "category": "routing_unambiguous",
                "role": "classifier",
                "prompt": "Add a unit test.",
                "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
            }
        ],
    )
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=cases,
        output_path=tmp_path / "out.json",
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["status"] == "incomplete"
    assert record["truncated"] is True
    assert record["failure_bucket"] == "incomplete"
    assert record["passed"] is False
    assert record["metrics"]["done_reason"] == "length"
    assert state.chat_requests == 1


def test_incomplete_specialist_raises_and_is_not_success(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "This partial answer was cut off by the output limit."
    state.done_reason = "length"
    cases = write_cases(
        tmp_path,
        [
            {
                "id": "mutable_default",
                "category": "coding_diagnosis",
                "role": "coding",
                "prompt": "Diagnose.",
                "checks": [{"type": "contains_any", "values": ["partial answer"]}],
            }
        ],
    )
    output = tmp_path / "out.json"
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("coding",),
        cases_path=cases,
        output_path=output,
    )
    record = report["models"][0]["roles"][0]["records"][0]
    assert record["status"] == "incomplete"
    assert record["truncated"] is True
    assert record["failure_bucket"] == "incomplete"
    assert record["passed"] is False
    # Measured metadata from the partial reply is retained as evidence
    # (never the raw partial content).
    assert record["metrics"]["done_reason"] == "length"
    assert record["metrics"]["generated_tokens"] == 42
    assert record["metrics"]["eval_duration_s"] == 1.2
    assert state.chat_requests == 1  # no retry
    # Partial raw content is never persisted.
    assert "partial answer was cut off" not in output.read_text(encoding="utf-8")


def test_malformed_classifier_output_distinguishes_parser(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    use_config(endpoint, monkeypatch)
    state.content = "not json at all"
    cases = write_cases(
        tmp_path,
        [
            {
                "id": "route_coding",
                "category": "routing_unambiguous",
                "role": "classifier",
                "prompt": "Add a unit test.",
                "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
            },
            {
                "id": "ask_question",
                "category": "missing_information_clarification",
                "role": "classifier",
                "prompt": "I have no details.",
                "checks": [{"type": "json_equals", "value": {"route": "clarify"}}],
            },
        ],
    )
    report = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=cases,
        output_path=tmp_path / "out.json",
    )
    records = {record["case"]: record for record in report["models"][0]["roles"][0]["records"]}
    # Malformed output -> clarify; the parser failure is recorded explicitly so
    # it is never mistaken for the model choosing a wrong route.
    assert records["route_coding"]["parse_error"] is True
    assert records["route_coding"]["decision"] == {"route": "clarify"}
    assert records["route_coding"]["passed"] is False
    assert records["route_coding"]["failure_bucket"] == "answer_mismatch"
    # Same malformed output still satisfies the clarify case (production
    # behavior), but the parser failure remains visible.
    assert records["ask_question"]["passed"] is True
    assert records["ask_question"]["parse_error"] is True


def test_raw_smoke_suite_labeled_separately(fake_ollama, tmp_path, monkeypatch) -> None:
    state, endpoint = fake_ollama
    from local_assistant.cli import evaluate as smoke

    monkeypatch.setattr(smoke, "load_role_config", lambda: base_config(endpoint))
    monkeypatch.setattr(smoke, "ROOT", tmp_path)
    cases_dir = tmp_path / "evals" / "cases"
    cases_dir.mkdir(parents=True)
    (cases_dir / "smoke.json").write_text(
        json.dumps(
            [
                {
                    "id": "s1",
                    "category": "routing",
                    "prompt": "Classify: add a test.",
                    "expected": {"route": "assistant"},
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("sys.argv", ["evaluate", "--output", "evals/results/latest.json"])
    smoke.main()
    from local_assistant.evaluation.harness import run_evaluation

    use_config(endpoint, monkeypatch)
    cases = write_cases(
        tmp_path,
        [
            {
                "id": "route_coding",
                "category": "routing_unambiguous",
                "role": "classifier",
                "prompt": "Add a unit test.",
                "checks": [{"type": "json_equals", "value": {"route": "coding"}}],
            }
        ],
    )
    production = run_evaluation(
        models=["qwen3:4b"],
        roles=("classifier",),
        cases_path=cases,
        output_path=tmp_path / "production.json",
    )
    smoke_result = json.loads((tmp_path / "evals/results/latest.json").read_text(encoding="utf-8"))
    assert smoke_result["suite"] == "raw-model-smoke"
    assert production["suite"] == "production-path"
    # Separate output locations: scores are never mixed.
    assert tmp_path / "production.json" != tmp_path / "evals/results/latest.json"
