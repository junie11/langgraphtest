"""POST-HOC DIAGNOSTIC. NOT A SCORE.

Uses a non-contract extraction rule and does not change any run's result.
"""

import argparse
import json
import os
from pathlib import Path
import re

from . import controller, grader, submission

RULE = "lenient-recovery-3"
NOTICE = (
    "POST-HOC DIAGNOSTIC (NOT A SCORE) uses a non-contract extraction rule "
    "and does not change any run's result."
)
ROOT = Path(__file__).resolve().parents[3]
EVIDENCE_ROOT = ROOT / "work/local/repository-navigation"

HEADING = re.compile(r"=== (\S+) ===")
TAG = re.compile(r'<file path="([^"\s]+)">')
BARE = re.compile(r"\S*\.\S*")
FENCE = re.compile(r"```[A-Za-z0-9_+-]*")


def _lines(reply):
    parts = reply.split("\n")
    return [part + "\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def _header(markers, index):
    line = markers[index]
    if match := HEADING.fullmatch(line):
        return "heading", match[1]
    if match := TAG.fullmatch(line):
        return "tag", match[1]
    if (BARE.fullmatch(line) and index + 1 < len(markers)
            and FENCE.fullmatch(markers[index + 1])):
        return "contract", line
    return None


def _contract_outside_lines(markers):
    """Count lines outside blocks in a reply already accepted by extract."""
    index = outside = 0
    while index < len(markers):
        if markers[index] == "```python":
            index += 2
            if markers[index] == "```python":
                index += 1
        elif (submission.PATH_LINE.fullmatch(markers[index]) and index + 1 < len(markers)
              and markers[index + 1] == "```python"):
            index += 2
        else:
            outside += 1
            index += 1
            continue
        index = markers.index("```", index) + 1
    return outside


def _next_nonblank(markers, index):
    while index < len(markers) and not markers[index]:
        index += 1
    return index


def _body(markers, start, layout):
    opener = _next_nonblank(markers, start)
    fenced = opener < len(markers) and FENCE.fullmatch(markers[opener]) is not None
    outside = 0
    flags = ()
    if fenced:
        outside = opener - start
        start = opener + 1
    end = start
    while end < len(markers):
        marker = markers[end]
        if fenced:
            if marker == "```":
                break
            if marker.startswith("```"):
                raise ValueError("ambiguous nested fence")
        elif layout == "tag":
            if marker == "</file>":
                break
            if header := _header(markers, end):
                raise ValueError("missing close tag" if header[0] == "tag" else "mixed layouts")
        elif layout == "heading" and _header(markers, end):
            break
        end += 1
    following = end
    if fenced:
        if end == len(markers):
            raise ValueError("incomplete block")
        following += 1
    if layout == "heading" and not fenced:
        if end == len(markers):
            flags = ("unbounded_end",)
        elif end > start and not markers[end - 1]:
            end -= 1
            outside += 1
    elif layout == "tag":
        if fenced:
            close = _next_nonblank(markers, following)
            outside += close - following
            following = close
        if following == len(markers) and fenced:
            flags = ("missing_close_tag",)
        elif following == len(markers) or markers[following] != "</file>":
            raise ValueError("missing close tag")
        else:
            following += 1
    return start, end, following, fenced, flags, outside


def recover(reply, manifest_paths):
    """Return layout, path-to-(bytes, fenced, flags) mapping, and outside-line count."""
    lines = _lines(reply)
    markers = [line.strip() for line in lines]
    try:
        extracted = submission.extract(reply)
    except ValueError:
        pass
    else:
        return ("contract", {name: (data, True, ()) for name, data in extracted["files"].items()},
                _contract_outside_lines(markers))

    layout = None
    files = {}
    index = outside = 0
    while index < len(lines):
        header = _header(markers, index)
        if header is None:
            if markers[index].startswith("```"):
                raise ValueError("unexpected fence")
            if markers[index] == "</file>":
                raise ValueError("unexpected close tag")
            outside += 1
            index += 1
            continue

        form, name = header
        start, end, index, fenced, flags, skipped = _body(markers, index + 1, form)
        outside += skipped
        content = "".join(lines[start:end])
        if not content.strip():
            raise ValueError("empty block")
        if name not in manifest_paths:
            raise ValueError("unknown path")
        if name in files:
            raise ValueError("duplicate path")
        if layout is not None and layout != form:
            raise ValueError("mixed layouts")
        layout = form
        try:
            files[name] = (content.encode("utf-8"), fenced, flags)
        except UnicodeEncodeError:
            raise ValueError("unencodable content") from None

    if not files:
        raise ValueError("no recoverable files")
    return layout, files, outside


def _canonical(benchmark, files, recovery):
    writable = {name: data for name, data in files.items() if name in submission.ALLOWED}
    copies = files.keys() - submission.ALLOWED
    recovery["unchanged_fixture_copies"] = sorted(
        name for name in copies if files[name] == benchmark.fixture[name]
    )
    if copies - set(recovery["unchanged_fixture_copies"]):
        raise ValueError("changes a file outside the writable set")
    if not writable:
        raise ValueError("no writable file recovered")

    canonical = "".join(f"{name}\n```python\n{writable[name].decode('utf-8')}```\n"
                        for name in sorted(writable))
    try:
        extracted = submission.extract(canonical)
    except ValueError:
        extracted = None
    if extracted is None or extracted["files"] != writable or extracted["violations"]:
        raise ValueError("cannot be passed to the grader unaltered")
    return canonical


def diagnose_arm(benchmark, arm, *, timeout, executor):
    implementation = arm["implementation"]
    status = implementation.get("status")
    reply = implementation.get("response")
    recovery = {
        "status": "not_attempted", "reason": None, "layout": None, "files": [],
        "unchanged_fixture_copies": [], "outside_lines": 0,
    }
    behaviour = {
        "status": "not_run", "reason": None, "behavior": None, "checks": {},
        "execution_status": None, "execution_health": None, "check_completeness": None,
        "changed": [], "unchanged": [], "missing": [],
    }
    reply_sha256 = None
    accepted = False
    if isinstance(reply, str):
        reply_sha256 = controller.digest(reply.encode(errors="surrogatepass"))
        try:
            submission.extract(reply)
        except ValueError:
            pass
        else:
            accepted = True
    entry = {
        "model": arm["model"], "condition": arm["condition"],
        "implementation_status": status, "reply_sha256": reply_sha256,
        "contract_extractor_accepts": accepted, "recovery": recovery,
        "diagnostic_behaviour": behaviour, "original_scored_grade": arm["grade"],
    }
    if status != "completed" or not isinstance(reply, str):
        reason = ("implementation did not complete" if status != "completed"
                  else "no response string saved")
        recovery["reason"] = behaviour["reason"] = reason
        return entry

    try:
        layout, recovered, outside = recover(reply, benchmark.fixture)
    except ValueError as exc:
        recovery.update(status="rejected", reason=str(exc))
        behaviour["reason"] = str(exc)
        return entry

    recovery.update(status="recovered", layout=layout, outside_lines=outside, files=[
        {"path": name, "fenced": fenced, "bytes": len(data), "sha256": controller.digest(data),
         "flags": sorted(flags)}
        for name, (data, fenced, flags) in sorted(recovered.items())
    ])
    candidate = reply
    if not accepted:
        try:
            candidate = _canonical(benchmark, {
                name: data for name, (data, _, _) in recovered.items()
            }, recovery)
        except ValueError as exc:
            behaviour.update(status="not_runnable", reason=str(exc))
            return entry

    try:
        result = grader.grade(benchmark, candidate, timeout=timeout, executor=executor)
    except Exception as exc:
        behaviour.update(status="grading_failed", reason=type(exc).__name__)
        return entry
    behaviour["status"] = "ran"
    for key in ("behavior", "checks", "execution_status", "execution_health", "check_completeness"):
        behaviour[key] = result[key]
    for key in ("changed", "unchanged", "missing"):
        behaviour[key] = result["application"][key]
    return entry


def diagnose(benchmark, record, source_name, source_sha256, *, timeout=25, executor=grader.execution):
    arms = [diagnose_arm(benchmark, arm, timeout=timeout, executor=executor)
            for arm in record["arms"]]
    return {
        "record_type": "post_hoc_diagnostic", "not_a_score": True,
        "changes_scored_results": False, "notice": NOTICE,
        "extraction_rule": RULE, "model_calls": 0,
        "source_record": {
            "name": Path(source_name).name, "sha256": source_sha256,
            "contract_version": benchmark.version, "freeze_sha256": benchmark.freeze_sha256,
        },
        "arms": arms,
        "summary": {
            "arms": len(arms),
            "arms_recovered": sum(arm["recovery"]["status"] == "recovered" for arm in arms),
            "arms_rejected": sum(arm["recovery"]["status"] == "rejected" for arm in arms),
            "arms_not_runnable": sum(arm["diagnostic_behaviour"]["status"] == "not_runnable"
                                     for arm in arms),
            "arms_grading_failed": sum(arm["diagnostic_behaviour"]["status"] == "grading_failed"
                                       for arm in arms),
            "arms_run": sum(arm["diagnostic_behaviour"]["status"] == "ran" for arm in arms),
            "arms_all_checks_passed": sum(arm["diagnostic_behaviour"]["behavior"] == "pass"
                                          for arm in arms),
        },
    }


def _refuse(reason):
    print(json.dumps({"status": "refused", "reason": reason}))
    return 2


def main(argv=None, executor=grader.execution):
    parser = argparse.ArgumentParser(description=NOTICE)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", default=25, type=int)
    args = parser.parse_args(argv)

    try:
        source = args.record.resolve()
        output = args.output.resolve()
        evidence_root = EVIDENCE_ROOT.resolve()
        if os.path.lexists(args.output):
            return _refuse("output already exists")
        if output == source:
            return _refuse("output resolves to the input record")
        if output.parent == source.parent or output.parent == args.record.absolute().parent.resolve():
            return _refuse("output is in the input record's directory")
        if not output.is_relative_to(evidence_root) or output == evidence_root:
            return _refuse("output is outside the evidence directory")
        raw = source.read_bytes()
        record = json.loads(raw)
    except (OSError, ValueError, RuntimeError):
        return _refuse("cannot resolve paths or read the input JSON record")

    if isinstance(record, dict) and record.get("record_type") == "post_hoc_diagnostic":
        return _refuse("input is a diagnostic record")
    if (not isinstance(record, dict) or not isinstance(record.get("arms"), list)
            or not all(isinstance(arm, dict) and {"model", "condition", "implementation", "grade"} <= arm.keys()
                       and isinstance(arm["implementation"], dict) for arm in record["arms"])):
        return _refuse("input is not a scored-run record")

    version = record.get("contract_version", 1)
    if type(version) is not int or version not in (1, 2):
        return _refuse("unsupported contract version")
    try:
        benchmark = controller.Benchmark.load(ROOT, version)
    except (OSError, ValueError):
        return _refuse("cannot load the frozen benchmark")
    if record.get("freeze_sha256") != benchmark.freeze_sha256:
        return _refuse("missing or mismatched freeze_sha256")

    diagnostic = diagnose(benchmark, record, args.record.name, controller.digest(raw),
                          timeout=args.timeout, executor=executor)
    serialized = json.dumps(diagnostic, ensure_ascii=True, indent=2)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(serialized + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        return _refuse("cannot create or write the diagnostic output")

    print(NOTICE)
    print(json.dumps(diagnostic["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
