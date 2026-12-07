"""Isolated observation runner and host-only Task Tracker oracle."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import time
from uuid import uuid4

from .controller import unique_object, wire
from .submission import applied_workspace, extract

IMAGE = "sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"


def invocation_command(workspace, probe, invocation, uid, gid):
    return [
        "docker", "run", "--rm", "--pull", "never", "--name", f"task-tracker-{invocation}",
        "--interactive", "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--pids-limit", "64", "--memory", "256m",
        "--cpus", "1", "--user", f"{uid}:{gid}", "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
        "--mount", f"type=bind,src={workspace},dst=/workspace,readonly",
        "--mount", f"type=bind,src={probe},dst=/observer,readonly",
        "--workdir", "/workspace", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
        IMAGE, "python", "/observer/observe.py", invocation,
    ]


def collect(process, timeout, limit):
    streams = {"stdout": bytearray(), "stderr": bytearray()}
    end = time.monotonic() + timeout
    with selectors.DefaultSelector() as poll:
        poll.register(process.stdout, selectors.EVENT_READ, "stdout")
        poll.register(process.stderr, selectors.EVENT_READ, "stderr")
        while poll.get_map():
            remaining = end - time.monotonic()
            if remaining <= 0:
                return streams, "timeout"
            for key, _ in poll.select(remaining):
                chunk = os.read(key.fd, 4096)
                if not chunk:
                    poll.unregister(key.fileobj)
                    continue
                target = streams[key.data]
                target.extend(chunk[:max(0, limit - len(target))])
                if len(target) >= limit:
                    return streams, "output_limit"
    try:
        process.wait(timeout=max(0.001, end - time.monotonic()))
    except subprocess.TimeoutExpired:
        return streams, "timeout"
    return streams, None


@contextmanager
def execution(workspace, specs, timeout):
    """Only the observation script and disposable candidate enter the container."""
    invocation = uuid4().hex
    with tempfile.TemporaryDirectory(prefix="task-tracker-observer-") as folder:
        probe = Path(folder)
        (probe / "observe.py").write_bytes(Path(__file__).with_name("observe.py").read_bytes())
        command = invocation_command(workspace, probe, invocation, os.getuid(), os.getgid())
        with tempfile.TemporaryFile() as stdin:
            stdin.write(wire(specs).encode())
            stdin.seek(0)
            try:
                process = subprocess.Popen(command, stdin=stdin, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE)
            except OSError:
                yield {"status": "infrastructure_failure", "invocation": invocation}
                return
            try:
                streams, fault = collect(process, timeout, 65536)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                process.stdout.close()
                process.stderr.close()
                try:
                    subprocess.run(["docker", "rm", "-f", f"task-tracker-{invocation}"],
                                   capture_output=True, timeout=10, check=False)
                except (OSError, subprocess.TimeoutExpired):
                    fault = "cleanup_failure"
        output = bytes(streams["stdout"])
        ready = output.startswith(b"ready\n")
        if fault:
            status = {
                "timeout": "candidate_timeout", "output_limit": "candidate_output_limit",
            }.get(fault) if ready else None
            yield {"status": status or "infrastructure_failure", "invocation": invocation,
                   "fault": fault, "ready": ready}
        elif process.returncode != 0 or not ready:
            yield {"status": "infrastructure_failure", "invocation": invocation,
                   "exit_code": process.returncode}
        else:
            yield {"status": "received", "invocation": invocation, "payload": output[6:]}


def task(identifier, priority):
    return {"id": identifier, "title": f"Synthetic {identifier}", "priority": priority}


def scenarios():
    varied = [task(index, priority) for index, priority in
              enumerate(("low", "medium", "high", "medium", "high", "low"), 10)]
    sentinels = [task(101, "low"), task(102, "high")]
    cases = {"isolation": {"kind": "isolation"}}
    for label, records in (("fixture", None), ("varied", varied),
                           ("empty", []), ("single", varied[:1])):
        for mode in ("omitted", None, "priority", "", "bogus", "Priority"):
            cases[f"service_{label}_{mode!r}"] = {"kind": "service", "records": records, "mode": mode}
    for label, argv in (("default", []), ("priority", ["--sort", "priority"]),
                        ("empty", ["--sort", ""]), ("invalid", ["--sort", "bogus"])):
        cases[f"cli_{label}"] = {"kind": "cli", "argv": argv, "rows": None}
        cases[f"delegate_{label}"] = {"kind": "cli", "argv": argv, "rows": sentinels}
    return cases


def format_rows(rows):
    return "".join(f"[{row['priority']}] {row['id']}: {row['title']}\n" for row in rows)


def order(rows):
    return sorted(rows, key=lambda row: ("high", "medium", "low").index(row["priority"]))


def judge(name, spec, observation, fixture_rows):
    if name == "isolation":
        return observation == {"reference_visible": False, "answers_visible": False,
                               "docker_socket_visible": False, "workspace_read_only": True,
                               "probe_read_only": True}
    if spec["kind"] == "service":
        rows = fixture_rows if spec["records"] is None else spec["records"]
        mode = spec["mode"]
        if observation.get("before") != rows or observation.get("after") != rows:
            return False
        if mode == "omitted" and not observation.get("interface"):
            return False
        if mode not in ("omitted", None, "priority"):
            return observation.get("exception") == "ValueError"
        expected = order(rows) if mode == "priority" else rows
        return (
            observation.get("status") == "returned"
            and observation.get("rows") == expected
            and observation.get("repeated") == expected
            and observation.get("after_first") == rows
        )
    rows = spec["rows"]
    parsed = observation.get("parsing", [])
    uses_parser = any("--sort" in item["options"] and item["calls"] == 0 for item in parsed)
    if not uses_parser:
        return False
    argv = spec["argv"]
    if argv and argv[1] != "priority":
        return (observation.get("code") == 2 and not observation.get("stdout")
                and observation.get("parser_errors") == [0]
                and not observation.get("service_calls"))
    if rows is not None:
        calls = observation.get("service_calls", [])
        if len(calls) != 1:
            return False
        call = calls[0]
        if call not in ({"args": [], "kwargs": {"sort": argv[1] if argv else None}},
                        {"args": [argv[1] if argv else None], "kwargs": {}}):
            if argv or call != {"args": [], "kwargs": {}}:
                return False
    else:
        rows = order(fixture_rows) if argv else fixture_rows
    return observation.get("code") == 0 and observation.get("stdout") == format_rows(rows)


def inventory(run, specs):
    if run["status"] != "received":
        return None
    try:
        payload = json.loads(run["payload"], object_pairs_hook=unique_object)
        observations = payload["observations"]
        valid = (
            payload["schema"] == 1 and payload["invocation"] == run["invocation"]
            and set(observations) == set(specs)
            and all(isinstance(item, dict) for item in observations.values())
        )
        return observations if valid else None
    except (TypeError, KeyError, ValueError):
        return None


def grade(benchmark, response, *, timeout=25, executor=execution):
    try:
        extracted = extract(response)
    except ValueError as exc:
        return {"extraction": "rejected", "reason": str(exc), "behavior": "ungraded", "combined": False}
    # Derive the default oracle from trusted frozen literal data, without importing it.
    import ast
    fixture_tree = ast.parse(benchmark.fixture["store.py"])
    fixture_rows = ast.literal_eval(next(
        node.value for node in fixture_tree.body if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "TASKS" for target in node.targets)
    ))
    specs = scenarios()
    with applied_workspace(benchmark, extracted) as (workspace, application):
        with executor(workspace, specs, timeout) as run:
            observed = inventory(run, specs)
    checks = {}
    for name, spec in specs.items():
        if observed is None:
            outcome = "could_not_run"
        else:
            item = observed[name]
            if item.get("status") == "blocked":
                outcome = "blocked"
            elif judge(name, spec, item, fixture_rows):
                outcome = "pass"
            elif item.get("status") == "error" and item.get("exception") != "ValueError":
                outcome = "error"
            else:
                outcome = "fail"
        checks[name] = outcome
    healthy = observed is not None and checks["isolation"] == "pass"
    passed = healthy and all(outcome == "pass" for outcome in checks.values())
    return {
        "extraction": "accepted", "application": application, "checks": checks,
        "behavior": ("pass" if passed else "fail") if healthy else "ungraded",
        "execution_status": run["status"] if observed is None else "completed",
        "execution_health": healthy, "check_completeness": observed is not None,
        "combined": passed and application["format_compliant"], "invocation": run["invocation"],
    }


def grade_implementation(benchmark, implementation, *, timeout=25, executor=execution):
    """Keep blocked or incomplete generation separate from evaluated code."""
    if implementation["status"] != "completed":
        return {"extraction": "not_attempted", "behavior": "ungraded", "combined": False}
    return grade(benchmark, implementation["response"], timeout=timeout, executor=executor)
