"""Version 2 contract verification with synthetic inputs and offline transports."""

from dataclasses import replace
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from local_assistant.evaluation.repository_navigation import context_amendment, experiment, readiness
from local_assistant.evaluation.repository_navigation.context_amendment import (
    APPROVAL_SHA256, ContextAmendment, TokenContext,
)
from local_assistant.evaluation.repository_navigation.controller import (
    Benchmark, Reply, V2_FREEZE_SHA256, digest, navigate, snapshot_tree, wire,
)
from local_assistant.evaluation.repository_navigation.grader import grade
from local_assistant.evaluation.repository_navigation.offline import render
from local_assistant.evaluation.repository_navigation.submission import extract

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "evals/fixtures/repository_navigation_v1"
CAP = 5126
RUNTIME_VERSION = "0.0.0"
MODEL_ROOT = os.environ.get("TASK_TRACKER_MODEL_ROOT")
SEARCH = Reply(wire({"action": "search_code", "query": '"'}))
FINISH = Reply(wire({"action": "finish"}))


@pytest.fixture
def parent():
    return Benchmark.load(ROOT)


@pytest.fixture
def v2():
    return Benchmark.load(ROOT, 2)


@pytest.fixture
def config():
    return json.loads((ROOT / "config/model_roles.example.yaml").read_bytes())


def test_frozen_inputs(parent, v2):
    fixed = {
        "freeze.json": "6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a",
        "context_amendment_1.approved.json": "454f213539a3e60c8d4e7f565280e36e62ecea59f52d071eed85d62e2acb75c2",
        "context_amendment_1.proposal.json": "29fff7c9ff5b43cfdfe6269822b215eec230acd9cd139ff959ec033af1df716f",
    }
    for name, expected in fixed.items():
        assert digest((FIXTURES / name).read_bytes()) == expected
    for path, key in (
        (ROOT / "evals/cases/repository_navigation_v1.json", "case_sha256"),
        (FIXTURES / "manifest.json", "manifest_sha256"),
        (ROOT / parent.freeze["context_contract_path"], "context_contract_sha256"),
        (ROOT / parent.freeze["review_contract_path"], "review_contract_sha256"),
    ):
        assert digest(path.read_bytes()) == parent.freeze[key]
    for key in (
        "case_sha256", "manifest_sha256", "request_sha256", "fixture_tree_sha256",
        "reference_tree_sha256", "navigation_system_sha256", "implementation_system_sha256",
        "review_contract_path", "review_contract_sha256", "model_limit_evidence",
        "navigation_calls_max", "implementation_calls_exact_for_complete_experiment",
        "optional_control_calls", "retries", "repairs", "fallbacks",
    ):
        assert v2.freeze[key] == parent.freeze[key]
    assert v2.freeze["parent_freeze_sha256"] == fixed["freeze.json"]
    assert digest((ROOT / v2.freeze["context_contract_path"]).read_bytes()) == v2.freeze["context_contract_sha256"]
    assert v2.freeze["context_amendment_approval_sha256"] == fixed["context_amendment_1.approved.json"]
    assert v2.freeze["inference_authorized"] is False
    assert parent.version == 1 and v2.version == 2
    with pytest.raises(ValueError, match="unknown repository-navigation contract version"):
        Benchmark.load(ROOT, 3)


def test_navigation_is_identical(parent, v2):
    assert v2.fixture == parent.fixture
    assert v2.case == parent.case
    assert v2.navigation_system == parent.navigation_system
    assert v2.implementation_system == parent.implementation_system
    assert v2.initial() == parent.initial()
    assert navigate(v2, [SEARCH] * 7 + [FINISH]) == navigate(parent, [SEARCH] * 7 + [FINISH])


@pytest.mark.parametrize("condition, read_count", [("A", 0), ("B", 6), ("B", 2), ("B", 0)])
def test_implementation_only_changes_delimiters(parent, v2, condition, read_count):
    files = sorted(path for path in parent.fixture if path.endswith(".py"))
    script = [Reply(wire({"action": "read_file", "path": path})) for path in files[:read_count]]
    navigation = navigate(parent, script + [FINISH]) if condition == "B" else None
    old, old_provenance = parent.final(condition, navigation)
    new, new_provenance = v2.final(condition, navigation)
    assert new_provenance == old_provenance
    assert new[0] == old[0]
    prompt = new[1]["content"]
    assert prompt.endswith("</file>")
    assert not re.search(r"^=== .* ===$", prompt, re.MULTILINE)
    converted = re.sub(r'<file path="([^"]+)">\n', r"=== \1 ===\n", prompt).replace("</file>", "")
    assert converted.encode() == old[1]["content"].encode()


@pytest.mark.parametrize("path", ["README.md", "cli.py"])
def test_missing_final_newline_is_rejected(v2, path):
    fixture = {**v2.fixture, path: v2.fixture[path].rstrip(b"\n")}
    with pytest.raises(ValueError, match=f"trailing newline: {path}"):
        replace(v2, fixture=fixture).final("A")


def test_vectors_reproduce_frozen_maximums(parent, v2):
    delta = {"A_implementation": 5 * 15, "B_implementation": 7 * 15}
    for label, messages in readiness.vectors(v2).items():
        expected = v2.freeze["context"]["maximums"][label]
        gate = v2.preflight(messages, navigation=label.endswith("_navigation"))
        assert {"message_count": len(messages),
                **{key: gate[key] for key in ("bytes", "required", "sha256")}} == expected
        prior = parent.freeze["context"]["maximums"][label]
        if label in delta:
            assert prior["bytes"] == {"A_implementation": 4433, "B_implementation": 4837}[label]
            assert expected["bytes"] == prior["bytes"] + delta[label]
        else:
            assert expected == prior


def test_extraction_contract(v2):
    manifest = json.loads((FIXTURES / "manifest.json").read_bytes())
    reference = snapshot_tree(FIXTURES / "reference/task_tracker", manifest["reference"]["files"],
                              v2.freeze["reference_tree_sha256"])
    response = "".join(f"{name}\n```python\n{reference[name].decode()}```\n"
                       for name in ("cli.py", "service.py"))
    assert extract(response)["violations"] == []
    result = grade(v2, response.replace("cli.py\n", "=== cli.py ===\n", 1),
                   executor=lambda *_: pytest.fail("rejected extraction must never execute"))
    assert result["extraction"] == "rejected"
    assert "unknown or duplicate output path" in result["reason"]


def synthetic_count(_metadata, rendered):
    return len(rendered.encode()) // 8


class StubAmendment:
    """Use the approved record with synthetic token counts and no model files."""

    def __init__(self, record, approval_sha256=APPROVAL_SHA256):
        self.record = record
        self.cap = record["shared_num_ctx"]
        self.approval_sha256 = approval_sha256

    def for_model(self, model, _expected):
        return TokenContext(self.record, model, {}, {})


def scripted_runtime(benchmark, monkeypatch, tmp_path):
    models = benchmark.freeze["model_limit_evidence"]["models"]
    log = tmp_path / "runner.log"
    log.write_text("server started\n")
    calls = []
    scripts = {model: iter([SEARCH] * 7 + [FINISH]) for model in models}

    def endpoint(_base_url, path, **_kwargs):
        if path == "/api/version":
            return {"version": RUNTIME_VERSION}
        assert path == "/api/ps"
        return {"models": []}

    def build(config, name, *, installed, metadata, num_predict):
        assert config["execution"]["num_ctx"] == CAP and config["execution"]["keep_alive"] == 0

        class Client:
            def invoke(self, messages):
                sent = experiment.as_wire(messages)
                calls.append((name, num_predict, sent))
                with log.open("a") as stream:
                    stream.write(f"n_seq_max = 1\nn_ctx_seq = {CAP}\n")
                tokens = synthetic_count(None, render(name, sent))
                content = next(scripts[name]).content if num_predict == 128 else "scripted"
                return AIMessage(content=content, response_metadata={
                    "done_reason": "stop", "eval_count": 1, "prompt_eval_count": tokens,
                })

        return Client()

    monkeypatch.setattr(context_amendment, "token_count", synthetic_count)
    monkeypatch.setattr(experiment, "request_json", endpoint)
    monkeypatch.setattr(experiment.subprocess, "run",
                        lambda *_a, **_k: SimpleNamespace(stdout=experiment.IMAGE + "\n"))
    monkeypatch.setattr(experiment, "ensure_model_installed",
                        lambda _config, model: {model: models[model]["digest"]})
    monkeypatch.setattr(experiment, "build_chat_model", build)
    monkeypatch.setattr(experiment, "grade_implementation",
                        lambda _benchmark, _implementation: {"behavior": "pass", "combined": True})
    return log, calls


@pytest.mark.parametrize("version", [1, 2])
def test_scripted_matrix(version, config, monkeypatch, tmp_path):
    benchmark = Benchmark.load(ROOT, version)
    log, calls = scripted_runtime(benchmark, monkeypatch, tmp_path)
    record = ContextAmendment.load(ROOT, tmp_path).record
    journal = []
    report = experiment.run_matrix(benchmark, config, log, StubAmendment(record),
                                   RUNTIME_VERSION, journal=journal.append)
    assert report["summary"]["complete_experiment"]
    assert report["summary"]["navigation_attempts"] == 16
    assert report["summary"]["implementation_attempts"] == 4
    assert len(calls) == len(journal) == 20
    if version == 1:
        assert "contract_version" not in report
        assert list(report) == ["arms", "summary", "freeze_sha256", "amendment_sha256", "shared_num_ctx"]
    else:
        assert report["contract_version"] == 2
    freeze = ROOT / f"evals/fixtures/repository_navigation_v{version}/freeze.json"
    assert report["freeze_sha256"] == digest(freeze.read_bytes())
    assert report["amendment_sha256"] == APPROVAL_SHA256
    gates = [row["preflight"] for arm in report["arms"] for row in arm["telemetry"]]
    assert len(gates) == 20 and all(gate["cap"] == CAP for gate in gates)
    for call, entry, gate in zip(calls, journal, gates, strict=True):
        name, reserve, sent = call
        assert (name, reserve) == (entry["model"], entry["num_predict"])
        assert digest(wire(sent).encode()) == entry["request_sha256"] == gate["sha256"]
    implementations = [sent for _, reserve, sent in calls if reserve == 1024]
    for arm, sent in zip(report["arms"], implementations, strict=True):
        assert sent == arm["implementation"]["messages"]
        assert sent == benchmark.final(arm["condition"], arm["navigation"])[0]


def test_fake_transport(v2, config):
    capped = replace(v2, token_context=SimpleNamespace(cap=CAP))
    for model in v2.freeze["model_limit_evidence"]["models"]:
        conf = experiment.frozen_config(config, capped, model)
        for label, messages in readiness.vectors(v2).items():
            reserve = 128 if label.endswith("_navigation") else 1024
            evidence = readiness.fake_transport(conf, model, reserve, messages, CAP)
            assert (evidence["num_ctx"], evidence["num_predict"], evidence["requests"]) == (CAP, reserve, 1)


def test_entry_point_clearance(parent, v2, config, monkeypatch, tmp_path, capsys):
    log = tmp_path / "runner.log"
    log.touch()
    clearance = tmp_path / "readiness.json"
    # Exercise the output boundary entirely below the pytest temporary directory.
    output = tmp_path / "work/local/repository-navigation/scored/out.json"
    monkeypatch.setattr(experiment, "ROOT", tmp_path)
    monkeypatch.setattr(experiment.Benchmark, "load", lambda _repo, version=1: {1: parent, 2: v2}[version])
    record = ContextAmendment.load(ROOT, tmp_path).record
    monkeypatch.setattr(experiment.ContextAmendment, "load", lambda *_: StubAmendment(record))
    unexpected = lambda *_a, **_k: pytest.fail("the gate must precede any runtime work")
    monkeypatch.setattr(experiment, "run_matrix", unexpected)
    monkeypatch.setattr(experiment, "runtime_gate", unexpected)
    monkeypatch.setattr(experiment, "load_effective_config", unexpected)
    monkeypatch.setattr(experiment, "request_json", unexpected)
    go = {
        "status": "go", "freeze_sha256": v2.freeze_sha256, "contract_version": 2,
        "model_digests": {name: spec["digest"] for name, spec in
                          v2.freeze["model_limit_evidence"]["models"].items()},
        "amendment_sha256": APPROVAL_SHA256, "shared_num_ctx": CAP,
        "runner_log_path_sha256": digest(str(log.resolve()).encode()),
        "gates": dict.fromkeys(("template", "fake_transport", "memory", "runner_log"), True),
    }
    v2_args = ["--contract-version", "2"]
    amended = ["--context-amendment-1", "--model-root", str(tmp_path)]
    approved = ["--approve-inference"]

    def run(evidence, *flags):
        clearance.write_text(json.dumps(evidence))
        return experiment.main(["--readiness", str(clearance), "--runner-log", str(log),
                                "--output", str(output), "--readiness-sha256",
                                digest(clearance.read_bytes()), *flags])

    for evidence, flags in (
        ({**go, "freeze_sha256": parent.freeze_sha256, "contract_version": 1}, v2_args),
        ({**go, "freeze_sha256": parent.freeze_sha256}, v2_args),
        (go, []),
        ({**go, "contract_version": 1}, v2_args),
    ):
        assert run(evidence, *flags, *amended, *approved) == 2
        assert json.loads(capsys.readouterr().out) == {
            "status": "blocked", "reason": "readiness_gate", "generation_calls": 0,
        }
    with pytest.raises(SystemExit) as error:
        run(go, *v2_args, *approved)
    assert error.value.code == 2 and "requires --context-amendment-1" in capsys.readouterr().err
    with pytest.raises(SystemExit) as error:
        run(go, *v2_args, *amended)
    assert error.value.code == 2 and "explicit --approve-inference" in capsys.readouterr().err
    assert not output.parent.exists()

    def matrix(benchmark, _config, _log, amendment, runtime_version, *_a, **_k):
        assert benchmark is v2 and amendment.cap == CAP and runtime_version == RUNTIME_VERSION
        return {"summary": {"complete_experiment": True}}

    monkeypatch.setattr(experiment, "run_matrix", matrix)
    monkeypatch.setattr(experiment, "load_effective_config", lambda: config)
    monkeypatch.setattr(experiment, "runtime_gate", lambda *_: {"version": RUNTIME_VERSION})
    assert run(go, *v2_args, *amended, *approved) == 0


def test_readiness_requires_amendment(tmp_path):
    with pytest.raises(ValueError, match="requires context amendment 1"):
        readiness.audit(tmp_path, None, None, version=2)


def unexpected_work(*_args, **_kwargs):
    pytest.fail("amendment binding must precede runtime and model work")


def test_matrix_requires_amendment(v2, config, monkeypatch, tmp_path):
    monkeypatch.setattr(experiment.subprocess, "run", unexpected_work)
    with pytest.raises(ValueError, match="requires context amendment 1"):
        experiment.run_matrix(v2, config, tmp_path / "runner.log")


def test_amendment_load_verifies_expected_hash(v2, tmp_path):
    with pytest.raises(ValueError, match="frozen input hash mismatch"):
        ContextAmendment.load(ROOT, tmp_path, "0" * 64)
    expected = v2.freeze["context_amendment_approval_sha256"]
    assert ContextAmendment.load(ROOT, tmp_path, expected).approval_sha256 == expected


def test_mismatched_amendment_binding(v2, config, monkeypatch, tmp_path, capsys):
    other = replace(v2, freeze={**v2.freeze, "context_amendment_approval_sha256": "0" * 64})
    amendment = StubAmendment(ContextAmendment.load(ROOT, tmp_path).record)
    log = tmp_path / "runner.log"
    log.touch()
    monkeypatch.setattr(experiment.subprocess, "run", unexpected_work)
    with pytest.raises(ValueError, match="approval does not match"):
        experiment.run_matrix(other, config, log, amendment, RUNTIME_VERSION)

    monkeypatch.setattr(readiness.Benchmark, "load", lambda *_: other)
    monkeypatch.setattr(readiness, "pinned_model", unexpected_work)
    with pytest.raises(ValueError, match="approval does not match"):
        readiness.audit(tmp_path, None, None, amendment, version=2)

    clearance = tmp_path / "readiness.json"
    clearance.write_text(json.dumps({
        "status": "go", "contract_version": 2, "freeze_sha256": other.freeze_sha256,
        "model_digests": {name: spec["digest"] for name, spec in
                          other.freeze["model_limit_evidence"]["models"].items()},
        "amendment_sha256": APPROVAL_SHA256, "shared_num_ctx": CAP,
        "runner_log_path_sha256": digest(str(log.resolve()).encode()),
        "gates": dict.fromkeys(("template", "fake_transport", "memory", "runner_log"), True),
    }))
    monkeypatch.setattr(experiment, "ROOT", tmp_path)
    for name in ("run_matrix", "runtime_gate", "load_effective_config", "request_json"):
        monkeypatch.setattr(experiment, name, unexpected_work)
    args = [
        "--contract-version", "2", "--context-amendment-1", "--model-root", str(tmp_path),
        "--readiness", str(clearance), "--readiness-sha256", digest(clearance.read_bytes()),
        "--runner-log", str(log), "--approve-inference",
        "--output", str(tmp_path / "work/local/repository-navigation/scored/out.json"),
    ]
    load = ContextAmendment.load

    def load_approval(_repo, model_root, approval_sha256):
        assert approval_sha256 == other.freeze["context_amendment_approval_sha256"]
        return load(ROOT, model_root, approval_sha256)

    for loader in (load_approval, lambda *_: amendment):
        monkeypatch.setattr(experiment.ContextAmendment, "load", loader)
        assert experiment.main(args) == 2
        assert json.loads(capsys.readouterr().out) == {
            "status": "blocked", "reason": "amendment_binding", "generation_calls": 0,
        }


def patch_synthetic_audit(monkeypatch, benchmark, *, short_count=False):
    def pinned_model(_root, _name, expected):
        return {
            "general.architecture": "synthetic",
            "synthetic.embedding_length": 64,
            "synthetic.attention.head_count": 4,
            "synthetic.attention.head_count_kv": 2,
            "synthetic.block_count": 4,
            "synthetic.context_length": CAP,
        }, {
            "manifest_sha256": expected["digest"], "template_sha256": "synthetic",
            "metadata_prefix_sha256": "synthetic", "weight_size_bytes": 1024,
            "weight_blob_digest_from_manifest": "synthetic",
        }

    proposal = json.loads((FIXTURES / "context_amendment_1.proposal.json").read_bytes())["proposed_context"]
    largest = readiness.vectors(benchmark)["eighth_navigation"]
    limits = {
        model: (
            len(render(model, largest).encode()),
            proposal[re.sub(r"[^a-z0-9]", "_", model) + "_request_plus_reserve_upper_bound"] - 128,
        )
        for model in benchmark.freeze["model_limit_evidence"]["models"]
    }

    def count(_metadata, rendered):
        model = "qwen3:8b" if rendered.endswith("<think>\n\n</think>\n\n") else "qwen2.5-coder:7b"
        size = len(rendered.encode())
        largest_size, largest_count = limits[model]
        tokens = size * largest_count // largest_size
        return tokens - int(short_count and model == "qwen3:8b" and size == largest_size)

    monkeypatch.setattr(readiness, "pinned_model", pinned_model)
    monkeypatch.setattr(readiness, "token_count", count)
    monkeypatch.setattr(context_amendment, "token_count", count)


@pytest.mark.parametrize("amended", [False, True])
def test_v1_audit_keys(parent, monkeypatch, tmp_path, amended):
    patch_synthetic_audit(monkeypatch, parent)
    amendment = StubAmendment(ContextAmendment.load(ROOT, tmp_path).record) if amended else None
    result = readiness.audit(tmp_path, None, None, amendment)
    expected = {"status", "freeze_sha256", "model_digests", "models", "gates", "gpu",
                "generation_calls", "models_loaded", "reason"}
    if amended:
        expected |= {"amendment_sha256", "amendment_proposal_sha256", "shared_num_ctx", "runner_log",
                     "runner_log_path_sha256", "runtime", "inference_authorized"}
    assert "contract_version" not in result
    assert result.keys() == expected


def test_v2_synthetic_audit(v2, monkeypatch, tmp_path):
    patch_synthetic_audit(monkeypatch, v2)
    amendment = StubAmendment(ContextAmendment.load(ROOT, tmp_path).record)
    result = readiness.audit(tmp_path, None, None, amendment, version=2)
    assert result["status"] == "no_go" and result["generation_calls"] == 0
    assert result["contract_version"] == 2 and result["freeze_sha256"] == V2_FREEZE_SHA256
    assert result["amendment_sha256"] == v2.freeze["context_amendment_approval_sha256"]
    assert result["inference_authorized"] is False
    for model in result["models"].values():
        for row in model["requests"].values():
            assert row["required"] <= CAP and row["runtime_parity_allowance"] == 32
            assert row["wire"]["num_ctx"] == CAP and row["wire"]["requests"] == 1


def test_v2_audit_checks_proposal_bound(v2, monkeypatch, tmp_path):
    patch_synthetic_audit(monkeypatch, v2, short_count=True)
    amendment = StubAmendment(ContextAmendment.load(ROOT, tmp_path).record)
    with pytest.raises(AssertionError):
        readiness.audit(tmp_path, None, None, amendment, version=2)


@pytest.mark.skipif(not MODEL_ROOT, reason="explicit pinned-model metadata validation")
def test_pinned_tokenizers_fit_the_approved_cap(v2, tmp_path):
    model_root = Path(MODEL_ROOT)
    result = readiness.audit(model_root, None, None, ContextAmendment.load(ROOT, model_root), version=2)
    assert result["status"] == "no_go" and result["generation_calls"] == 0
    assert result["contract_version"] == 2 and result["freeze_sha256"] == v2.freeze_sha256
    for model in result["models"].values():
        for row in model["requests"].values():
            assert row["required"] <= CAP and row["runtime_parity_allowance"] == 32
            assert row["wire"]["num_ctx"] == CAP and row["wire"]["requests"] == 1
