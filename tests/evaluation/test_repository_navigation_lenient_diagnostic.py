from contextlib import contextmanager
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory

import pytest

from local_assistant.evaluation.repository_navigation import controller, grader, submission
from local_assistant.evaluation.repository_navigation import lenient_diagnostic as diagnostic


@pytest.fixture(scope="module")
def benchmark():
    return controller.Benchmark.load(diagnostic.ROOT)


@pytest.fixture(scope="module")
def benchmark_v2():
    return controller.Benchmark.load(diagnostic.ROOT, 2)


def presented(benchmark, files):
    return "".join(benchmark.implementation_file(name, data) for name, data in files.items())


@pytest.fixture(scope="module")
def reference():
    root = diagnostic.ROOT / controller.V1_BASE
    metadata = json.loads((root / "manifest.json").read_bytes())["reference"]
    files = controller.snapshot_tree(root / metadata["root"], metadata["files"],
                                     metadata["tree_sha256"])
    return {name: files[name] for name in metadata["changed_files"]}


def block(name, code, layout="tag", fenced=False):
    header = {"contract": name, "heading": f"=== {name} ===", "tag": f'<file path="{name}">'}
    body = f"```python\n{code}```\n" if fenced else code
    return header[layout] + "\n" + body + ("</file>\n" if layout == "tag" else "")


def arm(reply, status="completed"):
    return {
        "model": "synthetic", "condition": "A",
        "implementation": {"status": status, "response": reply},
        "grade": {"extraction": "rejected", "combined": False, "nested": [None, {"score": 0}]},
    }


def never(workspace, specs, timeout):
    pytest.fail("executor invoked for an unrunnable reply")


@contextmanager
def observe_locally(workspace, specs, timeout):
    invocation = "synthetic"
    source = Path(grader.__file__).with_name("observe.py")
    with TemporaryDirectory() as directory:
        script = Path(directory) / source.name
        copyfile(source, script)
        result = subprocess.run(
            [sys.executable, "-B", str(script), invocation], cwd=workspace,
            input=controller.wire(specs).encode(), capture_output=True, check=True, timeout=timeout,
        )
    assert result.stdout.startswith(b"ready\n")
    payload = json.loads(result.stdout[len(b"ready\n"):])
    payload["observations"]["isolation"] = {
        "reference_visible": False, "answers_visible": False, "docker_socket_visible": False,
        "workspace_read_only": True, "probe_read_only": True,
    }
    yield {"status": "received", "invocation": invocation, "payload": json.dumps(payload)}


@pytest.mark.parametrize(("layout", "fenced"), [
    ("contract", True), ("heading", True), ("heading", False), ("tag", True), ("tag", False),
])
def test_recover_layouts(benchmark, layout, fenced):
    code = "VALUE = 3\n"
    reply = block("service.py", code, layout, fenced)
    flags = ("unbounded_end",) if layout == "heading" and not fenced else ()
    assert diagnostic.recover(reply, benchmark.fixture) == (
        layout, {"service.py": (code.encode(), fenced, flags)}, 0,
    )


def test_lenient_bare_header_and_non_python_fence(benchmark):
    reply = "  service.py  \n  ```Text_1+-  \npass\n  ```\n"
    with pytest.raises(ValueError):
        submission.extract(reply)
    assert diagnostic.recover(reply, benchmark.fixture) == (
        "contract", {"service.py": (b"pass\n", True, ())}, 0,
    )


def test_preserves_bytes_through_grading(benchmark):
    code = "\r\n\r\nif True:\r\n\tlabel = 'café'  \r\n"
    reply = "Some prose\n\n" + block("service.py", code) + "More prose"
    layout, recovered, outside = diagnostic.recover(reply, benchmark.fixture)
    assert (layout, recovered, outside) == ("tag", {"service.py": (code.encode(), False, ())}, 3)
    seen = []

    @contextmanager
    def capture(workspace, specs, timeout):
        seen.append((workspace / "service.py").read_bytes())
        yield {"status": "received", "invocation": "capture",
               "payload": '{"schema":1,"invocation":"capture","observations":{}}'}

    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=capture)
    assert seen == [code.encode()]
    assert entry["recovery"]["files"] == [{
        "path": "service.py", "bytes": len(code.encode()), "fenced": False,
        "sha256": controller.digest(code.encode()), "flags": [],
    }]
    assert entry["diagnostic_behaviour"]["status"] == "ran"
    assert entry["diagnostic_behaviour"]["checks"] == dict.fromkeys(
        grader.scenarios(), "could_not_run"
    )


@pytest.mark.parametrize(("reply", "reason"), [
    (block("unknown.py", "pass\n"), "unknown path"),
    (block("cli.py", "pass\n") * 2, "duplicate path"),
    ("Some prose.\n", "no recoverable files"),
    ("", "no recoverable files"),
    ('<file path="cli.py">\npass\n', "missing close tag"),
    ('<file path="cli.py">\n```python\npass\n```\nSome prose\n</file>\n', "missing close tag"),
    ("=== cli.py ===\n```python\npass\n", "incomplete block"),
    ("```text\n", "unexpected fence"),
    (" </file>\n", "unexpected close tag"),
    (block("cli.py", "pass\n") + block("service.py", "pass\n", "heading"), "mixed layouts"),
    pytest.param(block("cli.py", "=== service.py ===\npass\n"), "mixed layouts",
                 id="heading-inside-unfenced-tag"),
    pytest.param(block("cli.py", "service.py\n```text\npass\n```\n"), "mixed layouts",
                 id="bare-header-inside-unfenced-tag"),
    (block("cli.py", " \t\n"), "empty block"),
    (block("cli.py", "pass\n  ```python\n", fenced=True), "ambiguous nested fence"),
    (block("cli.py", "pass\n", fenced=True).removesuffix("</file>\n") + "Some prose\n",
     "missing close tag"),
    (block("cli.py", "pass\n  ```python\n", "heading", True), "ambiguous nested fence"),
    (block("cli.py", "\ud800\n"), "unencodable content"),
])
def test_rejected(benchmark, reply, reason):
    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=never)
    assert entry["recovery"]["status"] == "rejected"
    assert entry["recovery"]["reason"] == reason
    assert entry["diagnostic_behaviour"]["status"] == "not_run"


def test_unfenced_tag_keeps_bare_dotted_line_without_fence(benchmark):
    code = b"service.py\npass\n"
    reply = block("cli.py", code.decode())
    assert diagnostic.recover(reply, benchmark.fixture) == (
        "tag", {"cli.py": (code, False, ())}, 0,
    )


def test_surrogate_reply_digest(benchmark):
    reply = block("cli.py", "\ud800\n")
    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=never)
    assert entry["reply_sha256"] == controller.digest(reply.encode(errors="surrogatepass"))
    assert entry["recovery"]["status"] == "rejected"
    assert entry["recovery"]["reason"] == "unencodable content"


@pytest.mark.parametrize("layout", ["tag", "heading"])
@pytest.mark.parametrize("fenced", [False, True])
def test_frozen_extractor_and_grader_reject(benchmark, layout, fenced):
    reply = block("cli.py", "pass\n", layout, fenced)
    with pytest.raises(ValueError):
        submission.extract(reply)
    assert grader.grade(benchmark, reply, executor=never)["extraction"] == "rejected"


def test_tag_reference_passes_and_heading_code_fails(benchmark, benchmark_v2, reference):
    good = presented(benchmark_v2, reference)
    bad = presented(benchmark, dict.fromkeys(reference, b"pass\n"))
    for reply, expected in [(good, "pass"), (bad, "fail")]:
        result = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=observe_locally)
        behaviour = result["diagnostic_behaviour"]
        assert behaviour["status"] == "ran"
        assert behaviour["behavior"] == expected
        assert behaviour["checks"].keys() == grader.scenarios().keys()
        assert all(value == "pass" for value in behaviour["checks"].values()) == (expected == "pass")


def test_nonwritable_copies(benchmark, reference):
    good = "".join(block(name, data.decode()) for name, data in reference.items())
    copy = block("store.py", benchmark.fixture["store.py"].decode())
    entry = diagnostic.diagnose_arm(benchmark, arm(good + copy),
                                    timeout=25, executor=observe_locally)
    assert entry["recovery"]["unchanged_fixture_copies"] == ["store.py"]
    assert entry["diagnostic_behaviour"]["behavior"] == "pass"
    for reply, reason in [
        (good + block("store.py", "pass\n"), "changes a file outside the writable set"),
        (copy, "no writable file recovered"),
    ]:
        entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=never)
        assert entry["recovery"]["status"] == "recovered"
        assert entry["diagnostic_behaviour"]["status"] == "not_runnable"
        assert entry["diagnostic_behaviour"]["reason"] == reason


def test_no_final_newline_is_never_added(benchmark):
    code = b"pass"
    entry = diagnostic.diagnose_arm(benchmark, arm(block("cli.py", code.decode(), "heading")),
                                    timeout=25, executor=never)
    assert entry["recovery"]["files"] == [
        {"path": "cli.py", "fenced": False, "bytes": len(code), "sha256": controller.digest(code),
         "flags": ["unbounded_end"]}
    ]
    assert entry["diagnostic_behaviour"]["status"] == "not_runnable"
    assert entry["diagnostic_behaviour"]["reason"] == "cannot be passed to the grader unaltered"


@pytest.mark.parametrize(("fixture_name", "layout"), [("benchmark", "heading"), ("benchmark_v2", "tag")])
def test_fixture_echo_is_byte_identical(request, fixture_name, layout):
    benchmark = request.getfixturevalue(fixture_name)
    inventory = benchmark.fixture
    last = next(reversed(inventory))
    reply = presented(benchmark, inventory)
    assert diagnostic.recover(reply, inventory) == (
        layout,
        {name: (data, False, ("unbounded_end",) if layout == "heading" and name == last else ())
         for name, data in inventory.items()},
        len(inventory) if layout == "heading" else 1,
    )


def test_heading_separator_removes_only_one_blank(benchmark):
    files = {"cli.py": b"pass\n \t\n", "service.py": b"pass\n"}
    reply = presented(benchmark, files)
    assert diagnostic.recover(reply, benchmark.fixture) == (
        "heading", {"cli.py": (files["cli.py"], False, ()),
                    "service.py": (files["service.py"], False, ("unbounded_end",))}, 2,
    )


def test_final_heading_keeps_trailing_prose(benchmark, reference):
    last = next(reversed(reference))
    trailing = "\n# trailing prose  \n"
    reply = presented(benchmark, reference) + trailing
    _, files, _ = diagnostic.recover(reply, benchmark.fixture)
    assert files[last] == (reference[last] + trailing.encode(), False, ("unbounded_end",))
    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=observe_locally)
    assert {file["path"]: file["flags"] for file in entry["recovery"]["files"]} == {
        name: ["unbounded_end"] if name == last else [] for name in reference
    }


def test_heading_nonwritable_copy(benchmark, reference):
    reply = presented(benchmark, {"store.py": benchmark.fixture["store.py"], **reference})
    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=observe_locally)
    assert entry["recovery"]["unchanged_fixture_copies"] == ["store.py"]
    assert entry["diagnostic_behaviour"]["status"] == "ran"
    assert entry["diagnostic_behaviour"]["behavior"] == "pass"


@pytest.mark.parametrize("fixture_name", ["benchmark", "benchmark_v2"])
def test_unfenced_writable_file_with_fence_is_not_runnable(request, fixture_name):
    benchmark = request.getfixturevalue(fixture_name)
    code = b"pass\n```\n"
    reply = presented(benchmark, {"cli.py": code})
    _, files, _ = diagnostic.recover(reply, benchmark.fixture)
    flags = ("unbounded_end",) if benchmark.version == 1 else ()
    assert files == {"cli.py": (code, False, flags)}
    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=never)
    assert entry["recovery"]["status"] == "recovered"
    assert entry["diagnostic_behaviour"]["status"] == "not_runnable"
    assert entry["diagnostic_behaviour"]["reason"] == "cannot be passed to the grader unaltered"


def test_tag_missing_intermediate_close(benchmark_v2, reference):
    reply = presented(benchmark_v2, reference).replace("</file>", "", 1)
    entry = diagnostic.diagnose_arm(benchmark_v2, arm(reply), timeout=25, executor=never)
    assert entry["recovery"]["status"] == "rejected"
    assert entry["recovery"]["reason"] == "missing close tag"
    assert entry["diagnostic_behaviour"]["status"] == "not_run"


def test_fenced_tag_missing_final_close_passes(benchmark_v2, reference):
    last = next(reversed(reference))
    files = {**reference, last: b"```python\n" + reference[last] + b"```\n"}
    reply = presented(benchmark_v2, files).removesuffix("</file>") + "\n \t\n"
    assert diagnostic.recover(reply, benchmark_v2.fixture) == (
        "tag", {name: (data, name == last, ("missing_close_tag",) if name == last else ())
                for name, data in reference.items()}, 3,
    )
    entry = diagnostic.diagnose_arm(benchmark_v2, arm(reply), timeout=25, executor=observe_locally)
    assert {file["path"]: file["flags"] for file in entry["recovery"]["files"]} == {
        name: ["missing_close_tag"] if name == last else [] for name in reference
    }
    assert entry["diagnostic_behaviour"]["status"] == "ran"
    assert entry["diagnostic_behaviour"]["behavior"] == "pass"


def test_fenced_tag_counts_blank_lines_outside_content(benchmark):
    reply = '<file path="cli.py">\n\n```python\npass\n```\n\n \t\n</file>\n'
    assert diagnostic.recover(reply, benchmark.fixture) == (
        "tag", {"cli.py": (b"pass\n", True, ())}, 3,
    )


@pytest.mark.parametrize(("reply", "expected"), [
    ("\ncli.py\n```python\npass\n```\n", 1),
    ("Intro\n\n```python\ncli.py\npass\n```\n", 2),
    ("```python\ncli.py\n```python\npass\n```\n\n", 1),
    ("Intro\n\ncli.py\n```python\npass\n```\n\nBetween\n"
     "```python\nservice.py\npass\n```\n\nEnd", 6),
], ids=["preceding-path", "inside-filename", "nested-opener", "two-blocks"])
def test_contract_outside_lines(benchmark, reply, expected):
    extracted = submission.extract(reply)
    markers = [line.strip() for line in diagnostic._lines(reply)]
    assert diagnostic._contract_outside_lines(markers) == expected
    assert diagnostic.recover(reply, benchmark.fixture) == (
        "contract", {name: (data, True, ()) for name, data in extracted["files"].items()}, expected,
    )


def test_contract_passes_original_reply_to_grader(benchmark, monkeypatch):
    reply = "Intro\n\n```python\ncli.py\npass\n```\n"
    grade = grader.grade
    candidates = []

    @contextmanager
    def capture(workspace, specs, timeout):
        yield {"status": "infrastructure_failure", "invocation": "synthetic"}

    def check_reply(benchmark, candidate, *, timeout, executor):
        candidates.append(candidate)
        return grade(benchmark, candidate, timeout=timeout, executor=executor)

    monkeypatch.setattr(grader, "grade", check_reply)
    entry = diagnostic.diagnose_arm(benchmark, arm(reply), timeout=25, executor=capture)
    assert candidates == [reply]
    assert entry["contract_extractor_accepts"] is True
    assert entry["recovery"]["layout"] == "contract"
    assert entry["recovery"]["outside_lines"] == 2


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    source = root / "scored" / "run.json"
    source.parent.mkdir(parents=True)
    monkeypatch.setattr(diagnostic, "EVIDENCE_ROOT", root)
    return source, root / "diagnostics" / "run.json"


def invoke(source, output, executor):
    return diagnostic.main(["--record", str(source), "--output", str(output),
                            "--timeout", "10"], executor=executor)


@pytest.mark.parametrize("version", [1, 2])
def test_main_writes_diagnostic(version, reference, evidence, capsys):
    benchmark = controller.Benchmark.load(diagnostic.ROOT, version)
    source, output = evidence
    good = "".join(block(name, data.decode()) for name, data in reference.items())
    arms = [arm(good), arm(block("cli.py", "pass\n", "heading")), arm("prose"), arm(None, "blocked")]
    arms[-1]["grade"] = {"extraction": "not_attempted", "combined": False}
    scored_record = {"arms": arms, "freeze_sha256": benchmark.freeze_sha256}
    if version == 2:
        scored_record["contract_version"] = version
    raw = json.dumps(scored_record).encode()
    source.write_bytes(raw)

    assert invoke(source, output, observe_locally) == 0
    assert source.read_bytes() == raw
    record = json.loads(output.read_bytes())
    assert record["record_type"] == "post_hoc_diagnostic"
    assert record["not_a_score"] is True
    assert record["changes_scored_results"] is False
    assert record["model_calls"] == 0
    assert record["extraction_rule"] == "lenient-recovery-3"
    for phrase in ("POST-HOC DIAGNOSTIC", "NOT A SCORE", "non-contract extraction rule",
                   "does not change any run's result"):
        assert phrase in record["notice"]
    assert record["notice"] in capsys.readouterr().out
    assert record["source_record"] == {
        "name": source.name, "sha256": controller.digest(raw), "contract_version": version,
        "freeze_sha256": benchmark.freeze_sha256,
    }
    assert record["arms"][-1]["recovery"]["status"] == "not_attempted"
    assert record["summary"] == {
        "arms": 4, "arms_recovered": 2, "arms_rejected": 1,
        "arms_not_runnable": 0, "arms_grading_failed": 0, "arms_run": 2, "arms_all_checks_passed": 1,
    }
    for actual, original in zip(record["arms"], arms, strict=True):
        for recovered in actual["recovery"]["files"]:
            assert isinstance(recovered["flags"], list)
        assert actual.pop("original_scored_grade") == original["grade"]

    def assert_allowed_keys(value):
        if isinstance(value, dict):
            assert not value.keys() & {"combined", "task_successes", "score", "response", "code"}
            for item in value.values():
                assert_allowed_keys(item)
        elif isinstance(value, list):
            for item in value:
                assert_allowed_keys(item)

    assert_allowed_keys(record)


def test_main_continues_after_grading_failure(benchmark, reference, evidence, monkeypatch):
    source, output = evidence
    reply = "".join(block(name, data.decode()) for name, data in reference.items())
    source.write_text(json.dumps({
        "arms": [arm(reply), arm(reply)], "freeze_sha256": benchmark.freeze_sha256,
    }), encoding="utf-8")
    grade = grader.grade
    message = "synthetic grading failure detail that must stay private"
    candidates = []

    def fail_once(benchmark, candidate, *, timeout, executor):
        candidates.append(candidate)
        if len(candidates) == 1:
            raise OSError(message)
        return grade(benchmark, candidate, timeout=timeout, executor=executor)

    monkeypatch.setattr(grader, "grade", fail_once)
    assert invoke(source, output, observe_locally) == 0
    assert output.is_file()
    written = output.read_text(encoding="utf-8")
    assert message not in written
    record = json.loads(written)
    first, second = record["arms"]
    assert first["recovery"]["status"] == "recovered"
    assert first["diagnostic_behaviour"]["status"] == "grading_failed"
    assert first["diagnostic_behaviour"]["reason"] == "OSError"
    assert second["diagnostic_behaviour"]["status"] == "ran"
    assert record["summary"]["arms_grading_failed"] == 1
    assert record["summary"]["arms_run"] == 1


@pytest.mark.parametrize("case", [
    "exists", "broken_symlink", "input", "same_directory", "outside", "symlink_escape",
    "diagnostic", "missing_freeze", "mismatched_freeze", "invalid_shape", "invalid_arm",
])
def test_main_refuses_without_writing(benchmark, evidence, tmp_path, capsys, case):
    source, output = evidence
    record = {"arms": [arm(block("cli.py", "pass\n"))], "freeze_sha256": benchmark.freeze_sha256}
    if case in ("exists", "broken_symlink"):
        output.parent.mkdir()
        if case == "exists":
            output.write_bytes(b"existing output")
        else:
            output.symlink_to(output.with_name("absent.json"))
    elif case == "input":
        output = source
    elif case == "same_directory":
        output = source.with_name("diagnostic.json")
    elif case == "outside":
        output = tmp_path / "diagnostic.json"
    elif case == "symlink_escape":
        output.parent.symlink_to(tmp_path, target_is_directory=True)
    elif case == "diagnostic":
        record["record_type"] = "post_hoc_diagnostic"
    elif case == "missing_freeze":
        del record["freeze_sha256"]
    elif case == "mismatched_freeze":
        record["freeze_sha256"] = "wrong"
    elif case == "invalid_shape":
        record = []
    elif case == "invalid_arm":
        record["arms"] = [{"implementation": {}}]
    original = json.dumps(record).encode()
    source.write_bytes(original)

    assert invoke(source, output, never) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "refused"
    assert source.read_bytes() == original
    if case == "exists":
        assert output.read_bytes() == b"existing output"
    elif case == "broken_symlink":
        assert output.is_symlink() and not output.exists()
    elif case != "input":
        assert not output.exists()
