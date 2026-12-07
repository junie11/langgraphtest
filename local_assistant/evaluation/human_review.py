"""Synthetic human-review capture for the pending ``review=human`` cases.

Explicitly authorized exception: this module persists ONLY synthetic prompts
and model responses for the ``review=human`` cases (currently 3 cases x 5
installed models x 1 repeat = 15 calls) into an IGNORED local directory
(``evals/results/local/``). The destination is verified git-ignored before
anything is written; nothing is written anywhere else and no raw response is
ever copied into shared reports.

Boundaries (unchanged from the production harness):

- Real production class ``LocalSpecialistResponder`` is used with its real
  per-role system prompts, per-role output limits (assistant 512 / coding
  1024), temperature 0, num_ctx 4096, think disabled, no tools. Output caps
  are NOT raised and prompts are NOT repaired.
- One model resident at a time: each model gets a single warm-up call, then
  its calls run while ``/api/ps`` is sampled to VERIFY residency (never
  assumed), then the model is unloaded with an explicit keep_alive=0 probe
  before the next model starts.
- Incomplete results are PRESERVED in the packet (partial reply content,
  ``completed=false``, ``truncated``, ``done_reason``, measured tokens) and
  are never re-run or "repaired".
- No retries, no generated-code execution, no downloads/deletions.
- Only synthetic data: no personal records, credentials, conversation
  history, or private configuration contents are read or captured; the
  packet carries allowlisted model metadata and effective settings only.
"""

from __future__ import annotations

import datetime
import json
import subprocess
import time
from pathlib import Path

from langchain_core.messages import HumanMessage

from ..core.models import (
    ConfigError,
    IncompleteResultError,
    InferenceError,
    ModelNotInstalledError,
    RemoteModelRejectedError,
    num_predict_for,
)
from ..core.paths import PROJECT_ROOT
from ..core.routing import RESPONSE_MODES, LocalSpecialistResponder
from .config import (
    candidate_config,
    candidate_model_info,
    effective_config_source,
    effective_settings,
    fetch_installed_details,
    load_effective_config,
    probe_candidate,
)
from .harness import _user_text, load_cases
from .metrics import extract_ollama_metrics, gpu_memory_sample, snapshot_residency

HUMAN_REVIEW_DIR = PROJECT_ROOT / "evals" / "results" / "local"
DEFAULT_REVIEW_PACKET = HUMAN_REVIEW_DIR / "human_review_packet.json"

WARMUP_PROMPT = "Reply with only OK."
UNLOAD_PROBE_PROMPT = "Residency unload probe. Reply with only OK."
# Sanitized summary shown in shared documents only; never responses.
PACKET_TOP_LEVEL_KEYS = (
    "kind",
    "generated_at_utc",
    "synthetic_only",
    "authorized_exception_persists_responses",
    "repeats_per_case",
    "task_notes",
    "runtime",
    "config_source",
    "benchmark_digest_check",
    "residency_mode",
    "caps_unchanged",
    "prompts_unrepaired",
    "no_retries",
    "no_code_execution",
    "no_downloads",
    "human_cases",
    "models",
    "effective_settings",
    "records",
    "residency_verifications",
    "gpu_samples",
)


def select_human_review_cases(cases: list[dict]) -> list[dict]:
    """Cases flagged ``review == "human"`` (objective checks recorded there)."""

    selected = [case for case in cases if case.get("review") == "human"]
    if not selected:
        raise ConfigError("No review=human cases found; nothing to capture.")
    return selected


def is_git_ignored(path: Path) -> bool:
    """True when ``git check-ignore`` confirms the path is ignored."""

    try:
        proc = subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "check-ignore", "-q", str(path)],
            capture_output=True,
            timeout=15,
        )
    except OSError:
        return False
    return proc.returncode == 0


def ensure_ignored_destination(path: Path) -> None:
    """Refuse to write unless the exact destination is git-ignored."""

    if not is_git_ignored(path):
        raise ConfigError(
            "Refusing to write human-review packet: destination is not "
            f"git-ignored ({path})"
        )


def _benchmark_digests(benchmark_path: Path | None) -> dict[str, str] | None:
    """Digests recorded by the reviewed benchmark (for exact reuse)."""

    if benchmark_path is None:
        return None
    try:
        report = json.loads(Path(benchmark_path).read_text(encoding="utf-8"))
    except OSError:
        return None
    digests: dict[str, str] = {}
    for model in report.get("models", []):
        digest = model.get("digest")
        if model.get("model") and digest:
            digests[model["model"]] = digest
    return digests or None


def _probe_status(snapshot: dict) -> list[str]:
    return [str(item.get("model", "")) for item in snapshot.get("loaded_models", [])]


def _verify_residency(snapshot: dict, expected: list[str]) -> bool:
    return _probe_status(snapshot) == expected


def _unload_model(runtime) -> str:
    """One keep_alive=0 production call; Ollama unloads the model after it."""

    try:
        runtime.respond("assistant", [HumanMessage(content=UNLOAD_PROBE_PROMPT)])
        return "ok"
    except IncompleteResultError:
        # Unload still happens after the capped response.
        return "incomplete_response_unload"
    except InferenceError as error:  # noqa: BLE001 - recorded as probe status
        return f"inference_error:{type(error).__name__}"
    except Exception:  # noqa: BLE001 - probe status only
        return "probe_error"


def _capture_one(
    runtime,
    role: str,
    case: dict,
    user_text: str,
    *,
    attempt: int,
    config: dict,
    candidate: str,
    digest: str,
    config_source: str,
) -> dict:
    """One captured inference: fresh context per attempt, never re-run."""

    started = time.perf_counter()
    status = "completed"
    response = ""
    metadata: dict | None = None
    tool_calls_count = 0
    truncated = False
    note = None
    try:
        reply = runtime.respond(role, [HumanMessage(content=user_text)])
        response = str(reply.content)
        tool_calls_count = len(getattr(reply, "tool_calls", None) or [])
        metadata = dict(getattr(reply, "response_metadata", {}) or {})
    except IncompleteResultError as error:
        status = "incomplete"
        truncated = True
        partial = getattr(error, "partial_reply", None)
        response = str(getattr(partial, "content", "") or "")
        metadata = dict(getattr(partial, "response_metadata", {}) or {})
        metadata.pop("truncated", None)
        note = "Output hit the per-role limit; partial response preserved (not re-run)."
    except InferenceError as error:  # noqa: BLE001 - recorded, not retried
        status = "inference_error"
        note = f"Transport failure ({type(error).__name__}); not retried."
        metadata = None
    except Exception as error:  # noqa: BLE001 - recorded, not retried
        status = "harness_error"
        note = f"Harness failure ({type(error).__name__}); not retried."
        metadata = None
    metrics = extract_ollama_metrics(metadata or None)
    if metadata is None:
        metrics["unavailable"].append("all_production_metrics")
        metrics["unavailable"] = sorted(set(metrics["unavailable"]))
    return {
        "model": candidate,
        "digest": digest,
        "role": role,
        "case": case["id"],
        "category": case.get("category"),
        "attempt": attempt,
        "prompt": user_text,
        "response": response,
        "tool_calls_count": tool_calls_count,
        "completed": status == "completed",
        "status": status,
        "truncated": truncated,
        "metrics": metrics,
        "wall_seconds": round(time.perf_counter() - started, 3),
        "output_limit_tokens": num_predict_for(config, role),
        "effective": effective_settings(
            config,
            role,
            candidate,
            config_source=config_source,
            residency_mode="benchmark_warm_resident",
        ),
        "note": note,
    }


def capture_human_review(
    *,
    config_path=None,
    models: list[str] | None = None,
    cases_path: Path = PROJECT_ROOT / "evals" / "cases" / "production.json",
    cases: list[dict] | None = None,
    output_path: Path | None = None,
    keep_alive: float = 900.0,
    verify_ignored: bool = True,
    gpu: bool = False,
    benchmark_path: Path | None = None,
    repeats: int = 1,
    kind: str = "human-review-capture",
    packet_notes: list[str] | None = None,
    response_mode: str = "explanation",
) -> dict:
    """Run the authorized synthetic capture; returns (and writes) the packet.

    ``repeats`` runs each case that many times per model with a FRESH context
    (a new message list) every attempt; attempts are recorded with
    ``attempt`` numbers and are independent. ``kind`` and ``packet_notes``
    label the packet (e.g. a changed-spec diagnostic) without changing scores.
    ``cases`` bypasses the case-file validator when none of the cases carry
    objective checks (no-scoring captures); ``cases_path`` is still used for
    the default when ``cases`` is omitted.
    """

    if response_mode not in RESPONSE_MODES:
        raise ConfigError(f"unknown response_mode: {response_mode!r}")
    config = load_effective_config(config_path)
    config_source = effective_config_source(config_path)
    base_url = config.get("base_url")
    if cases is None:
        cases = load_cases(cases_path)
    cases = select_human_review_cases(cases)
    if any(case.get("role") not in ("assistant", "coding") for case in cases):
        raise ConfigError(
            "Human-review capture supports specialist roles (assistant/coding) only."
        )
    installed = fetch_installed_details(base_url)
    benchmark_digests = _benchmark_digests(benchmark_path)

    candidates = list(models or installed)
    if not candidates:
        raise ConfigError("No candidates to capture.")

    destination = Path(output_path) if output_path is not None else None
    if verify_ignored and destination is not None:
        # Fail fast before any inference: destination must be git-ignored.
        ensure_ignored_destination(destination)

    packet: dict = {
        "kind": kind,
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "synthetic_only": True,
        "authorized_exception_persists_responses": True,
        "repeats_per_case": max(1, repeats),
        "task_notes": packet_notes or [],
        "runtime": "LocalSpecialistResponder (production): real per-role prompts, "
        "per-role output limits (assistant 512 / coding 1024), temperature 0, "
        "num_ctx 4096, think disabled, no tools.",
        "response_mode": response_mode,
        "config_source": config_source,
        "benchmark_digest_check": (
            "verified against evals/results/production/latest.json"
            if benchmark_digests
            else "skipped (no benchmark path)"
        ),
        "residency_mode": "benchmark_warm_resident (one model at a time, verified via /api/ps)",
        "caps_unchanged": True,
        "prompts_unrepaired": True,
        "no_retries": True,
        "no_code_execution": True,
        "no_downloads": True,
        "human_cases": [
            {
                "id": case["id"],
                "role": case["role"],
                "category": case.get("category"),
                "prompt": case["prompt"],
                "context": case.get("context"),
                "review": case.get("review"),
                "rubric_checks": case.get("checks", []),
                "rubric_note": case.get("note"),
            }
            for case in cases
        ],
        "models": [],
        "effective_settings": [],
        "records": [],
        "residency_verifications": [],
        "gpu_samples": [],
    }

    for candidate in candidates:
        if candidate not in installed:
            packet["records"].append(
                {
                    "model": candidate,
                    "status": "missing_not_downloaded",
                    "completed": False,
                    "note": "Not installed locally; no download attempted.",
                }
            )
            continue
        digest = installed[candidate].get("digest", "")
        if benchmark_digests is not None and benchmark_digests.get(candidate) != digest:
            raise ConfigError(
                f"Digest mismatch for {candidate}: installed {digest[:12]}... != "
                f"benchmark {str(benchmark_digests.get(candidate))[:12]}...; "
                "aborting to keep exact reuse."
            )
        try:
            _, metadata = probe_candidate(
                config,
                candidate,
                installed={candidate: digest},
                metadata=None,
            )
        except (ModelNotInstalledError, RemoteModelRejectedError) as error:
            packet["records"].append(
                {"model": candidate, "status": type(error).__name__, "completed": False}
            )
            continue
        model_info = candidate_model_info(candidate, installed[candidate], metadata)
        model_info["benchmark_digest_match"] = (
            True if benchmark_digests is not None else None
        )
        packet["models"].append(model_info)

        role_cases = [case for case in cases if case.get("role") in ("assistant", "coding")]
        # Warm-up: make the candidate resident, then VERIFY.
        first_role = role_cases[0]["role"] if role_cases else "assistant"
        warm_config = candidate_config(config, candidate, first_role)
        warm_config["execution"]["keep_alive"] = float(keep_alive)
        warm_runtime = LocalSpecialistResponder(
            warm_config, response_mode=response_mode
        )
        warmup_snapshot = snapshot_residency(base_url)
        packet["residency_verifications"].append(
            {
                "model": candidate,
                "digest": digest,
                "phase": "before_warmup",
                "ps_loaded_models": _probe_status(warmup_snapshot),
                "verified": _verify_residency(warmup_snapshot, []),
            }
        )
        try:
            warm_runtime.respond(first_role, [HumanMessage(content=WARMUP_PROMPT)])
            warmup_status = "ok"
        except IncompleteResultError:
            warmup_status = "incomplete_response"
        except InferenceError:
            warmup_status = "inference_error"
        except Exception:  # noqa: BLE001 - probe status only
            warmup_status = "harness_error"
        loaded_snapshot = snapshot_residency(base_url)
        packet["residency_verifications"].append(
            {
                "model": candidate,
                "digest": digest,
                "phase": "after_warmup",
                "ps_loaded_models": _probe_status(loaded_snapshot),
                "verified": _verify_residency(loaded_snapshot, [candidate]),
                "warmup_status": warmup_status,
            }
        )

        for case in role_cases:
            role = case["role"]
            role_config = candidate_config(config, candidate, role)
            role_config["execution"]["keep_alive"] = float(keep_alive)
            runtime = LocalSpecialistResponder(
                role_config, response_mode=response_mode
            )
            user_text = _user_text(case)
            for attempt in range(1, max(1, repeats) + 1):
                record = _capture_one(
                    runtime,
                    role,
                    case,
                    user_text,
                    attempt=attempt,
                    config=role_config,
                    candidate=candidate,
                    digest=digest,
                    config_source=config_source,
                )
                packet["records"].append(record)
                packet["effective_settings"].append(record["effective"])

        after_snapshot = snapshot_residency(base_url)
        packet["residency_verifications"].append(
            {
                "model": candidate,
                "digest": digest,
                "phase": "after_calls",
                "ps_loaded_models": _probe_status(after_snapshot),
                "verified": _verify_residency(after_snapshot, [candidate]),
            }
        )
        # Explicit unload probe (keep_alive=0) for THE CANDIDATE model so the
        # next model starts clean, then VERIFY the server is empty. The probe
        # must target the candidate, not the base coordinator role: build the
        # assistant-role config for the candidate with keep_alive=0.
        unload_config = candidate_config(config, candidate, "assistant")
        unload_config["execution"]["keep_alive"] = 0.0
        unload_runtime = LocalSpecialistResponder(
            unload_config, response_mode=response_mode
        )
        probe_status = _unload_model(unload_runtime)
        unloaded_snapshot = snapshot_residency(base_url)
        for _ in range(10):
            if not unloaded_snapshot["loaded_models"]:
                break
            time.sleep(1.0)
            unloaded_snapshot = snapshot_residency(base_url)
        packet["residency_verifications"].append(
            {
                "model": candidate,
                "digest": digest,
                "phase": "after_unload",
                "ps_loaded_models": _probe_status(unloaded_snapshot),
                "verified": not unloaded_snapshot["loaded_models"],
                "unload_probe_status": probe_status,
                "probe_model": candidate,
            }
        )
        if gpu:
            packet["gpu_samples"].append(
                {"model": candidate, **gpu_memory_sample()}
            )

    if output_path is not None:
        if verify_ignored:
            # Second verification immediately before writing.
            ensure_ignored_destination(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    return packet


def packet_markdown(packet: dict) -> str:
    """Human-readable review packet (synthetic prompts + responses only)."""

    lines = [
        "# Synthetic human-review packet",
        "",
        f"Kind: {packet.get('kind')}",
        f"Generated: {packet.get('generated_at_utc')}",
        "",
    ]
    notes = packet.get("task_notes") or []
    if notes:
        lines.append("Task notes:")
        lines.extend(f"- {note}" for note in notes)
        lines.append("")
    lines.extend([
        f"Runtime: {packet.get('runtime')}",
        f"Residency: {packet.get('residency_mode')}",
        f"Repeats per case: {packet.get('repeats_per_case')}",
        f"Caps unchanged: {packet.get('caps_unchanged')} | prompts unrepaired: "
        f"{packet.get('prompts_unrepaired')} | no retries: {packet.get('no_retries')} "
        f"| no code execution: {packet.get('no_code_execution')}",
        "",
    ])
    records: list[dict] = []
    for model in packet.get("models", []):
        for record in packet.get("records", []):
            if record.get("model") == model.get("model"):
                records.append(record)
    for record in records:
        if "response" not in record:
            continue
        lines.append(f"## {record['model']} - {record['case']} ({record['role']})"
                     f" - attempt {record.get('attempt', 1)}")
        lines.append("")
        lines.append(f"- Status: `{record['status']}` | completed: {record['completed']} "
                     f"| truncated: {record['truncated']}")
        metrics = record.get("metrics") or {}
        lines.append(
            f"- Output limit: {record.get('output_limit_tokens')} tokens | "
            f"generated: {metrics.get('generated_tokens')} | done_reason: "
            f"{metrics.get('done_reason')} | wall: {record.get('wall_seconds')} s"
        )
        settings = record.get("effective") or {}
        lines.append(
            f"- Settings: temperature {settings.get('temperature')}, num_ctx "
            f"{settings.get('context_limit_tokens')}, keep_alive "
            f"{settings.get('keep_alive_seconds')} s, think {settings.get('think')}, "
            f"config_source {settings.get('config_source')}"
        )
        lines.append("")
        lines.append("### Prompt (synthetic)")
        lines.append("")
        lines.append("```text")
        lines.append(record["prompt"])
        lines.append("```")
        lines.append("")
        lines.append("### Response")
        lines.append("")
        lines.append("```text")
        lines.append(record["response"] or "(empty)")
        lines.append("```")
        lines.append("")
        if record.get("note"):
            lines.append(f"Note: {record['note']}")
            lines.append("")
    return "\n".join(lines) + "\n"
