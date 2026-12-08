"""Script-only navigation, plus opt-in tests in the pinned local container."""

from contextlib import contextmanager
import json
import os
from pathlib import Path

import pytest

from local_assistant.evaluation.repository_navigation import controller
from local_assistant.evaluation.repository_navigation.controller import (
    Benchmark, Reply, act, navigate, parse, scripted_implementation, scripted_matrix, snapshot_tree, wire,
)
from local_assistant.evaluation.repository_navigation.grader import (
    grade, invocation_command,
)
from local_assistant.evaluation.repository_navigation.submission import applied_workspace, extract

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "evals/fixtures/repository_navigation_v1"


@pytest.fixture
def benchmark():
    return Benchmark.load(ROOT)


def reply(action, **kwargs):
    return Reply(wire({"action": action, **kwargs}))


def reference_response():
    manifest = json.loads((FIXTURES / "manifest.json").read_bytes())
    ref = snapshot_tree(FIXTURES / "reference/task_tracker", manifest["reference"]["files"],
                        manifest["reference"]["tree_sha256"])
    return "".join(f"{name}\n```python\n{ref[name].decode()}```\n" for name in ("cli.py", "service.py"))


@pytest.mark.parametrize("raw", [
    '[]', '{"action":"finish","action":"finish"}', '{"action":"finish","extra":0}',
    '{"action":"read_file"}', '{"action":"finish"} {}', 'before {"action":"finish"}',
    '{"action":[]}', '{"action":"run_shell","command":"ls"}',
])
def test_malformed(raw):
    assert parse(raw) is None


@pytest.mark.parametrize("path", [
    "../service.py", "/etc/passwd", "reference/task_tracker/service.py",
    "README.md", "notes.md", "./service.py", "grader.py", None,
])
def test_scope(benchmark, path):
    assert act(benchmark.fixture, {"action": "read_file", "path": path})["error"]["code"] == "disallowed_path"


def test_snapshot_rejects_symlink(benchmark, tmp_path):
    manifest = json.loads((FIXTURES / "manifest.json").read_bytes())
    for name, data in benchmark.fixture.items():
        if name == "cli.py":
            (tmp_path / name).symlink_to(FIXTURES / "task_tracker" / name)
        else:
            (tmp_path / name).write_bytes(data)
    with pytest.raises(ValueError, match="regular file"):
        snapshot_tree(tmp_path, manifest["files"], manifest["tree_sha256"])


def test_search_and_read_limits(benchmark):
    files = benchmark.fixture
    assert act(files, {"action": "list_files"})["paths"] == sorted(files)
    result = act(files, {"action": "search_code", "query": "list_tasks"})
    keys = [(row["path"], row["line"]) for row in result["matches"]]
    assert keys == sorted(keys) and keys
    assert not act(files, {"action": "search_code", "query": "LIST_TASKS"})["matches"]
    for query in (" ", "x" * 81, None, "\ud800"):
        assert act(files, {"action": "search_code", "query": query})["error"]["code"] == "invalid_query"
    small = act({"x.py": b"x\n" * 21}, {"action": "search_code", "query": "x"})
    assert len(small["matches"]) == 20 and small["limit_reason"] == "match_cap"
    long = act({"x.py": b"x" * 4096}, {"action": "search_code", "query": "x"})
    assert long["matches"] == [] and long["limit_reason"] == "byte_cap"
    assert len(wire(long).encode()) <= 4096
    big = act({"x.py": b"x" * 8193}, {"action": "read_file", "path": "x.py"})
    assert big["error"]["code"] == "file_too_large"


def assert_maximum(benchmark, key, messages, *, nav=False):
    measured = benchmark.preflight(messages, navigation=nav)
    expected = benchmark.freeze["context"]["maximums"][key]
    assert len(messages) == expected["message_count"]
    assert {k: measured[k] for k in ("bytes", "required", "sha256")} == {
        k: expected[k] for k in ("bytes", "required", "sha256")
    }
    assert measured["status"] == "ready"


def test_frozen_vectors_and_eighth_decision(benchmark):
    assert_maximum(benchmark, "initial_navigation", benchmark.initial(), nav=True)
    search = reply("search_code", query='"')
    run = navigate(benchmark, [search] * 7 + [reply("finish"), RuntimeError()])
    assert run["status"] == "finished" and run["decisions"] == 8
    assert_maximum(benchmark, "eighth_navigation", run["messages"][:-2], nav=True)
    assert_maximum(benchmark, "A_implementation", benchmark.final("A")[0])
    paths = sorted(p for p in benchmark.fixture if p.endswith(".py"))
    run = navigate(benchmark, [reply("read_file", path=p) for p in reversed(paths)] + [reply("finish")])
    assert_maximum(benchmark, "B_implementation", benchmark.final("B", run)[0])


def test_transcript_and_termination(benchmark):
    script = [Reply("secret garbage"), Reply("secret truncated", True),
              reply("search_code", query="list_tasks"), reply("read_file", path="store.py"),
              reply("list_files"), reply("read_file", path="store.py"),
              reply("read_file", path="service.py"), reply("read_file", path="models.py"),
              reply("finish")]
    run = navigate(benchmark, script)
    assert run["status"] == "budget_exhausted" and run["decisions"] == 8
    assert [x["result"]["error"]["code"] for x in run["ledger"][:2]] == ["invalid_action", "truncated"]
    messages, provenance = benchmark.final("B", run)
    assert [(a["path"], a["decision"]) for a in provenance] == [
        ("models.py", 8), ("service.py", 7), ("store.py", 4)
    ]
    assert all(x not in wire(messages) for x in ("secret garbage", "search_code", "parse_args"))
    assert len(benchmark.final("B", navigate(benchmark, [reply("finish")]))[1]) == 0
    assert navigate(benchmark, [TimeoutError()])["status"] == "infrastructure_incomplete"


def test_preflight_blocks_without_consuming_script(benchmark):
    benchmark.freeze["context"]["shared_num_ctx"] = 100
    def never():
        pytest.fail("preflight must precede scripted generation")
        yield
    run = navigate(benchmark, never())
    assert run["status"] == "context_limit" and run["decisions"] == 0
    assert run["blocked_preflight"]["status"] == "blocked"


def test_actual_implementation_assembly_without_inference(benchmark):
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    config["execution"]["num_ctx"] = 22830
    data = scripted_implementation(benchmark, "A", config, Reply("example"))
    assert data["status"] == "completed"
    assert data["messages"] == benchmark.final("A")[0]
    assert scripted_implementation(benchmark, "A", config, Reply("", True))["status"] == "truncated"
    config["execution"]["num_ctx"] = 8192
    assert scripted_implementation(benchmark, "A", config, Reply(""))["status"] == "blocked"


def test_extract_apply_and_scope(benchmark):
    source = "x = 1\r\n"
    result = extract(f"comment\n```python\ncli.py\n```python\n{source}```\n")
    assert result["files"] == {"cli.py": source.encode()}
    assert result["violations"] == ["inside_fence_filename", "nested_opener", "outside_content"]
    with applied_workspace(benchmark, result) as (path, report):
        assert (path / "cli.py").read_bytes() == source.encode()
        assert (path / "service.py").read_bytes() == benchmark.fixture["service.py"]
        assert report["missing"] == ["service.py"] and not report["format_compliant"]
    assert not path.exists()
    for bad in ("", "unknown.py\n```python\nx=1\n```\n", "cli.py\n```python\nx=1", reference_response() * 2):
        with pytest.raises(ValueError):
            extract(bad)


def test_observer_mount_boundary(tmp_path):
    command = invocation_command(tmp_path / "fixture", tmp_path / "observer", "test", 1000, 1000)
    assert "--read-only" in command and "--pull" in command
    assert command[command.index("--network") + 1] == "none"
    mounts = [command[i + 1] for i, value in enumerate(command) if value == "--mount"]
    assert len(mounts) == 2
    assert all(mount.endswith(",readonly") for mount in mounts)
    assert all("reference" not in mount and "answers" not in mount for mount in mounts)


@pytest.mark.parametrize("fault", ["stale", "missing", "schema", "candidate_timeout", "infrastructure_failure"])
def test_unavailable_inventory_cannot_pass(benchmark, fault):
    @contextmanager
    def executor(workspace, specs, timeout):
        run = {"status": "received", "invocation": "new"}
        if fault in ("candidate_timeout", "infrastructure_failure"):
            run["status"] = fault
        else:
            run["payload"] = wire({
                "invocation": "old" if fault == "stale" else "new",
                "schema": 0 if fault == "schema" else 1,
                "observations": {} if fault == "missing" else {name: {} for name in specs},
            })
        yield run
    result = grade(benchmark, reference_response(), executor=executor)
    assert result["behavior"] == "ungraded" and not result["combined"]
    assert not result["execution_health"] and not result["check_completeness"]
    assert set(result["checks"].values()) == {"could_not_run"}


@pytest.mark.skipif(os.environ.get("TASK_TRACKER_DOCKER") != "1", reason="explicit isolated validation")
@pytest.mark.parametrize("variant", [
    "reference", "alternative", "unstable", "truthiness", "manual_parser",
    "invalid_before_service", "mutation", "exception_mutation", "typeerror", "missing_interface",
    "import_crash", "format", "timeout",
])
def test_pinned_evaluator(benchmark, variant):
    response = reference_response()
    edits = {
        "alternative": ("return sorted(tasks, key=lambda task: _PRIORITY_RANK[task[\"priority\"]])",
                        "return [task for p in ('high', 'medium', 'low') for task in tasks if task['priority'] == p]"),
        "unstable": ("return sorted(tasks, key=", "return sorted(list(reversed(tasks)), key="),
        "truthiness": ("if sort is None:", "if not sort:"),
        "manual_parser": ("parser.parse_args(argv)", "__import__('types').SimpleNamespace(sort=None)"),
        "invalid_before_service": ("args = parser.parse_args(argv)", "service.list_tasks()\n    args = parser.parse_args(argv)"),
        "mutation": ("tasks = load_tasks()", "from store import TASKS\n    TASKS.reverse()\n    tasks = load_tasks()"),
        "exception_mutation": ("raise ValueError", "from store import TASKS\n    TASKS.reverse()\n    raise ValueError"),
        "typeerror": ("if sort == \"priority\":", "if sort == \"priority\":\n        raise TypeError('body')"),
        "missing_interface": ("def list_tasks(sort=None):", "def list_tasks():\n    sort = None"),
        "import_crash": ("from store import load_tasks", "raise RuntimeError('import')"),
        "timeout": ("from store import load_tasks", "from store import load_tasks\nwhile True: pass"),
    }
    if variant in edits:
        old, new = edits[variant]
        assert old in response
        response = response.replace(old, new, 1)
    if variant == "format":
        response = "extra prose\n" + response
    result = grade(benchmark, response, timeout=6 if variant == "timeout" else 25)
    if variant == "timeout":
        assert result["execution_status"] == "candidate_timeout", result
        assert result["behavior"] == "ungraded" and not result["check_completeness"]
        return
    assert result["execution_health"] and result["check_completeness"], result
    targeted = {
        "unstable": ("service_varied_'priority'", "fail"),
        "truthiness": ("service_fixture_''", "fail"),
        "manual_parser": ("cli_default", "fail"),
        "invalid_before_service": ("delegate_invalid", "fail"),
        "mutation": ("service_fixture_'omitted'", "fail"),
        "exception_mutation": ("service_fixture_'bogus'", "fail"),
        "typeerror": ("service_fixture_'priority'", "error"),
        "missing_interface": ("service_fixture_'priority'", "blocked"),
        "import_crash": ("service_fixture_'priority'", "error"),
    }
    if variant in targeted:
        name, outcome = targeted[variant]
        assert result["checks"][name] == outcome and not result["combined"], result
    else:
        assert result["behavior"] == "pass", result
        assert result["combined"] == (variant != "format")


def test_frozen_twenty_call_matrix(benchmark):
    config = json.loads((ROOT / "config/model_roles.example.yaml").read_text())
    models = benchmark.freeze["model_limit_evidence"]["models"]
    worst = reply("search_code", query='"')
    result = scripted_matrix(
        benchmark, config,
        {model: [worst] * 7 + [reply("finish"), RuntimeError()] for model in models},
        {(model, arm): Reply("scripted") for model in models for arm in ("A", "B")},
    )
    assert len(result) == 4
    assert sum(arm["navigation"]["decisions"] for arm in result.values()) == 16
    assert sum(arm["implementation"]["status"] == "completed" for arm in result.values()) == 4
    assert {arm["implementation"]["preflight"]["cap"] for arm in result.values()} == {22830}
    assert config["execution"]["num_ctx"] == 4096


@pytest.mark.parametrize("status", ["blocked", "truncated", "infrastructure_incomplete"])
def test_no_execution_for_incomplete_generation(benchmark, status):
    from local_assistant.evaluation.repository_navigation.grader import grade_implementation

    def never(*args):
        pytest.fail("incomplete generation cannot reach the evaluator")

    report = grade_implementation(benchmark, {"status": status}, executor=never)
    assert report == {"extraction": "not_attempted", "behavior": "ungraded", "combined": False}


def test_recovery_preserves_unicode_and_rejects_ambiguous_fences():
    code = 'example = """\r\nline separator: \u2028``` is inside a string\r\n"""\r\n'
    recovered = extract(f"output explanation\r\n```python\r\ncli.py\r\n```python\r\n{code}```\r\n")
    assert recovered["files"]["cli.py"] == code.encode("utf-8")
    assert not recovered["semantic_repair_applied"]
    assert recovered["violations"] == ["inside_fence_filename", "nested_opener", "outside_content"]
    with pytest.raises(ValueError, match="ambiguous"):
        extract("cli.py\n```python\n```python\nx=1\n```\n")
    with pytest.raises(ValueError, match="unknown"):
        extract("notes.md\n```python\nx=1\n```\n")


def test_fake_transport_matches_frozen_context(benchmark):
    from local_assistant.evaluation.repository_navigation.experiment import frozen_config
    from local_assistant.evaluation.repository_navigation.readiness import fake_transport, vectors

    config = json.loads((ROOT / "config/model_roles.example.yaml").read_bytes())
    for model in benchmark.freeze["model_limit_evidence"]["models"]:
        for label, messages in vectors(benchmark).items():
            reserve = 128 if label.endswith("_navigation") else 1024
            capture = fake_transport(frozen_config(config, benchmark, model), model, reserve, messages, 22830)
            assert capture["num_ctx"] == 22830 and capture["requests"] == 1


def test_completion_denominators_and_runner_log(tmp_path):
    from local_assistant.evaluation.repository_navigation.experiment import completion_report, observed_context

    log = tmp_path / "runner.log"
    log.write_text("n_seq_max = 1\nn_ctx_per_seq = 22830\n")
    assert observed_context(log, 0, 22830) == 22830
    with pytest.raises(RuntimeError):
        observed_context(log, 0, 22831)
    with pytest.raises(RuntimeError):
        observed_context(log, log.stat().st_size, 22830)
    arms = []
    for status, attempted, behavior in (
        ("blocked", False, "ungraded"), ("truncated", True, "ungraded"),
        ("completed", True, "ungraded"), ("completed", True, "pass"),
    ):
        arms.append({"implementation": {"status": status, "attempted": attempted},
                     "grade": {"behavior": behavior, "combined": behavior == "pass"}})
    report = completion_report(arms)
    assert report["implementation_completion_over_planned"] == {"numerator": 2, "denominator": 4}
    assert report["implementation_completion_over_attempted"] == {"numerator": 2, "denominator": 3}
    assert report["task_success_over_planned"] == {"numerator": 1, "denominator": 4}
    assert report["graded_arms"] == 1 and not report["complete_experiment"]


def test_transcript_failure_records_its_cause(benchmark, monkeypatch):
    original = controller.wire

    def breaks_on_listing(value):
        if isinstance(value, dict) and "paths" in value:
            raise ValueError("cannot encode")
        return original(value)

    monkeypatch.setattr(controller, "wire", breaks_on_listing)
    run = navigate(benchmark, [reply("list_files")])
    assert run["status"] == "infrastructure_incomplete"
    assert run["decisions"] == 1 and len(run["ledger"]) == 1
    assert run["ledger"][-1]["stage"] == "transcript"
    assert run["ledger"][-1]["error"] == "ValueError"
    assert "result" in run["ledger"][-1]
