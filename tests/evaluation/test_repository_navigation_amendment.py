"""Approved context amendment 1: token preflight, wiring, and gating.

Everything here is scripted. No model is loaded and no endpoint is contacted.
Tests that read pinned model metadata are opt-in through
``TASK_TRACKER_MODEL_ROOT`` (the local Ollama model directory).
"""

from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from local_assistant.evaluation.repository_navigation import context_amendment, experiment
from local_assistant.evaluation.repository_navigation.context_amendment import (
    APPROVAL_SHA256, ContextAmendment, TokenContext,
)
from local_assistant.evaluation.repository_navigation.controller import (
    Benchmark, Reply, digest, navigate, scripted_matrix, wire,
)
from local_assistant.evaluation.repository_navigation.experiment import (
    as_messages, as_wire, log_intact, log_mark, observed_context, run_matrix, runtime_idle,
)
from local_assistant.evaluation.repository_navigation.offline import render

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "evals/fixtures/repository_navigation_v1"
CAP = 5126
VERSION = "0.40.16"
MODEL_ROOT = os.environ.get("TASK_TRACKER_MODEL_ROOT")
needs_models = pytest.mark.skipif(not MODEL_ROOT, reason="explicit pinned-model metadata validation")
SEARCH = Reply(wire({"action": "search_code", "query": '"'}))
FINISH = Reply(wire({"action": "finish"}))


@pytest.fixture
def benchmark():
    return Benchmark.load(ROOT)


@pytest.fixture
def record(tmp_path):
    # Loading the approval reads no model file.
    return ContextAmendment.load(ROOT, tmp_path).record


def synthetic_count(_metadata, rendered):
    return len(rendered.encode()) // 8


class StubAmendment:
    """The approved record with a synthetic tokenizer in place of model metadata."""

    def __init__(self, record):
        self.record = record
        self.cap = record["shared_num_ctx"]

    def for_model(self, model, _expected):
        return TokenContext(self.record, model, {}, {})


def test_approval_binds_proposal_and_parent(record, tmp_path):
    assert record["shared_num_ctx"] == CAP and record["inference_authorized"] is False
    assert record["offline_request_plus_reserve_upper_bound"] + record["runtime_parity_allowance"] == CAP
    copy = tmp_path / "evals/fixtures/repository_navigation_v1"
    copy.mkdir(parents=True)
    for name in ("freeze.json", "context_amendment_1.proposal.json", "context_amendment_1.approved.json"):
        shutil.copy(FIXTURES / name, copy / name)
    assert ContextAmendment.load(tmp_path, tmp_path).cap == CAP
    approved = copy / "context_amendment_1.approved.json"
    approved.write_text(approved.read_text().replace("5126", "8192"))
    with pytest.raises(ValueError, match="hash mismatch"):
        ContextAmendment.load(tmp_path, tmp_path)


def test_token_boundary(benchmark, record, monkeypatch):
    context = TokenContext(record, "qwen3:8b", {}, {})
    monkeypatch.setattr(context_amendment, "token_count", lambda *_: CAP - 32 - 128)
    gate = context.preflight(benchmark.initial(), 128)
    assert gate["required"] == CAP and gate["status"] == "ready"
    monkeypatch.setattr(context_amendment, "token_count", lambda *_: CAP - 32 - 128 + 1)
    assert context.preflight(benchmark.initial(), 128)["status"] == "blocked"


def test_blocked_context_consumes_no_script(benchmark, record, monkeypatch):
    monkeypatch.setattr(context_amendment, "token_count", lambda *_: CAP)

    def never():
        pytest.fail("preflight must precede scripted generation")
        yield

    current = replace(benchmark, token_context=TokenContext(record, "qwen3:8b", {}, {}))
    run = navigate(current, never())
    assert run["status"] == "context_limit" and run["decisions"] == 0
    assert run["blocked_preflight"]["policy"] == record["id"]


def test_sent_messages_round_trip_to_contract_roles(benchmark):
    history = navigate(benchmark, [SEARCH, SEARCH, FINISH])["messages"]
    assert [item["role"] for item in history[:4]] == ["system", "user", "assistant", "user"]
    assert as_wire(as_messages(history)) == history
    for model in benchmark.freeze["model_limit_evidence"]["models"]:
        assert render(model, as_wire(as_messages(history)))


def test_runner_log_fields(tmp_path):
    from local_assistant.evaluation.repository_navigation.readiness import runner_log

    log = tmp_path / "server.log"
    log.write_text("OLLAMA_NUM_PARALLEL:1 ...\nListening on 127.0.0.1:11434 (version 0.40.16)\n"
                   "n_seq_max             = 1\nn_ctx_seq             = 4096\n")
    assert observed_context(log, 0, 4096) == 4096
    with pytest.raises(RuntimeError):
        observed_context(log, 0, CAP)
    report = runner_log(log, "0.40.16")
    assert report["ready"] and report["context_fields"] == ["n_ctx_seq"]
    assert report["path_sha256"] == digest(str(log.resolve()).encode())
    assert not runner_log(log, "0.40.17")["ready"]
    assert not runner_log(log, None)["ready"]
    assert not runner_log(tmp_path / "absent.log", "0.40.16")["ready"]
    log.write_text("OLLAMA_NUM_PARALLEL:2\n(version 0.40.16)\nn_seq_max = 1\nn_ctx_seq = 4096\n")
    assert not runner_log(log, "0.40.16")["ready"]
    log.write_text("OLLAMA_NUM_PARALLEL:1\n(version 0.40.16)\n")
    assert not runner_log(log, "0.40.16")["ready"]


def scripted_runtime(benchmark, monkeypatch, tmp_path, fault=None):
    """Replace the image check, installation check, client, and grader with scripts."""
    models = benchmark.freeze["model_limit_evidence"]["models"]
    log = tmp_path / "runner.log"
    log.write_text("server started\n")
    calls = []
    scripts = {model: iter([SEARCH] * 7 + [FINISH]) for model in models}
    record = "n_seq_max = 1\nn_ctx_seq = {}\n"

    def endpoint(_base_url, path, **_kwargs):
        if path == "/api/version":
            return {"version": "0.40.21" if fault == "version_change" else VERSION}
        assert path == "/api/ps"
        return {"models": []}

    def build(config, name, *, installed, metadata, num_predict):
        assert config["execution"]["num_ctx"] == CAP and config["execution"]["keep_alive"] == 0

        class Client:
            def invoke(self, messages):
                calls.append((name, num_predict))
                if fault == "log_rewrite":
                    log.write_text("rotated in place, then regrown past the old size\n" * 4)
                with log.open("a") as stream:
                    stream.write(record.format(4096 if fault == "context_clamp" else CAP))
                    if fault == "second_load":
                        stream.write(record.format(CAP))
                tokens = synthetic_count(None, render(name, as_wire(messages)))
                content = next(scripts[name]).content if num_predict == 128 else "scripted"
                return AIMessage(content=content, response_metadata={
                    "done_reason": "unknown" if fault == "unknown_termination" else "stop",
                    "eval_count": 1,
                    "prompt_eval_count": tokens + (33 if fault == "prompt_drift" else 0),
                })

        return Client()

    def grade(_benchmark, implementation):
        done = implementation["status"] == "completed"
        return {"behavior": "pass" if done else "ungraded", "combined": done}

    monkeypatch.setattr(context_amendment, "token_count", synthetic_count)
    monkeypatch.setattr(experiment, "request_json", endpoint)
    monkeypatch.setattr(experiment.subprocess, "run",
                        lambda *_a, **_k: SimpleNamespace(stdout=experiment.IMAGE + "\n"))
    monkeypatch.setattr(experiment, "ensure_model_installed",
                        lambda _config, model: {model: models[model]["digest"]})
    monkeypatch.setattr(experiment, "build_chat_model", build)
    monkeypatch.setattr(experiment, "grade_implementation", grade)
    return log, calls


def test_amended_matrix_through_the_scored_entry_path(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    with pytest.raises(ValueError, match="runtime version"):
        run_matrix(benchmark, config, log, StubAmendment(record))
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    summary = report["summary"]
    assert summary["navigation_attempts"] == 16 and summary["implementation_attempts"] == 4
    assert summary["complete_experiment"] and summary["task_successes"] == 4
    assert report["shared_num_ctx"] == CAP and report["amendment_sha256"] == APPROVAL_SHA256
    assert sorted(reserve for _, reserve in calls) == [128] * 16 + [1024] * 4
    telemetry = [item for arm in report["arms"] for item in arm["telemetry"]]
    assert len(telemetry) == 20
    assert {item["observed_context"] for item in telemetry} == {CAP}
    assert {item["preflight"]["policy"] for item in telemetry} == {record["id"]}
    assert all(item["prompt_tokens"] == item["preflight"]["offline_prompt_tokens"] for item in telemetry)
    offsets = [item["log_offset"] for item in telemetry]
    assert offsets == sorted(set(offsets))  # each call is checked against its own new bytes
    for arm in report["arms"]:
        # The request the responder assembled is the request that was preflighted.
        assert arm["telemetry"][-1]["preflight"]["sha256"] == arm["implementation"]["preflight"]["sha256"]
        assert arm["implementation"]["messages"] == benchmark.final(arm["condition"], arm["navigation"])[0]
    for arm in report["arms"]:
        assert arm["implementation"]["preflight"]["cap"] == CAP
    assert config["execution"]["num_ctx"] == 4096


@pytest.mark.parametrize("fault", ["prompt_drift", "context_clamp", "second_load", "log_rewrite"])
def test_runtime_disagreement_stops_without_replacement(benchmark, record, monkeypatch, tmp_path, fault):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path, fault)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    summary = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)["summary"]
    assert len(calls) == 1
    assert summary["implementation_attempts"] == 1 and not summary["complete_experiment"]
    assert summary["implementation_statuses"] == {"infrastructure_incomplete": 1, "blocked": 3}
    assert summary["graded_arms"] == 0 and summary["task_successes"] == 0


def test_changed_runtime_spends_no_call(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path, "version_change")
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    summary = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)["summary"]
    assert calls == [] and summary["implementation_attempts"] == 0
    assert summary["implementation_statuses"] == {"infrastructure_incomplete": 1, "blocked": 3}
    assert summary["implementation_completion_over_attempted"] is None
    assert summary["implementation_completion_over_planned"] == {"numerator": 0, "denominator": 4}


def test_resident_model_blocks_before_a_call(monkeypatch):
    replies = {"/api/version": {"version": VERSION}, "/api/ps": {"models": [{"name": "other"}]}}
    monkeypatch.setattr(experiment, "request_json", lambda _base, path, **_k: replies[path])
    with pytest.raises(RuntimeError, match="resident"):
        runtime_idle("http://127.0.0.1:11434", VERSION, wait=0)
    replies["/api/ps"] = {"models": []}
    runtime_idle("http://127.0.0.1:11434", VERSION, wait=0)
    with pytest.raises(RuntimeError, match="version"):
        runtime_idle("http://127.0.0.1:11434", "0.40.21", wait=0)


def test_log_mark_detects_replacement(tmp_path):
    log = tmp_path / "server.log"
    log.write_text("line one\nline two\n")
    mark = log_mark(log)
    with log.open("a") as stream:
        stream.write("n_seq_max = 1\nn_ctx_seq = 5126\n")
    log_intact(log, mark)
    assert observed_context(log, mark["offset"], CAP, single=True) == CAP
    with log.open("a") as stream:
        stream.write("n_seq_max = 1\nn_ctx_seq = 8192\n")
    with pytest.raises(RuntimeError, match="more than one"):
        observed_context(log, mark["offset"], CAP, single=True)
    log.write_text("copied away and truncated, then regrown well past the old size\n" * 3)
    with pytest.raises(RuntimeError, match="rotated or truncated"):
        log_intact(log, mark)
    log.write_text("x")
    with pytest.raises(RuntimeError, match="rotated or truncated"):
        log_intact(log, mark)


def test_failing_preflight_keeps_the_arms_already_run(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)

    def breaks_on_fourth_decision(metadata, rendered):
        if rendered.count("<|im_start|>assistant") >= 4:
            raise ValueError("tokenizer helper failed")
        return synthetic_count(metadata, rendered)

    monkeypatch.setattr(context_amendment, "token_count", breaks_on_fourth_decision)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    first, second = report["arms"][:2]
    assert first["implementation"]["status"] == "completed"
    assert second["navigation"]["status"] == "infrastructure_incomplete"
    assert second["navigation"]["decisions"] == 3 and len(second["telemetry"]) == 3
    assert second["navigation"]["ledger"][-1] == {
        "decision": 4, "preflight": None, "stage": "preflight", "error": "ValueError",
    }
    assert second["implementation"] == {"status": "blocked", "reason": "navigation_incomplete", "attempted": False}
    assert len(calls) == 4
    summary = report["summary"]
    assert summary["navigation_attempts"] == 3 and summary["implementation_attempts"] == 1
    assert summary["implementation_statuses"] == {"completed": 1, "blocked": 3}


def test_rejected_extraction_is_summarised_not_fatal(benchmark):
    # Regression for scored run 001: a reply the extractor rejects has no verdict to index.
    from local_assistant.evaluation.repository_navigation.experiment import completion_report
    from local_assistant.evaluation.repository_navigation.grader import grade, grade_implementation

    rejected = grade(benchmark, "Here is my change, described in prose only.")
    assert rejected["extraction"] == "rejected" and rejected["combined"] is False
    arms = [{"implementation": {"status": "completed", "attempted": True},
             "grade": grade_implementation(benchmark, {"status": "completed", "response": "no code blocks"})}
            for _ in range(4)]
    summary = completion_report(arms)
    assert summary["complete_experiment"] and summary["graded_arms"] == 0 and summary["task_successes"] == 0
    assert completion_report([{"implementation": {"status": "completed", "attempted": True},
                               "grade": {"behavior": "ungraded"}}])["task_successes"] == 0


def test_real_grader_on_unusable_replies_keeps_every_arm(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    monkeypatch.undo()  # restore the real grader, then re-apply the scripted runtime without it
    from local_assistant.evaluation.repository_navigation import grader as real_grader
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    monkeypatch.setattr(experiment, "grade_implementation", real_grader.grade_implementation)
    seen = []
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION, checkpoint=lambda arms: seen.append(len(arms)))
    assert seen == [1, 2, 3, 4] and len(calls) == 20
    assert {arm["grade"]["extraction"] for arm in report["arms"]} == {"rejected"}
    assert report["summary"]["complete_experiment"] and report["summary"]["graded_arms"] == 0


def test_grader_fault_keeps_the_generation_record(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)

    def broken(_benchmark, _implementation):
        raise KeyError("combined")

    monkeypatch.setattr(experiment, "grade_implementation", broken)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    first = report["arms"][0]
    assert first["implementation"]["status"] == "completed" and first["implementation"]["response"] == "scripted"
    assert first["grade"]["execution_status"] == "infrastructure_failure" and first["grade"]["reason"] == "KeyError"
    assert len(calls) == 1 and report["summary"]["implementation_statuses"] == {"completed": 1, "blocked": 3}


def test_entry_point_keeps_arms_when_the_run_fails_late(benchmark, monkeypatch, tmp_path):
    allowed = ROOT / "work/local/repository-navigation" / f"pytest-{tmp_path.name}"
    log = tmp_path / "runner.log"
    log.write_text("")
    readiness = {
        "status": "go", "freeze_sha256": digest((FIXTURES / "freeze.json").read_bytes()),
        "model_digests": {name: spec["digest"] for name, spec in
                          benchmark.freeze["model_limit_evidence"]["models"].items()},
        "amendment_sha256": APPROVAL_SHA256, "shared_num_ctx": CAP,
        "runner_log_path_sha256": digest(str(log.resolve()).encode()),
        "gates": {"template": True, "fake_transport": True, "memory": True, "runner_log": True},
        "runtime": {"version": VERSION}, "models": {"m": {"memory": {"estimated_required_free_mib": 1}}},
    }
    path = tmp_path / "readiness.json"
    path.write_text(json.dumps(readiness))
    arm = {"model": "m", "condition": "A", "implementation": {"status": "completed", "response": "kept"}}

    def fails_late(*_args, journal):
        journal({"content": "reply kept before any check", "metadata": {"odd": object()}})
        _args[-1]([arm])
        raise KeyError("late")

    monkeypatch.setattr(experiment, "run_matrix", fails_late)
    monkeypatch.setattr(experiment, "runtime_gate", lambda *_a: {"version": VERSION})
    monkeypatch.setattr(experiment, "load_effective_config", lambda: {"base_url": "http://127.0.0.1:11434"})
    try:
        code = experiment.main([
            "--readiness", str(path), "--readiness-sha256", digest(path.read_bytes()),
            "--runner-log", str(log), "--output", str(allowed / "out.json"),
            "--context-amendment-1", "--model-root", str(tmp_path), "--approve-inference",
        ])
        assert code == 1
        report = json.loads((allowed / "out.json").read_text())
        assert report["status"] == "blocked" and report["reason"] == "KeyError" and report["arms"] == [arm]
        assert json.loads((allowed / "out.arms.json").read_text()) == {"arms": [arm]}
        lines = (allowed / "out.calls.jsonl").read_text().splitlines()
        assert len(lines) == 1 and json.loads(lines[0])["content"] == "reply kept before any check"
        assert report["sidecars"] == {
            "arms": "out.arms.json", "calls": "out.calls.jsonl", "errors": ["calls:unserialisable:object"],
        }
    finally:
        import shutil as cleanup
        cleanup.rmtree(allowed, ignore_errors=True)


def main_test_args(benchmark, monkeypatch, tmp_path):
    allowed = ROOT / "work/local/repository-navigation" / f"pytest-{tmp_path.name}"
    log = tmp_path / "runner.log"
    log.write_text("")
    readiness = {
        "status": "go", "freeze_sha256": digest((FIXTURES / "freeze.json").read_bytes()),
        "model_digests": {name: spec["digest"] for name, spec in
                          benchmark.freeze["model_limit_evidence"]["models"].items()},
        "amendment_sha256": APPROVAL_SHA256, "shared_num_ctx": CAP,
        "runner_log_path_sha256": digest(str(log.resolve()).encode()),
        "gates": {"template": True, "fake_transport": True, "memory": True, "runner_log": True},
        "runtime": {"version": VERSION}, "models": {"m": {"memory": {"estimated_required_free_mib": 1}}},
    }
    path = tmp_path / "readiness.json"
    path.write_text(json.dumps(readiness))
    monkeypatch.setattr(experiment, "runtime_gate", lambda *_a: {"version": VERSION})
    monkeypatch.setattr(experiment, "load_effective_config", lambda: {"base_url": "http://127.0.0.1:11434"})
    return allowed, [
        "--readiness", str(path), "--readiness-sha256", digest(path.read_bytes()),
        "--runner-log", str(log), "--output", str(allowed / "out.json"),
        "--context-amendment-1", "--model-root", str(tmp_path), "--approve-inference",
    ]


def test_entry_point_reports_caught_journal_failure(benchmark, monkeypatch, tmp_path):
    allowed, argv = main_test_args(benchmark, monkeypatch, tmp_path)
    caught = []

    def catches_journal_failure(*_args, journal):
        try:
            journal({"content": "synthetic reply"})
        except Exception as exc:
            caught.append(type(exc))
        return {"arms": []}

    monkeypatch.setattr(experiment, "run_matrix", catches_journal_failure)
    try:
        (allowed / "out.calls.jsonl").mkdir(parents=True)
        assert experiment.main(argv) == 1
        assert caught == [IsADirectoryError]
        report = json.loads((allowed / "out.json").read_text())
        assert report["sidecars"]["errors"] == ["calls:IsADirectoryError"]
    finally:
        import shutil as cleanup
        cleanup.rmtree(allowed, ignore_errors=True)


def test_entry_point_marks_unserialisable_values_in_all_outputs(benchmark, monkeypatch, tmp_path):
    allowed, argv = main_test_args(benchmark, monkeypatch, tmp_path)

    class OddValue:
        def __repr__(self):
            return "synthetic odd value"

    entry = {"odd": OddValue()}

    def returns_odd_values(*args, journal):
        checkpoint = args[-1]
        journal(entry)
        journal(entry)
        checkpoint([entry])
        checkpoint([entry, entry])
        return {"arms": [entry, entry]}

    monkeypatch.setattr(experiment, "run_matrix", returns_odd_values)
    try:
        assert experiment.main(argv) == 1
        expected = {"odd": {"unserialisable": "OddValue", "repr": "synthetic odd value"}}
        lines = (allowed / "out.calls.jsonl").read_text().splitlines()
        assert [json.loads(line) for line in lines] == [expected, expected]
        assert json.loads((allowed / "out.arms.json").read_text()) == {"arms": [expected, expected]}
        report = json.loads((allowed / "out.json").read_text())
        assert report["arms"] == [expected, expected]
        assert report["sidecars"]["errors"] == [
            "calls:unserialisable:OddValue", "arms:unserialisable:OddValue", "report:unserialisable:OddValue",
        ]
    finally:
        import shutil as cleanup
        cleanup.rmtree(allowed, ignore_errors=True)


def test_entry_point_records_repeated_arms_write_failure_once(benchmark, monkeypatch, tmp_path):
    allowed, argv = main_test_args(benchmark, monkeypatch, tmp_path)
    arm = {"content": "synthetic arm"}

    def checkpoints_twice(*args, journal):
        checkpoint = args[-1]
        checkpoint([arm])
        checkpoint([arm])
        return {"arms": [arm]}

    monkeypatch.setattr(experiment, "run_matrix", checkpoints_twice)
    try:
        (allowed / "out.arms.json.tmp").mkdir(parents=True)
        assert experiment.main(argv) == 1
        report = json.loads((allowed / "out.json").read_text())
        assert report["sidecars"]["errors"] == ["arms:IsADirectoryError"]
        assert report["arms"] == [arm]
    finally:
        shutil.rmtree(allowed, ignore_errors=True)


def test_entry_point_marks_unserialisable_keys_in_all_outputs(benchmark, monkeypatch, tmp_path):
    allowed, argv = main_test_args(benchmark, monkeypatch, tmp_path)
    key = ("synthetic",)
    arm = {key: "tuple value", "content": "synthetic arm"}
    summary = {"complete_experiment": True}

    def returns_odd_keys(*args, journal):
        journal(arm)
        args[-1]([arm])
        return {"arms": [arm], "summary": summary}

    monkeypatch.setattr(experiment, "run_matrix", returns_odd_keys)
    try:
        assert experiment.main(argv) == 0
        expected = {f"unserialisable:tuple:{key!r}": "tuple value", "content": "synthetic arm"}
        lines = (allowed / "out.calls.jsonl").read_text().splitlines()
        assert [json.loads(line) for line in lines] == [expected]
        assert json.loads((allowed / "out.arms.json").read_text()) == {"arms": [expected]}
        report = json.loads((allowed / "out.json").read_text())
        assert report.get("reason") != "report_serialization"
        assert report["summary"] == summary
        assert report["arms"] == [expected]
        assert report["sidecars"]["errors"] == [
            "calls:unserialisable:key:tuple",
            "arms:unserialisable:key:tuple",
            "report:unserialisable:key:tuple",
        ]
    finally:
        shutil.rmtree(allowed, ignore_errors=True)


def test_encode_preserves_json_only_output():
    payload = {"reply": "caf\u00e9", "nested": [42, True, None, {"key": "value"}]}
    assert experiment.encode(payload) == (json.dumps(payload, ensure_ascii=True), [])
    assert experiment.encode(payload, indent=2) == (json.dumps(payload, indent=2, ensure_ascii=True), [])


def test_encode_preserves_native_json_keys():
    payload = {2: "integer", 2.5: "float", True: "boolean", None: "null"}
    native = json.dumps(payload, ensure_ascii=True)
    assert experiment.encode(payload) == (native, [])

    encoded, found = experiment.encode({**payload, ("synthetic",): "tuple"})
    assert json.loads(encoded) == {**json.loads(native), "unserialisable:tuple:('synthetic',)": "tuple"}
    assert found == ["key:tuple"]


def test_encode_marks_unserialisable_keys():
    class OddValue:
        def __repr__(self):
            return "synthetic odd value"

    tuple_key = ("synthetic",)
    path_key = Path("synthetic")
    tuple_marker = f"unserialisable:tuple:{tuple_key!r}"
    path_marker = f"unserialisable:PosixPath:{path_key!r}"
    payload = {
        "odd": OddValue(),
        "nested": [{tuple_key: "tuple value", path_key: "path value", "ordinary": "string value"}],
    }
    encoded, found = experiment.encode(payload, indent=2)
    assert json.loads(encoded) == {
        "odd": {"unserialisable": "OddValue", "repr": "synthetic odd value"},
        "nested": [{tuple_marker: "tuple value", path_marker: "path value", "ordinary": "string value"}],
    }
    assert sorted(found) == ["OddValue", "key:PosixPath", "key:tuple"]


def test_encode_preserves_colliding_key_markers():
    class SameReprTuple(tuple):
        def __repr__(self):
            return "(1,)"

    first = SameReprTuple((1,))
    second = SameReprTuple((2,))
    marker = f"unserialisable:SameReprTuple:{first!r}"
    encoded, found = experiment.encode({first: "first", marker: "literal", second: "second"})
    assert json.loads(encoded) == {marker: "literal", f"{marker}#2": "first", f"{marker}#3": "second"}
    assert found == ["key:SameReprTuple", "key:SameReprTuple"]


def fail_scripted_invocation(monkeypatch, failing_invocation):
    scripted = experiment.build_chat_model
    invocation_count = 0

    def wrapper(config, name, *, installed, metadata, num_predict):
        client = scripted(config, name, installed=installed, metadata=metadata, num_predict=num_predict)

        def invoke(messages):
            nonlocal invocation_count
            invocation_count += 1
            if invocation_count == failing_invocation:
                raise ConnectionError("synthetic transport failure")
            return client.invoke(messages)

        return SimpleNamespace(invoke=invoke)

    def count():
        return invocation_count

    monkeypatch.setattr(experiment, "build_chat_model", wrapper)
    return count


@pytest.mark.parametrize(("fault", "cause"), [
    ("prompt_drift", "token_accounting"),
    ("context_clamp", "observed_context"),
    ("second_load", "observed_context"),
    ("log_rewrite", "log_intact"),
    ("unknown_termination", "done_reason"),
])
def test_implementation_post_send_fault_records_cause(benchmark, record, monkeypatch, tmp_path, fault, cause):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path, fault)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    implementation = report["arms"][0]["implementation"]
    assert implementation["status"] == "infrastructure_incomplete"
    assert implementation["cause"] == cause
    assert "call_sent" not in implementation
    assert implementation["attempted"] is True
    assert len(calls) == 1


def test_implementation_invoke_failure_records_cause(benchmark, record, monkeypatch, tmp_path):
    log, _ = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    invocation_count = fail_scripted_invocation(monkeypatch, 1)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    implementation = report["arms"][0]["implementation"]
    assert implementation["status"] == "infrastructure_incomplete"
    assert implementation["cause"] == "invoke"
    assert "call_sent" not in implementation
    assert implementation["attempted"] is True
    assert report["summary"]["implementation_attempts"] == 1
    assert invocation_count() == 1


def test_navigation_post_send_fault_records_cause(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())

    def fails_on_first_navigation_call(*args, **kwargs):
        if len(calls) == 2:
            raise RuntimeError("synthetic context observation failure")
        return observed_context(*args, **kwargs)

    monkeypatch.setattr(experiment, "observed_context", fails_on_first_navigation_call)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    navigation = report["arms"][1]["navigation"]
    assert navigation["ledger"][-1]["cause"] == "observed_context"
    assert navigation["ledger"][-1].get("stage") != "preflight"
    assert navigation["decisions"] == 1
    assert len(calls) == 2


def test_navigation_invoke_failure_records_cause(benchmark, record, monkeypatch, tmp_path):
    log, _ = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    invocation_count = fail_scripted_invocation(monkeypatch, 2)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    navigation = report["arms"][1]["navigation"]
    assert navigation["status"] == "infrastructure_incomplete"
    assert navigation["ledger"][-1]["cause"] == "invoke"
    assert navigation["ledger"][-1].get("stage") != "preflight"
    assert navigation["decisions"] == 1
    assert report["summary"]["navigation_attempts"] == 1
    assert report["arms"][0]["implementation"]["status"] == "completed"
    assert invocation_count() == 2


def test_implementation_journal_failure_counts_as_an_attempt(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())

    def broken_journal(_entry):
        raise OSError("synthetic journal failure")

    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION, journal=broken_journal)
    implementation = report["arms"][0]["implementation"]
    assert implementation["status"] == "infrastructure_incomplete"
    assert implementation["cause"] == "journal"
    assert implementation["attempted"] is True
    assert "call_sent" not in implementation
    assert len(calls) == 1


def test_navigation_journal_failure_counts_as_a_decision(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    entries = []

    def broken_journal(entry):
        entries.append(entry)
        if len(entries) == 2:
            raise OSError("synthetic journal failure")

    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION, journal=broken_journal)
    navigation = report["arms"][1]["navigation"]
    assert len(calls) == 2
    assert navigation["status"] == "infrastructure_incomplete"
    assert navigation["decisions"] == 1
    assert navigation["ledger"][-1]["cause"] == "journal"
    assert navigation["ledger"][-1].get("stage") != "preflight"


def test_every_reply_is_journaled_before_it_is_checked(benchmark, record, monkeypatch, tmp_path):
    # A call the runtime checks reject is spent; its reply must still be kept.
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path, "prompt_drift")
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    kept = []
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION, journal=kept.append)
    assert len(calls) == 1 and len(kept) == 1
    assert kept[0]["content"] == "scripted" and kept[0]["num_predict"] == 1024 and kept[0]["condition"] == "A"
    assert "response" not in report["arms"][0]["implementation"]

    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    kept = []
    run_matrix(benchmark, config, log, StubAmendment(record), VERSION, journal=kept.append)
    assert len(kept) == len(calls) == 20
    assert [item["num_predict"] for item in kept].count(128) == 16


def test_navigation_stopped_before_a_request_is_not_an_attempt(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    checks = []

    def idle(_base_url, _version):
        checks.append(1)
        if len(checks) == 2:  # the first navigation decision of the first B arm
            raise RuntimeError("runtime version differs from the clearance")

    monkeypatch.setattr(experiment, "runtime_idle", idle)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    navigation = report["arms"][1]["navigation"]
    assert len(calls) == 1 and navigation["status"] == "infrastructure_incomplete"
    assert navigation["decisions"] == 0 and navigation["ledger"][0]["stage"] == "preflight"
    assert report["summary"]["navigation_attempts"] == 0
    assert report["arms"][0]["implementation"]["status"] == "completed"


def test_navigation_fault_keeps_the_arm(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)

    def broken(_benchmark, _generate):
        raise TypeError("unexpected")

    monkeypatch.setattr(experiment, "run_navigation", broken)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    seen = []
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION, checkpoint=lambda a: seen.append(len(a)))
    assert seen == [1, 2, 3, 4] and len(report["arms"]) == 4
    assert report["arms"][1]["navigation"]["error"] == "TypeError"
    assert report["arms"][1]["implementation"] == {"status": "blocked", "reason": "navigation_incomplete",
                                                   "attempted": False}


def test_navigation_fault_after_requests_keeps_the_count(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())

    def faulty(current, generate):
        generate(current.initial())
        generate(current.initial())
        raise TypeError("unexpected")

    monkeypatch.setattr(experiment, "run_navigation", faulty)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    navigation = report["arms"][1]["navigation"]
    assert navigation["status"] == "infrastructure_incomplete" and navigation["error"] == "TypeError"
    assert navigation["decisions"] == 2 and len(navigation["ledger"]) == 2
    ledger = navigation["ledger"]
    assert ledger[0]["stage"] == "sent_unrecorded"
    assert "error" not in ledger[0]
    assert ledger[1]["stage"] == "navigation_fault"
    assert ledger[1]["error"] == "TypeError"
    assert report["summary"]["navigation_attempts"] == 2
    assert len(calls) == 3


def test_log_mark_failure_is_not_a_navigation_attempt(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    real = experiment.log_mark
    seen = []

    def wrapper(path):
        seen.append(1)
        if len(seen) == 2:  # the first navigation decision of the first B arm
            raise OSError("log unreadable")
        return real(path)

    monkeypatch.setattr(experiment, "log_mark", wrapper)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    navigation = report["arms"][1]["navigation"]
    assert navigation["status"] == "infrastructure_incomplete" and navigation["decisions"] == 0
    assert navigation["ledger"][0]["stage"] == "preflight" and navigation["ledger"][0]["cause"] == "log_mark"
    assert report["summary"]["navigation_attempts"] == 0
    assert len(calls) == 1


def test_blocked_call_preflight_is_not_a_navigation_attempt(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    real = TokenContext.preflight
    seen = []

    def wrapper(self, messages, reserve):
        result = real(self, messages, reserve)
        if reserve == 128:
            seen.append(1)
            if len(seen) == 2:  # the gate inside the first navigation call
                return {**result, "status": "blocked"}
        return result

    monkeypatch.setattr(TokenContext, "preflight", wrapper)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    navigation = report["arms"][1]["navigation"]
    assert navigation["status"] == "infrastructure_incomplete" and navigation["decisions"] == 0
    assert navigation["ledger"][0]["stage"] == "preflight"
    assert navigation["ledger"][0]["cause"] == "context_preflight"
    assert report["summary"]["navigation_attempts"] == 0
    assert len(calls) == 1


def test_request_mismatch_is_recorded_as_not_sent(benchmark, record, monkeypatch, tmp_path):
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    real = TokenContext.preflight
    seen = []

    def wrapper(self, messages, reserve):
        result = real(self, messages, reserve)
        if reserve == 1024:
            seen.append(1)
            if len(seen) == 2:  # the gate inside the first implementation call
                return {**result, "sha256": "different"}
        return result

    monkeypatch.setattr(TokenContext, "preflight", wrapper)
    report = run_matrix(benchmark, config, log, StubAmendment(record), VERSION)
    implementation = report["arms"][0]["implementation"]
    assert implementation["status"] == "infrastructure_incomplete" and implementation["attempted"] is False
    assert implementation["call_sent"] is False and implementation["cause"] == "request_mismatch"
    assert calls == []


def test_entry_point_gates(benchmark, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(experiment, "run_matrix",
                        lambda *_a, **_k: pytest.fail("a gate must precede any model call"))
    log = tmp_path / "runner.log"
    log.write_text("")
    go = {
        "status": "go", "freeze_sha256": digest((FIXTURES / "freeze.json").read_bytes()),
        "model_digests": {name: spec["digest"] for name, spec in
                          benchmark.freeze["model_limit_evidence"]["models"].items()},
        "amendment_sha256": APPROVAL_SHA256, "shared_num_ctx": CAP,
        "runner_log_path_sha256": digest(str(log.resolve()).encode()),
        "gates": {"template": True, "fake_transport": True, "memory": True, "runner_log": True},
        "runtime": {"version": VERSION, "loaded_models": 0},
        "models": {"qwen3:8b": {"memory": {"estimated_required_free_mib": 6984.1}},
                   "qwen2.5-coder:7b": {"memory": {"estimated_required_free_mib": 6026.5}}},
    }
    amended = ["--context-amendment-1", "--model-root", str(tmp_path)]
    live = {"version": VERSION, "models": [], "used_mib": 228}
    monkeypatch.setattr(experiment, "request_json", lambda _base, path, **_k: (
        {"version": live["version"]} if path == "/api/version" else {"models": live["models"]}))
    monkeypatch.setattr(experiment, "gpu_free_mib", lambda: 8188 - live["used_mib"])
    monkeypatch.setattr(experiment, "load_effective_config",
                        lambda: json.loads((ROOT / "config/model_roles.example.yaml").read_text()))

    # Inside the allowed evidence directory, but a gate must stop before anything is created.
    allowed = ROOT / "work/local/repository-navigation" / f"pytest-{tmp_path.name}" / "out.json"

    def run(readiness, extra, runner=log, sha=None, output=tmp_path / "out.json"):
        path = tmp_path / "readiness.json"
        path.write_text(json.dumps(readiness))
        if "--context-amendment-1" in extra:
            extra = [*extra, "--readiness-sha256", sha or digest(path.read_bytes())]
        return experiment.main(["--readiness", str(path), "--runner-log", str(runner),
                                "--output", str(output), *extra])

    blocked = [
        (go, ["--approve-inference"], log),  # amended clearance cannot open the parent path
        ({**go, "amendment_sha256": None}, amended + ["--approve-inference"], log),
        ({**go, "shared_num_ctx": 22830}, amended + ["--approve-inference"], log),
        ({**go, "status": "no_go"}, amended + ["--approve-inference"], log),
        ({**go, "gates": {**go["gates"], "memory": False}}, amended + ["--approve-inference"], log),
        (go, amended + ["--approve-inference"], tmp_path / "other.log"),
    ]
    for readiness, extra, runner in blocked:
        assert run(readiness, extra, runner) == 2
        assert json.loads(capsys.readouterr().out) == {
            "status": "blocked", "reason": "readiness_gate", "generation_calls": 0,
        }
    # Approval names the exact evidence bytes.
    assert run(go, amended + ["--approve-inference"], sha="0" * 64) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "readiness_gate"
    with pytest.raises(SystemExit):
        run(go, amended)  # a passing clearance still needs explicit approval
    capsys.readouterr()
    # With approval, the live runtime must still match what the clearance recorded.
    for change, detail in (
        ({"version": "0.40.21"}, "runtime version differs from the clearance"),
        ({"models": [{"name": "other"}]}, "a model is resident before a scored call"),
        ({"used_mib": 8188 - 6984}, "free GPU memory is below the clearance estimate"),
    ):
        before = dict(live)
        live.update(change)
        assert run(go, amended + ["--approve-inference"], output=allowed) == 2
        assert json.loads(capsys.readouterr().out) == {
            "status": "blocked", "reason": "runtime_gate", "detail": detail, "generation_calls": 0,
        }
        live.update(before)
    assert not (tmp_path / "out.json").exists() and not allowed.parent.exists()


@needs_models
def test_pinned_tokenizers_fit_the_approved_cap(benchmark, tmp_path):
    from local_assistant.evaluation.repository_navigation.readiness import audit

    log = tmp_path / "server.log"
    log.write_text("OLLAMA_NUM_PARALLEL:1\n(version 0.0.0)\nn_seq_max = 1\nn_ctx_seq = 4096\n")
    amendment = ContextAmendment.load(ROOT, Path(MODEL_ROOT))
    result = audit(Path(MODEL_ROOT), 7960, 8188, amendment, log, "0.0.0", 0)
    assert result["status"] == "go" and result["shared_num_ctx"] == CAP
    assert result["inference_authorized"] is False and result["generation_calls"] == 0
    required = {name: {label: row["required"] for label, row in model["requests"].items()}
                for name, model in result["models"].items()}
    # The attainable worst case leaves no slack beyond the approved allowance.
    assert required["qwen3:8b"]["eighth_navigation"] == CAP
    assert required["qwen2.5-coder:7b"]["eighth_navigation"] == CAP - 8
    for model in result["models"].values():
        for row in model["requests"].values():
            assert row["wire"]["num_ctx"] == CAP and row["wire"]["requests"] == 1
            assert row["runtime_parity_allowance"] == 32
    busy = audit(Path(MODEL_ROOT), 7960, 8188, amendment, log, "0.0.0", 1)
    assert busy["status"] == "no_go" and busy["reason"] == "failed_gates:memory"


@needs_models
def test_pinned_twenty_call_matrix_at_the_approved_cap(benchmark):
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    models = benchmark.freeze["model_limit_evidence"]["models"]
    result = scripted_matrix(
        benchmark, config,
        {model: [SEARCH] * 7 + [FINISH, RuntimeError()] for model in models},
        {(model, arm): Reply("scripted") for model in models for arm in ("A", "B")},
        ContextAmendment.load(ROOT, Path(MODEL_ROOT)),
    )
    assert sum(arm["navigation"]["decisions"] for arm in result.values()) == 16
    assert sum(arm["implementation"]["status"] == "completed" for arm in result.values()) == 4
    assert {arm["implementation"]["preflight"]["cap"] for arm in result.values()} == {CAP}
    worst = max(item["preflight"]["required"] for arm in result.values()
                for item in (arm["navigation"].get("ledger") or []))
    assert worst == CAP
    assert config["execution"]["num_ctx"] == 4096
