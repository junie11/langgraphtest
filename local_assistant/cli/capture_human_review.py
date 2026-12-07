"""Authorized synthetic human-review capture (local only).

Captures the currently pending ``review=human`` cases (3 cases x 5 installed
models x 1 repeat = 15 calls) through the REAL production
``LocalSpecialistResponder`` with unchanged prompts, role settings, and output
limits. Responses are saved ONLY into the git-ignored ``evals/results/local/``
directory after the destination is verified ignored; shared reports receive
sanitized metadata only.
"""

import argparse
from pathlib import Path

from ..core.paths import PROJECT_ROOT
from ..evaluation.human_review import (
    DEFAULT_REVIEW_PACKET,
    HUMAN_REVIEW_DIR,
    capture_human_review,
    packet_markdown,
    select_human_review_cases,
)
from ..evaluation.harness import DEFAULT_CASES_PATH, load_cases


def validate_packet(packet: dict, expected_cases: int) -> dict:
    """Validation summary (no response content)."""

    records = [record for record in packet.get("records", []) if "response" in record]
    models = {record["model"] for record in records}
    pairs = {(record["model"], record["case"]) for record in records}
    statuses = sorted({record["status"] for record in records})
    incomplete = sum(1 for record in records if record["status"] == "incomplete")
    completed = sum(1 for record in records if record["status"] == "completed")
    all_captured = len(pairs) == len(models) * expected_cases and not any(
        record["status"] in ("missing_not_downloaded",) for record in packet.get("records", [])
    )
    return {
        "records_total": len(records),
        "models": len(models),
        "cases_per_model": expected_cases,
        "unique_model_case_pairs": len(pairs),
        "statuses": statuses,
        "completed": completed,
        "incomplete": incomplete,
        "all_captured": all_captured,
    }


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Capture synthetic human-review responses (review=human cases) through "
            "the real production specialist runtime. Responses are saved only into "
            "the git-ignored evals/results/local/ directory after verification."
        )
    )
    parser.add_argument("--models", nargs="+", help="Explicit installed local candidates.")
    parser.add_argument("--config", help="Explicit role-config path (else local override, else example).")
    parser.add_argument("--cases", default=str(DEFAULT_CASES_PATH))
    parser.add_argument("--output", default=str(DEFAULT_REVIEW_PACKET))
    parser.add_argument("--keep-alive", type=float, default=900.0, help="Residency for this capture only (seconds); never written to config files.")
    parser.add_argument("--no-gpu", action="store_true", help="Skip nvidia-smi samples (read-only when enabled).")
    parser.add_argument(
        "--response-mode",
        choices=("explanation", "implementation"),
        default="explanation",
        help="Coding system prompt mode; explanation preserves historical behavior.",
    )
    args = parser.parse_args(argv)

    output = (PROJECT_ROOT / args.output).resolve()
    if not output.is_relative_to((PROJECT_ROOT / "evals/results/local").resolve()):
        parser.error("Output must stay inside evals/results/local (ignored directory).")

    packet = capture_human_review(
        config_path=Path(args.config) if args.config else None,
        models=args.models,
        cases_path=Path(args.cases),
        output_path=output,
        keep_alive=args.keep_alive,
        verify_ignored=True,
        gpu=not args.no_gpu,
        benchmark_path=PROJECT_ROOT / "evals/results/production/latest.json",
        response_mode=args.response_mode,
    )
    review_cases = select_human_review_cases(load_cases(Path(args.cases)))
    validation = validate_packet(packet, len(review_cases))
    print(
        f"Captured {validation['records_total']}/{len(review_cases) * (len(packet['models']) or 1)} "
        f"synthetic human-review responses across {validation['models']} models "
        f"({validation['completed']} completed, {validation['incomplete']} incomplete).",
        flush=True,
    )
    print("Statuses seen:", ", ".join(validation["statuses"]), flush=True)
    print("All (model, case) pairs captured:", validation["all_captured"], flush=True)
    print("Destination verified git-ignored before writing.", flush=True)
    print("Saved packet to " + str(output.relative_to(PROJECT_ROOT)), flush=True)
    markdown_path = output.with_name(output.stem + ".md")
    markdown_path.write_text(packet_markdown(packet), encoding="utf-8")
    print("Saved review sheet to " + str(markdown_path.relative_to(PROJECT_ROOT)), flush=True)


if __name__ == "__main__":
    main()
