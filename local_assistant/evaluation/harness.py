"""Production-path evaluation harness for installed local models.

Evaluates the ACTUAL runtime classes - ``LocalClassifier`` and
``LocalSpecialistResponder`` - with their real prompts, schemas, parsing,
per-role settings, and incomplete-result handling. Each candidate is mapped
explicitly to the role being evaluated (``classifier``, ``assistant``,
``coding``).

Boundaries:

- Raw model responses are used in memory ONLY for objective checks; they are
  never written to disk. ``include_raw``-style observation is inspection, not
  persistence.
- No generated code is executed, no patches are applied, and the harness gives
  the models no tools and no filesystem access.
- No configuration files are edited; candidates are mapped in memory.
- Results are sanitized: allowlisted fields only, metric definitions included,
  missing metrics marked unavailable (never estimated).
"""

from __future__ import annotations

import datetime
import json
import os
import time
from pathlib import Path

from langchain_core.messages import HumanMessage

from ..core.models import (
    ConfigError,
    IncompleteResultError,
    InferenceError,
    ModelNotInstalledError,
    RemoteModelRejectedError,
)
from ..core.paths import PROJECT_ROOT
from ..core.routing import LocalClassifier, LocalSpecialistResponder
from .config import (
    EVALUATED_ROLES,
    ROLE_CONFIG_KEY,
    candidate_config,
    candidate_model_info,
    effective_config_source,
    effective_settings,
    fetch_installed_details,
    load_effective_config,
    probe_candidate,
)
from .metrics import (
    METRIC_DEFINITIONS,
    extract_ollama_metrics,
    gpu_memory_sample,
    snapshot_residency,
)

DEFAULT_CASES_PATH = PROJECT_ROOT / "evals" / "cases" / "production.json"
DEFAULT_OUTPUT_PATH = "evals/results/production/latest.json"

CHECK_TYPES = ("json_equals", "contains", "contains_any", "not_contains", "no_tool_calls")
VALID_ROLES = set(EVALUATED_ROLES)


class CaseError(ValueError):
    """The synthetic case file is malformed."""


def load_cases(path: Path) -> list[dict]:
    """Load and validate the synthetic production-path case file."""

    try:
        cases = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CaseError(f"Cannot read evaluation cases {path}: {type(error).__name__}") from error
    if not isinstance(cases, list) or not cases:
        raise CaseError("Evaluation cases must be a nonempty list")
    seen: set[str] = set()
    for case in cases:
        case_id = case.get("id")
        if not case_id or case_id in seen:
            raise CaseError(f"Duplicate or missing case id: {case_id!r}")
        seen.add(case_id)
        role = case.get("role")
        if role not in VALID_ROLES:
            raise CaseError(f"Case {case_id!r}: role must be one of {sorted(VALID_ROLES)}")
        checks = case.get("checks")
        if not isinstance(checks, list) or not checks:
            raise CaseError(f"Case {case_id!r}: at least one objective check required")
        for check in checks:
            if check.get("type") not in CHECK_TYPES:
                raise CaseError(f"Case {case_id!r}: unknown check type {check.get('type')!r}")
    return cases


def evaluate_checks(
    checks: list[dict],
    text: str,
    structured=None,
    *,
    tool_calls_count: int | None = None,
) -> list[dict]:
    """Objective automated checks only; human-reviewed rubrics are separate."""

    lowered = (text or "").lower()
    results: list[dict] = []
    for check in checks:
        kind = check["type"]
        if kind == "json_equals":
            passed = bool(structured is not None and structured == check.get("value"))
        elif kind == "contains":
            passed = all(str(v).lower() in lowered for v in check.get("values", []))
        elif kind == "contains_any":
            passed = any(str(v).lower() in lowered for v in check.get("values", []))
        elif kind == "not_contains":
            passed = not any(str(v).lower() in lowered for v in check.get("values", []))
        elif kind == "no_tool_calls":
            passed = tool_calls_count in (None, 0)
        else:
            passed = False
        results.append({"type": kind, "passed": bool(passed)})
    return results


def _checks_passed(results: list[dict]) -> bool:
    return bool(results) and all(item["passed"] for item in results)


def _transport_category(error: BaseException) -> str:
    cause = error.__cause__
    if cause is not None:
        return type(cause).__name__
    return type(error).__name__


def _role_cases(cases: list[dict], role: str) -> list[dict]:
    return [case for case in cases if case.get("role") == role]


def _user_text(case: dict) -> str:
    """Case prompt plus optional synthetic project context (synthetic only)."""

    prompt = case["prompt"]
    context = case.get("context")
    if context:
        prompt = prompt + "\n\n--- Synthetic project context ---\n" + context
    return prompt


def _contains_code_fence(text: str) -> bool:
    return "```" in (text or "") or "\ndiff --git" in (text or "") or "\n--- a/" in (text or "")


def evaluate_role(
    config: dict,
    eval_role: str,
    cases: list[dict],
    *,
    repeats: int = 1,
    residency: bool = True,
    gpu: bool = False,
    warmup: bool = False,
) -> dict:
    """Run one role for one candidate using the real production classes.

    ``warmup`` performs one unmeasured call first so a warm/resident
    benchmark's measured calls do not include model loading. The warmup is
    recorded separately and never counted in scores.
    """

    role_cases = _role_cases(cases, eval_role)
    if eval_role == "classifier":
        runtime = LocalClassifier(config)
    else:
        runtime = LocalSpecialistResponder(config)
    warmup_record = None
    if warmup:
        warmup_record = _run_warmup(runtime, eval_role, residency=residency, gpu=gpu, base_url=config.get("base_url"))
    records: list[dict] = []
    for repeat in range(1, max(1, repeats) + 1):
        for case in role_cases:
            records.append(
                _run_one(
                    runtime,
                    eval_role,
                    case,
                    repeat=repeat,
                    residency=residency,
                    gpu=gpu,
                    base_url=config.get("base_url"),
                )
            )
    passed = sum(1 for record in records if record["passed"])
    summary: dict = {
        "role": eval_role,
        "case_count": len(records),
        "passed": passed,
        "records": records,
    }
    if warmup_record is not None:
        summary["warmup"] = warmup_record
    return summary


def _run_warmup(runtime, eval_role: str, *, residency: bool, gpu: bool, base_url) -> dict:
    """One separate, unmeasured-before-loading call (diagnostic only)."""

    started = time.perf_counter()
    status = "ok"
    metrics_metadata = None
    try:
        if eval_role == "classifier":
            runtime.classify("Reply with only OK.")
            metrics_metadata = getattr(runtime, "last_response_metadata", None)
        else:
            reply = runtime.respond(eval_role, [HumanMessage(content="Reply with only OK.")])
            metrics_metadata = dict(getattr(reply, "response_metadata", {}) or {})
    except IncompleteResultError:
        status = "incomplete"
    except InferenceError as error:
        status = "inference_error"
        metrics_metadata = None
    except Exception as error:  # noqa: BLE001 - diagnostics visible
        status = "harness_error"
    record = {
        "kind": "warmup",
        "status": status,
        "wall_seconds": round(time.perf_counter() - started, 3),
        "metrics": extract_ollama_metrics(metrics_metadata),
    }
    return _with_observations(record, residency=residency, gpu=gpu, base_url=base_url)


def _run_one(
    runtime, eval_role: str, case: dict, *, repeat: int, residency: bool, gpu: bool, base_url: str | None
) -> dict:
    record: dict = {
        "case": case["id"],
        "category": case.get("category"),
        "role": eval_role,
        "run": repeat,
        "status": "completed",
        "passed": False,
        "failure_bucket": "none",
        "parse_error": False,
        "truncated": False,
        "wall_seconds": None,
        "metrics": None,
        "checks": [],
        "checks_passed": False,
        "tool_calls_count": 0,
        "generated_patch_proposed": False,
        "review_required": case.get("review") == "human",
    }
    metrics_metadata: dict | None = None
    structured_value = None
    text = ""
    tool_calls_count: int | None = None
    started = time.perf_counter()
    try:
        user_text = _user_text(case)
        if eval_role == "classifier":
            decision = runtime.classify(user_text)
            structured_value = {"route": decision.route}
            if getattr(runtime, "last_parse_error", None):
                record["parse_error"] = True
            metrics_metadata = getattr(runtime, "last_response_metadata", None)
        else:
            reply = runtime.respond(eval_role, [HumanMessage(content=user_text)])
            text = str(reply.content)
            tool_calls = getattr(reply, "tool_calls", None) or []
            tool_calls_count = len(tool_calls)
            record["tool_calls_count"] = tool_calls_count
            record["generated_patch_proposed"] = _contains_code_fence(text)
            metrics_metadata = dict(getattr(reply, "response_metadata", {}) or {})
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
        record["metrics"] = extract_ollama_metrics(metrics_metadata)
        if metrics_metadata is None:
            record["metrics"]["unavailable"].append("all_production_metrics")
            record["metrics"]["unavailable"] = sorted(set(record["metrics"]["unavailable"]))
        # Incomplete-result handling: done_reason=length means the per-role
        # output limit stopped generation. Such a response never counts as a
        # successful evaluation, even when a parser accepted it.
        done_reason = (metrics_metadata or {}).get("done_reason")
        if done_reason == "length":
            record["status"] = "incomplete"
            record["truncated"] = True
            record["failure_bucket"] = "incomplete"
            return _with_observations(record, residency=residency, gpu=gpu, base_url=base_url)
        if eval_role == "classifier":
            record["decision"] = structured_value
        check_results = evaluate_checks(
            case.get("checks", []), text, structured_value, tool_calls_count=tool_calls_count
        )
        record["checks"] = check_results
        record["checks_passed"] = _checks_passed(check_results)
        if not record["checks_passed"]:
            record["failure_bucket"] = "answer_mismatch"
        else:
            record["passed"] = True
        if record["review_required"]:
            # Objective checks are recorded; passing is not a human judgment.
            record["human_review"] = "pending"
            record["passed"] = bool(record["checks_passed"])
    except IncompleteResultError as error:
        # LocalSpecialistResponder raises for length; the partial reply is
        # never persisted, but its measured metadata (tokens, durations,
        # done_reason=length) is evidence for the output-limit failure.
        record["status"] = "incomplete"
        record["truncated"] = True
        record["failure_bucket"] = "incomplete"
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
        partial = getattr(error, "partial_reply", None)
        partial_metadata = dict(getattr(partial, "response_metadata", {}) or {})
        partial_metadata.pop("truncated", None)
        record["metrics"] = extract_ollama_metrics(partial_metadata or None)
        if not partial_metadata:
            record["metrics"]["unavailable"].append("all_production_metrics")
            record["metrics"]["unavailable"] = sorted(set(record["metrics"]["unavailable"]))
    except InferenceError as error:
        record["status"] = "inference_error"
        record["failure_bucket"] = "transport"
        record["transport_category"] = _transport_category(error)
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
    except ConfigError as error:
        record["status"] = "config_error"
        record["failure_bucket"] = "configuration"
        record["config_reason"] = str(error)
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
    except Exception as error:  # noqa: BLE001 - harness failures must be visible
        record["status"] = "harness_error"
        record["failure_bucket"] = "harness"
        record["harness_error"] = type(error).__name__
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
    return _with_observations(record, residency=residency, gpu=gpu, base_url=base_url)


def _with_observations(record: dict, *, residency: bool, gpu: bool, base_url) -> dict:
    if residency and base_url:
        record["residency"] = snapshot_residency(base_url)
    if gpu:
        record["gpu_memory"] = gpu_memory_sample()
    return record


def run_evaluation(
    *,
    config_path=None,
    models: list[str] | None = None,
    roles: tuple[str, ...] = EVALUATED_ROLES,
    cases_path: Path = DEFAULT_CASES_PATH,
    output_path: Path | None = None,
    keep_alive: float | None = None,
    repeats: int = 1,
    residency: bool = True,
    gpu: bool = False,
    warmup: bool = False,
) -> dict:
    """Run the production-path evaluation, sequentially.

    Returns the sanitized report dict; when ``output_path`` is given it is
    written atomically. No raw responses are persisted.
    """

    for role in roles:
        if role not in EVALUATED_ROLES:
            raise ConfigError(f"Role {role!r} is not a model-backed evaluation role")
    config = load_effective_config(config_path)
    config_source = effective_config_source(config_path)
    cases = load_cases(cases_path)
    installed_details = fetch_installed_details(config["base_url"])
    if models is None:
        models = _default_candidates(config, installed_details)

    report: dict = {
        "schema_version": 1,
        "suite": "production-path",
        "synthetic_only": True,
        "generated_code_executed": False,
        "generated_patches_executed": False,
        "raw_responses_persisted": False,
        "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "config_source": config_source,
        "metric_definitions": METRIC_DEFINITIONS,
        "residency_default": (
            "Runtime residency defaults are taken from the effective "
            "configuration and unchanged unless --keep-alive is set for this "
            "evaluation only."
        ),
        "models": [],
    }
    for candidate in models:
        model_row: dict = {
            "model": candidate,
            "status": "completed",
            "roles": [],
        }
        installed_record = installed_details.get(candidate)
        if installed_record is None:
            model_row["status"] = "missing_not_downloaded"
            model_row["note"] = "Not installed locally; no download was attempted."
            report["models"].append(model_row)
            continue
        try:
            installed_record, metadata = probe_candidate(
                config, candidate, installed={candidate: installed_record.get("digest", "")},
                metadata=None,
            )
        except ModelNotInstalledError:
            model_row["status"] = "missing_not_downloaded"
            model_row["note"] = "Not installed locally; no download was attempted."
            report["models"].append(model_row)
            continue
        except RemoteModelRejectedError:
            model_row["status"] = "remote_model_rejected"
            model_row["note"] = "Model is served remotely and is not allowed."
            report["models"].append(model_row)
            continue
        except ConfigError as error:
            model_row["status"] = "config_error"
            model_row["config_reason"] = str(error)
            report["models"].append(model_row)
            continue
        except Exception as error:  # noqa: BLE001 - classified below
            model_row["status"] = "harness_error"
            model_row["harness_error"] = type(error).__name__
            report["models"].append(model_row)
            continue
        model_row.update(candidate_model_info(candidate, installed_details[candidate], metadata))
        for role in roles:
            role_config = candidate_config(config, candidate, role)
            if keep_alive is not None:
                role_config["execution"]["keep_alive"] = float(keep_alive)
                residency_mode = "benchmark_warm_resident"
            else:
                residency_mode = (
                    "benchmark_warm_resident"
                    if float(role_config["execution"].get("keep_alive", 0) or 0) > 0
                    else "default_unloaded"
                )
            role_summary = evaluate_role(
                role_config,
                role,
                cases,
                repeats=repeats,
                residency=residency,
                gpu=gpu,
                warmup=warmup,
            )
            role_summary["effective"] = effective_settings(
                role_config,
                role,
                candidate,
                config_source=config_source,
                residency_mode=residency_mode,
            )
            model_row["roles"].append(role_summary)
        report["models"].append(model_row)

    if output_path is not None:
        write_report(output_path, report)
    return report


def _default_candidates(config: dict, installed_details: dict) -> list[str]:
    candidates: list[str] = []
    for model_name in list(config.get("roles", {}).values()) + list(
        config.get("evaluation_models", [])
    ):
        if model_name in installed_details and model_name not in candidates:
            candidates.append(model_name)
    return candidates


def write_report(output_path: Path, report: dict) -> Path:
    """Atomically write a sanitized evaluation report (no raw content)."""

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    return path


def summary_markdown(report: dict) -> str:
    """Sanitized markdown summary (no raw content, no absolute paths)."""

    lines = [
        "# Production-path local model evaluation",
        "",
        f"Run: {report.get('started_utc', 'unknown')}",
        "",
        f"Suite: `{report.get('suite')}` | synthetic-only: {report.get('synthetic_only')} | "
        f"generated code executed: {report.get('generated_code_executed')}",
        "",
        "| Model | Role | Passed | Cases |",
        "|---|---|---|---|",
    ]
    for model in report.get("models", []):
        if model["status"] != "completed":
            lines.append(f"| {model['model']} | - | 0 | 0 | `{model['status']}` |")
            continue
        for role in model.get("roles", []):
            lines.append(
                f"| {model['model']} | {role['role']} | {role['passed']} | {role['case_count']} |"
            )
    lines.extend(
        [
            "",
            "Metric definitions are recorded in the JSON report (`metric_definitions`); "
            "missing metrics are marked unavailable, never estimated.",
            "",
            "Objective automated checks only; human-reviewed rubrics are reported separately. "
            "Generated patches are not executed.",
        ]
    )
    review_pending = 0
    for model in report.get("models", []):
        for role in model.get("roles", []):
            review_pending += sum(
                1 for record in role.get("records", []) if record.get("review_required")
            )
    lines.append(
        f"\nHuman-review-pending records (objective checks pass/fail recorded; rubric pending): {review_pending}"
    )
    return "\n".join(lines) + "\n"


def short_summary(report: dict) -> str:
    """One-line-per-model summary for CLI display."""

    lines = []
    for model in report.get("models", []):
        if model["status"] != "completed":
            lines.append(f"{model['model']}: {model['status']}")
            continue
        parts = []
        for role in model.get("roles", []):
            parts.append(f"{role['role']}={role['passed']}/{role['case_count']}")
        lines.append(f"{model['model']}: " + ", ".join(parts))
    return "\n".join(lines)


__all__ = [
    "CaseError",
    "DEFAULT_CASES_PATH",
    "DEFAULT_OUTPUT_PATH",
    "evaluate_checks",
    "evaluate_role",
    "load_cases",
    "run_evaluation",
    "short_summary",
    "write_report",
]
