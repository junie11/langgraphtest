"""Measurement capture for local model evaluation.

Definitions (see also ``METRIC_DEFINITIONS``):

- ``wall_seconds``: time.perf_counter() around the production call.
- ``load_duration_s`` / ``prompt_eval_duration_s`` / ``eval_duration_s`` /
  ``total_duration_s``: Ollama response_metadata durations, reported as
  INTEGER NANOSECONDS, converted to seconds.
- ``prompt_tokens`` / ``generated_tokens``: Ollama ``prompt_eval_count`` /
  ``eval_count`` (models report token counts).
- ``tokens_per_second``: generated_tokens / eval_duration_s when both are
  available and eval_duration_s > 0; otherwise unavailable.
- ``done_reason``: ``stop`` (natural end) or ``length`` (output limit).

Any metric the runtime does not report is recorded as ``None`` and listed in
``unavailable``. Missing metrics are NEVER estimated as measured values.
Model file size is NOT runtime memory usage.

Memory/GPU observations are SAMPLES: ``snapshot_residency`` reads Ollama's
``/api/ps`` (read-only) and ``gpu_memory_sample`` may run ``nvidia-smi``
(read-only query) when present. Each observation records its method and
limitations ("sampled, not peak").
"""

from __future__ import annotations

import datetime
import shutil
import subprocess

from ..core.models import request_json

OLLAMA_DURATION_KEYS = (
    "total_duration",
    "load_duration",
    "prompt_eval_duration",
    "eval_duration",
)
OLLAMA_COUNT_KEYS = ("prompt_eval_count", "eval_count")

METRIC_DEFINITIONS: dict[str, str] = {
    "wall_seconds": "time.perf_counter() around the production call (includes load for unloaded models)",
    "load_duration_s": "Ollama load_duration (ns -> s); present when the model had to be loaded",
    "prompt_eval_duration_s": "Ollama prompt_eval_duration (ns -> s)",
    "eval_duration_s": "Ollama eval_duration (ns -> s)",
    "total_duration_s": "Ollama total_duration (ns -> s)",
    "prompt_tokens": "Ollama prompt_eval_count (tokens)",
    "generated_tokens": "Ollama eval_count (tokens)",
    "tokens_per_second": "generated_tokens / eval_duration_s; unavailable when either is absent or eval_duration_s == 0",
    "done_reason": "Ollama done_reason: stop (natural end) or length (output limit hit)",
}

RESIDENCY_LIMITATION = (
    "Single /api/ps sample after the response; sizes are Ollama-reported. A "
    "sample is not a peak-residency measurement, and file size is not runtime "
    "memory usage."
)
GPU_LIMITATION = (
    "Single nvidia-smi sample of total GPU memory (MiB); not per-process and "
    "not a peak measurement. Unavailable when nvidia-smi is absent or fails."
)


def _as_seconds(value) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value) / 1_000_000_000, 4)
    except (TypeError, ValueError):
        return None


def _as_int(value) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def extract_ollama_metrics(metadata: dict | None) -> dict:
    """Extract measured metrics from Ollama response metadata.

    Keys absent from ``metadata`` (or non-numeric) become ``None`` and are
    listed in ``unavailable``; nothing is estimated.
    """

    metadata = dict(metadata or {})
    unavailable: list[str] = []

    durations = {key: _as_seconds(metadata.get(key)) for key in OLLAMA_DURATION_KEYS}
    counts = {
        "prompt_tokens": _as_int(metadata.get("prompt_eval_count")),
        "generated_tokens": _as_int(metadata.get("eval_count")),
    }

    for key, value in {
        "total_duration": durations["total_duration"],
        "load_duration": durations["load_duration"],
        "prompt_eval_duration": durations["prompt_eval_duration"],
        "eval_duration": durations["eval_duration"],
        "prompt_eval_count": counts["prompt_tokens"],
        "eval_count": counts["generated_tokens"],
    }.items():
        if value is None:
            unavailable.append(key)

    tokens_per_second = None
    eval_duration_s = durations["eval_duration"]
    generated = counts["generated_tokens"]
    if eval_duration_s is not None and eval_duration_s > 0 and generated is not None:
        tokens_per_second = round(generated / eval_duration_s, 2)
    else:
        unavailable.append("tokens_per_second")

    done_reason = metadata.get("done_reason")
    if not isinstance(done_reason, str) or not done_reason:
        done_reason = None
        unavailable.append("done_reason")

    return {
        "total_duration_s": durations["total_duration"],
        "load_duration_s": durations["load_duration"],
        "prompt_eval_duration_s": durations["prompt_eval_duration"],
        "eval_duration_s": eval_duration_s,
        "prompt_tokens": counts["prompt_tokens"],
        "generated_tokens": counts["generated_tokens"],
        "tokens_per_second": tokens_per_second,
        "done_reason": done_reason,
        "unavailable": sorted(set(unavailable)),
    }


def snapshot_residency(base_url: str) -> dict:
    """Read-only ``/api/ps`` sample of loaded models (GPU/VRAM residency).

    Records method and limitation; always returns a dict. On failure the
    observation is marked unavailable - it is never estimated.
    """

    observation = {
        "method": "ollama /api/ps (loopback, read-only)",
        "sampled_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "limitation": RESIDENCY_LIMITATION,
        "loaded_models": [],
        "unavailable": False,
    }
    try:
        data = request_json(base_url, "/api/ps")
    except Exception as error:  # noqa: BLE001 - surfaced as observation metadata
        observation["unavailable"] = True
        observation["error"] = type(error).__name__
        return observation
    for model in data.get("models", []):
        observation["loaded_models"].append(
            {
                "model": model.get("name"),
                "size_bytes": model.get("size"),
                "size_vram_bytes": model.get("size_vram"),
                "digest": model.get("digest"),
            }
        )
    return observation


def gpu_memory_sample() -> dict:
    """Optional read-only nvidia-smi total-memory sample (method + limits)."""

    observation = {
        "method": "nvidia-smi --query-gpu=memory.used,memory.total (MiB, one sample)",
        "limitation": GPU_LIMITATION,
        "unavailable": True,
    }
    executable = shutil.which("nvidia-smi")
    if executable is None:
        observation["error"] = "nvidia-smi_not_found"
        return observation
    try:
        completed = subprocess.run(
            [executable, "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        observation["error"] = type(error).__name__
        return observation
    try:
        used_mib, total_mib = (int(part.strip()) for part in completed.stdout.strip().splitlines()[0].split(","))
    except (ValueError, IndexError):
        observation["error"] = "unparseable_nvidia_smi_output"
        return observation
    observation["unavailable"] = False
    observation["used_mib"] = used_mib
    observation["total_mib"] = total_mib
    return observation


__all__ = [
    "METRIC_DEFINITIONS",
    "extract_ollama_metrics",
    "gpu_memory_sample",
    "snapshot_residency",
]
