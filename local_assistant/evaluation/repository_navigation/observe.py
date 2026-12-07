"""Container-side observations. Expected results and the reference stay on the host."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import importlib
import inspect
import io
import json
from pathlib import Path
import runpy
import sys


def service_observation(records, mode):
    import store
    import service

    if records is not None:
        store.TASKS[:] = deepcopy(records)
    before = deepcopy(store.TASKS)
    f = service.list_tasks
    parameter = inspect.signature(f).parameters.get("sort")
    interface = parameter is not None and parameter.default is None
    result = {"interface": interface, "before": before}
    try:
        if mode != "omitted":
            try:
                inspect.signature(f).bind(sort=mode)
            except TypeError:
                return {**result, "status": "blocked", "after": store.TASKS}
        rows = f() if mode == "omitted" else f(sort=mode)
        result.update(status="returned", rows=deepcopy(rows), after_first=deepcopy(store.TASKS))
        second = f() if mode == "omitted" else f(sort=mode)
        result.update(repeated=second)
    except Exception as exc:
        result.update(status="error", exception=type(exc).__name__)
    return {**result, "after": store.TASKS}


def cli_observation(argv, rows):
    import service

    service_calls = []
    parsing = []
    original = argparse.ArgumentParser.parse_known_args
    original_error = argparse.ArgumentParser.error
    parser_errors = []

    def parse(self, *args, **kwargs):
        parsing.append({"options": sorted(self._option_string_actions), "calls": len(service_calls)})
        return original(self, *args, **kwargs)

    def parser_error(self, text):
        parser_errors.append(len(service_calls))
        return original_error(self, text)

    if rows is not None:
        def observed_service(*args, **kwargs):
            service_calls.append({"args": args, "kwargs": kwargs})
            return deepcopy(rows)
        service.list_tasks = observed_service

    argparse.ArgumentParser.parse_known_args = parse
    argparse.ArgumentParser.error = parser_error
    sys.argv = ["cli.py", *argv]
    output = io.StringIO()
    errors = io.StringIO()
    exit_code = 0
    try:
        with redirect_stdout(output), redirect_stderr(errors):
            runpy.run_path("cli.py", run_name="__main__")
    except SystemExit as exc:
        exit_code = exc.code or 0
    finally:
        argparse.ArgumentParser.parse_known_args = original
        argparse.ArgumentParser.error = original_error
    return {"code": exit_code, "stdout": output.getvalue(), "stderr": errors.getvalue(),
            "parsing": parsing, "parser_errors": parser_errors, "service_calls": service_calls}


def observe(spec):
    sys.path.insert(0, str(Path.cwd()))
    for module in ("cli", "service", "store", "formatting"):
        sys.modules.pop(module, None)
    importlib.invalidate_caches()
    if spec["kind"] == "service":
        return service_observation(spec["records"], spec["mode"])
    if spec["kind"] == "cli":
        return cli_observation(spec["argv"], spec["rows"])
    return {
        "reference_visible": Path("/reference").exists(),
        "answers_visible": Path("/answers").exists(),
        "docker_socket_visible": Path("/var/run/docker.sock").exists(),
        "workspace_read_only": read_only(Path.cwd()),
        "probe_read_only": read_only(Path(__file__).parent),
    }


def read_only(root):
    try:
        (root / ".write_probe").write_text("probe")
    except OSError:
        return True
    return False


def main():
    invocation = sys.argv[1]
    specs = json.load(sys.stdin)
    print("ready", flush=True)
    observations = {}
    for name, spec in specs.items():
        if name in observations:
            raise ValueError("duplicate observation name")
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                observations[name] = observe(spec)
        except Exception as exc:
            observations[name] = {"status": "error", "exception": type(exc).__name__}
    print(json.dumps({"schema": 1, "invocation": invocation, "observations": observations}))


if __name__ == "__main__":
    main()
