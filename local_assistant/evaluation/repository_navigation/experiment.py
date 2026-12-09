"""Explicitly gated entry point for the frozen repository-navigation matrix."""

import argparse
from collections import Counter
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import subprocess
import time

import httpx

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from ...core.models import IncompleteResultError, build_chat_model, ensure_model_installed, request_json
from ...core.routing import LocalSpecialistResponder
from ..config import candidate_config, load_effective_config
from .context_amendment import ContextAmendment, governing_approval
from .controller import Benchmark, Reply, digest, message, run_navigation
from .grader import IMAGE, grade_implementation

ROOT = Path(__file__).resolve().parents[3]
FREEZE = ROOT / "evals/fixtures/repository_navigation_v1/freeze.json"
ROLES = {"system": SystemMessage, "user": HumanMessage, "assistant": AIMessage}
WIRE_ROLES = {"system": "system", "human": "user", "ai": "assistant"}
STOP_REASONS = {"stop", "length"}


def encode(payload, **options):
    found = []

    def substitute(value):
        name = type(value).__name__
        found.append(name)
        return {"unserialisable": name, "repr": repr(value)}

    def rewrite_keys(value):
        if isinstance(value, dict):
            rewritten = {}
            for key, item in value.items():
                if not isinstance(key, (str, int, float, bool, type(None))):
                    name = type(key).__name__
                    found.append(f"key:{name}")
                    marker = f"unserialisable:{name}:{key!r}"
                    key = marker
                    suffix = 2
                    while key in value or key in rewritten:
                        key = f"{marker}#{suffix}"
                        suffix += 1
                rewritten[key] = rewrite_keys(item)
            return rewritten
        if isinstance(value, (list, tuple)):
            return [rewrite_keys(item) for item in value]
        return value

    try:
        return json.dumps(payload, ensure_ascii=True, default=substitute, **options), found
    except TypeError:
        found.clear()
        return json.dumps(rewrite_keys(payload), ensure_ascii=True, default=substitute, **options), found


def frozen_config(base_config, benchmark, model):
    config = candidate_config(base_config, model, "coding")
    config["execution"].update(num_ctx=benchmark.context_cap,
                               temperature=0, keep_alive=0)
    config["execution"].setdefault("role_num_predict", {})["coding"] = 1024
    return config


def as_messages(messages):
    return [ROLES[item["role"]](content=item["content"]) for item in messages]


def as_wire(messages):
    """Invert as_messages so a sent request is preflighted in contract form."""
    return [message(WIRE_ROLES[item.type], item.content) for item in messages]


def completion_report(arms):
    attempts = sum(arm["implementation"].get("attempted", False) for arm in arms)
    statuses = Counter(arm["implementation"].get("status") for arm in arms)
    complete = statuses["completed"]
    navigation = sum((arm.get("navigation") or {}).get("decisions", 0) for arm in arms)
    graded = sum(arm["grade"].get("behavior") in ("pass", "fail") for arm in arms)
    passed = sum(bool(arm["grade"].get("combined")) for arm in arms)
    return {
        "navigation_slots": 16, "navigation_attempts": navigation,
        "planned_implementation_arms": 4, "implementation_attempts": attempts,
        "implementation_statuses": dict(statuses), "graded_arms": graded,
        "task_successes": passed, "complete_experiment": attempts == 4 and complete == 4,
        "implementation_completion_over_planned": {"numerator": complete, "denominator": 4},
        "implementation_completion_over_attempted": (
            {"numerator": complete, "denominator": attempts} if attempts else None
        ),
        "task_success_over_planned": {"numerator": passed, "denominator": 4},
    }


ANCHOR_BYTES = 4096


def log_mark(log_path):
    """Remember where the log ends and what its last bytes are, before a call."""
    state = log_path.stat()
    with log_path.open("rb") as stream:
        stream.seek(max(0, state.st_size - ANCHOR_BYTES))
        anchor = stream.read(min(ANCHOR_BYTES, state.st_size))
    return {"identity": [state.st_ino, state.st_dev], "offset": state.st_size, "anchor": digest(anchor)}


def log_intact(log_path, mark):
    """Fail if the log was rotated, truncated, or rewritten in place since ``mark``."""
    state = log_path.stat()
    with log_path.open("rb") as stream:
        stream.seek(max(0, mark["offset"] - ANCHOR_BYTES))
        anchor = stream.read(min(ANCHOR_BYTES, mark["offset"]))
    if ([state.st_ino, state.st_dev] != mark["identity"] or state.st_size < mark["offset"]
            or digest(anchor) != mark["anchor"]):
        raise RuntimeError("runner log rotated or truncated during the call")


def observed_context(log_path, offset, cap, single=False):
    """Read the context a load allocated from the bytes appended after ``offset``.

    ``single`` requires exactly one load record, so a second client's load or a
    late record from an earlier call cannot stand in for this call's own.
    """
    with log_path.open("rb") as stream:
        stream.seek(offset)
        captured = stream.read().decode("utf-8", "replace")
    per_sequence = re.findall(r"\bn_ctx_(?:per_seq|seq)\s*[=:]\s*(\d+)", captured)
    parallel = re.findall(r"\bn_seq_max\s*[=:]\s*(\d+)", captured)
    if not per_sequence or not parallel or set(map(int, parallel)) != {1}:
        raise RuntimeError("runner log did not prove a single-sequence context")
    if single and (len(per_sequence) != 1 or len(parallel) != 1):
        raise RuntimeError("runner log holds more than one load record for the call")
    observed = list(map(int, per_sequence))
    if any(value < cap for value in observed):
        raise RuntimeError("runner allocated below requested context")
    return observed[-1]


def runtime_idle(base_url, version, wait=60.0):
    """Require the certified runtime with nothing resident. Read-only; loads nothing.

    An idle runtime means the next call must load its model afresh, which is
    what writes the one log record that call is checked against.
    """
    if request_json(base_url, "/api/version").get("version") != version:
        raise RuntimeError("runtime version differs from the clearance")
    deadline = time.monotonic() + wait
    while request_json(base_url, "/api/ps").get("models"):
        if time.monotonic() >= deadline:
            raise RuntimeError("a model is resident before a scored call")
        time.sleep(0.5)


def gpu_free_mib():
    """Free GPU memory as the driver reports it. Total minus used would count reserved memory as free."""
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True, timeout=10,
    )
    return int(result.stdout.strip().splitlines()[0])


def runtime_gate(base_url, readiness):
    """Compare the live runtime and free memory with what the clearance recorded."""
    version = (readiness.get("runtime") or {}).get("version")
    if not version:
        raise RuntimeError("clearance records no runtime version")
    runtime_idle(base_url, version, wait=0)
    needed = max(model["memory"]["estimated_required_free_mib"] for model in readiness["models"].values())
    try:
        free = gpu_free_mib()
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
        raise RuntimeError("free GPU memory could not be read") from exc
    if free < needed:
        raise RuntimeError("free GPU memory is below the clearance estimate")
    return {"version": version, "free_mib": free, "required_free_mib": needed}


def failed_call_reason(error):
    current = error
    while current is not None:
        if isinstance(current, (TimeoutError, httpx.TimeoutException)):
            return "generation_timeout"
        current = current.__cause__
    return type(error).__name__


def call_fault(error):
    """Whether a failure happened before the request left, and at which step."""
    not_sent, stage, seen, current = False, None, set(), error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if getattr(current, "call_sent", True) is False:
            not_sent = True
        if stage is None:
            stage = getattr(current, "call_stage", None)
        current = current.__cause__ or current.__context__
    return not_sent, stage


def run_matrix(benchmark, config, log_path, amendment=None, runtime_version=None, checkpoint=None,
               journal=None):
    """Run the frozen matrix.

    ``journal`` receives every reply as soon as the runtime returns it, before
    any check that could reject the call. ``checkpoint`` receives the arms after
    each one finishes. Together they keep spent calls on disk whatever fails later.
    """
    approval = governing_approval(benchmark, amendment)
    if amendment is not None and not runtime_version:
        raise ValueError("the amended run needs the certified runtime version")
    image = subprocess.run(
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"],
        capture_output=True, text=True, check=True, timeout=10,
    )
    if image.stdout.strip() != IMAGE:
        raise RuntimeError("pinned evaluation image is unavailable")
    verified = {}
    for model, spec in benchmark.freeze["model_limit_evidence"]["models"].items():
        actual = ensure_model_installed(config, model)
        if actual[model] != spec["digest"]:
            raise RuntimeError("installed model digest mismatch")
        verified[model] = actual
    arms = []
    stop = False
    for model in verified:
        current = benchmark
        if amendment is not None:
            token_context = amendment.for_model(model, benchmark.freeze["model_limit_evidence"]["models"][model])
            current = replace(benchmark, token_context=token_context)
        selected = frozen_config(config, current, model)
        cap = selected["execution"]["num_ctx"]
        for condition in ("A", "B"):
            nav = None
            telemetry = []
            sent = []
            attempted = False
            implementation = {"status": "blocked", "reason": "previous_incomplete_arm"}
            expected = {"sha256": None}
            if not stop:
                def call_model(client, messages, reserve):
                    nonlocal attempted
                    stage = "context_preflight"
                    try:
                        gate = current.preflight(as_wire(messages), navigation=reserve == 128)
                        if gate["status"] != "ready":
                            raise RuntimeError("context preflight blocked")
                        stage = "request_mismatch"
                        if reserve == 1024 and gate["sha256"] != expected["sha256"]:
                            raise RuntimeError("assembled request differs from the preflighted request")
                        if amendment is not None:
                            stage = "runtime_idle"
                            runtime_idle(selected["base_url"], runtime_version)
                        stage = "log_mark"
                        mark = log_mark(log_path)
                    except Exception as exc:
                        exc.call_sent = False  # no request left; it must not count as a call
                        exc.call_stage = stage
                        raise
                    if reserve == 1024:
                        attempted = True
                    if reserve == 128:
                        sent.append(gate)
                    stage = "invoke"
                    try:
                        answer = client.invoke(messages)
                        stage = "done_reason"
                        metadata = answer.response_metadata
                        if journal is not None:
                            entry = {
                                "model": model, "condition": condition, "num_predict": reserve,
                                "log_offset": mark["offset"], "request_sha256": gate.get("sha256"),
                                "content": answer.content,
                                "metadata": {key: metadata.get(key) for key in
                                             ("done_reason", "prompt_eval_count", "eval_count")},
                            }
                            try:
                                journal(entry)
                            except Exception as exc:
                                exc.call_stage = "journal"
                                raise
                        if metadata.get("done_reason") not in STOP_REASONS:
                            raise RuntimeError("unknown generation termination")
                        stage = "log_intact"
                        log_intact(log_path, mark)
                        stage = "token_accounting"
                        if amendment is not None:
                            actual_tokens = metadata.get("prompt_eval_count")
                            if (not isinstance(actual_tokens, int)
                                    or abs(actual_tokens - gate["offline_prompt_tokens"]) > gate["overhead"]):
                                raise RuntimeError("runtime prompt accounting exceeded the amendment allowance")
                        stage = "observed_context"
                        telemetry.append({
                            "observed_context": observed_context(log_path, mark["offset"], cap,
                                                                 single=amendment is not None),
                            "log_offset": mark["offset"],
                            "preflight": gate,
                            "prompt_tokens": metadata.get("prompt_eval_count"),
                            "generated_tokens": metadata.get("eval_count"),
                        })
                    except Exception as exc:
                        if getattr(exc, "call_stage", None) is None:
                            exc.call_stage = stage
                        raise
                    return answer

                def builder(cfg, name, *, num_predict):
                    client = build_chat_model(cfg, name, installed=verified[model],
                                              metadata={}, num_predict=num_predict)

                    class Observed:
                        def invoke(self, messages):
                            return call_model(client, messages, num_predict)

                    return Observed()

                if condition == "B":
                    client = builder(selected, model, num_predict=128)

                    def generate(messages):
                        answer = client.invoke(as_messages(messages))
                        return Reply(answer.content, answer.response_metadata["done_reason"] == "length")

                    try:
                        nav = run_navigation(current, generate)
                    except Exception as exc:  # replies are in the journal; keep the arm
                        ledger = [{"decision": number, "preflight": gate, "stage": "sent_unrecorded"}
                                  for number, gate in enumerate(sent, 1)]
                        if ledger:
                            ledger[-1].update(stage="navigation_fault", error=type(exc).__name__)
                        nav = {"status": "infrastructure_incomplete",
                               "ledger": ledger,
                               "messages": [], "decisions": len(sent), "blocked_preflight": None,
                               "error": type(exc).__name__}
                preflight = None
                if nav and nav["status"] == "infrastructure_incomplete":
                    implementation = {"status": "blocked", "reason": "navigation_incomplete"}
                    stop = True
                else:
                    try:
                        messages, sources = current.final(condition, nav)
                        preflight = current.preflight(messages)
                    except Exception as exc:
                        preflight = None
                        implementation = {"status": "infrastructure_incomplete", "stage": "preflight",
                                          "reason": type(exc).__name__}
                        stop = True
                if preflight is not None:
                    implementation = {"preflight": preflight, "messages": messages, "sources": sources}
                    expected["sha256"] = preflight["sha256"]
                    if preflight["status"] == "blocked":
                        implementation.update(status="blocked", reason="context_preflight")
                        stop = True
                    else:
                        responder = LocalSpecialistResponder(
                            selected, model_builder=builder, response_mode="implementation",
                        )
                        try:
                            answer = responder.respond("coding", [HumanMessage(content=messages[1]["content"])])
                            implementation.update(status="completed", response=answer.content)
                        except IncompleteResultError as exc:
                            implementation.update(status="truncated", response=exc.partial_reply.content)
                        except Exception as exc:
                            implementation.update(status="infrastructure_incomplete", reason=failed_call_reason(exc))
                            not_sent, cause = call_fault(exc)
                            if not_sent:
                                implementation["call_sent"] = False
                            if cause is not None:
                                implementation["cause"] = cause
                            stop = True
            implementation["attempted"] = attempted
            try:
                grade = grade_implementation(benchmark, implementation)
            except Exception as exc:  # a grader fault must not discard the generation record
                grade = {"behavior": "ungraded", "combined": False,
                         "execution_status": "infrastructure_failure", "reason": type(exc).__name__}
            if grade.get("execution_status") == "infrastructure_failure":
                stop = True
            arms.append({"model": model, "condition": condition, "navigation": nav,
                         "implementation": implementation, "grade": grade, "telemetry": telemetry})
            if checkpoint is not None:
                checkpoint(arms)
    report = {"arms": arms, "summary": completion_report(arms), "freeze_sha256": benchmark.freeze_sha256}
    if benchmark.version == 2:
        report["contract_version"] = 2
    report.update(amendment_sha256=approval,
                  shared_num_ctx=amendment.cap if amendment else benchmark.context_cap)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readiness", type=Path, required=True)
    parser.add_argument("--runner-log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approve-inference", action="store_true")
    parser.add_argument("--contract-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--context-amendment-1", action="store_true")
    parser.add_argument("--model-root", type=Path)
    parser.add_argument("--readiness-sha256")
    args = parser.parse_args(argv)
    if args.contract_version == 2 and not args.context_amendment_1:
        parser.error("--contract-version 2 requires --context-amendment-1")
    benchmark = Benchmark.load(ROOT, args.contract_version)
    amendment = None
    if args.context_amendment_1 and args.model_root is None:
        parser.error("--model-root is required for the tokenizer amendment")
    if benchmark.version == 2:
        try:
            amendment = ContextAmendment.load(ROOT, args.model_root, benchmark.freeze["context_amendment_approval_sha256"])
            approval = governing_approval(benchmark, amendment)
        except ValueError:
            print(json.dumps({"status": "blocked", "reason": "amendment_binding", "generation_calls": 0}))
            return 2
    else:
        if args.context_amendment_1:
            amendment = ContextAmendment.load(ROOT, args.model_root)
        approval = governing_approval(benchmark, amendment)
    evidence = args.readiness.read_bytes()
    readiness = json.loads(evidence)
    expected_digests = {name: data["digest"] for name, data in
                        benchmark.freeze["model_limit_evidence"]["models"].items()}
    if (
        readiness.get("status") != "go"
        or readiness.get("freeze_sha256") != benchmark.freeze_sha256
        or readiness.get("contract_version", 1) != benchmark.version
        or readiness.get("model_digests") != expected_digests
        or readiness.get("amendment_sha256") != approval
        or (amendment is not None and (
            digest(evidence) != args.readiness_sha256  # approval names the exact evidence
            or readiness.get("shared_num_ctx") != amendment.cap
            or readiness.get("runner_log_path_sha256") != digest(str(args.runner_log.resolve()).encode())
        ))
        or not all(readiness.get("gates", {}).get(item) is True for item in
                   ("template", "fake_transport", "memory", "runner_log"))
    ):
        print(json.dumps({"status": "blocked", "reason": "readiness_gate", "generation_calls": 0}))
        return 2
    if not args.approve_inference:
        parser.error("explicit --approve-inference is required after separate authorization")
    if not args.runner_log.is_file():
        parser.error("a readable dedicated runtime log is required")
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "work/local/repository-navigation"):
        parser.error("output must be inside the repository's ignored navigation evidence directory")
    config = load_effective_config()
    runtime = None
    if amendment is not None:
        try:
            runtime = runtime_gate(config["base_url"], readiness)
        except Exception as exc:
            detail = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            print(json.dumps({"status": "blocked", "reason": "runtime_gate", "detail": detail,
                              "generation_calls": 0}))
            return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.stem + ".arms.json")
    calls = output.with_name(output.stem + ".calls.jsonl")
    kept = []
    sidecar_errors = []

    def note_sidecar_error(error):
        if error not in sidecar_errors:
            sidecar_errors.append(error)

    def journal(entry):
        # One line per reply, forced to disk before the call is checked or graded.
        try:
            line, found = encode(entry)
            for name in found:
                note_sidecar_error(f"calls:unserialisable:{name}")
            with calls.open("a", encoding="utf-8") as record:
                record.write(line + "\n")
                record.flush()
                os.fsync(record.fileno())
        except Exception as exc:
            note_sidecar_error(f"calls:{type(exc).__name__}")
            raise

    def checkpoint(arms):
        kept[:] = arms
        try:
            scratch = partial.with_name(partial.name + ".tmp")
            body, found = encode({"arms": arms}, indent=2)
            for name in found:
                note_sidecar_error(f"arms:unserialisable:{name}")
            scratch.write_text(body + "\n", encoding="utf-8")
            scratch.replace(partial)
        except Exception as exc:  # the journal and the final report still hold the data
            note_sidecar_error(f"arms:{type(exc).__name__}")

    with output.open("x", encoding="utf-8") as stream:
        try:
            report = run_matrix(benchmark, config, args.runner_log, amendment,
                                runtime["version"] if runtime else None, checkpoint, journal=journal)
            report["runtime_gate"] = runtime
        except Exception as exc:
            # Keep whatever was generated; only the summary is missing.
            report = {"status": "blocked", "reason": type(exc).__name__, "detail": str(exc)[:200],
                      "arms": kept}
        report["sidecars"] = {"arms": partial.name, "calls": calls.name, "errors": sidecar_errors}
        try:
            body, found = encode(report, indent=2)
            if found:
                for name in found:
                    note_sidecar_error(f"report:unserialisable:{name}")
                body, _ = encode(report, indent=2)
        except Exception as exc:  # serialise fully before writing, so the file is never half a report
            body = json.dumps({"status": "blocked", "reason": "report_serialization",
                               "detail": type(exc).__name__, "sidecars": report["sidecars"]}, indent=2)
        stream.write(body + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return 0 if report.get("summary", {}).get("complete_experiment") else 1


if __name__ == "__main__":
    raise SystemExit(main())
