"""Run the production-path local model evaluation.

Distinct from ``local_assistant.cli.evaluate`` (raw-model smoke tests): this
entry point evaluates the real LocalClassifier / LocalSpecialistResponder
runtime with its real prompts, schemas, parsing, role settings, and
incomplete-result handling. Scores are stored separately and are never mixed
with the raw smoke results.
"""

import argparse
from pathlib import Path

from ..core.paths import PROJECT_ROOT
from ..evaluation import EVALUATED_ROLES
from ..evaluation.harness import (
    DEFAULT_CASES_PATH,
    DEFAULT_OUTPUT_PATH,
    run_evaluation,
    short_summary,
    summary_markdown,
    write_report,
)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Production-path evaluation of installed local models "
            "(LocalClassifier/LocalSpecialistResponder). Sequential, local-only, "
            "no downloads, no code execution."
        )
    )
    parser.add_argument("--models", nargs="+", help="Explicit local candidates (default: effective config roles + evaluation_models).")
    parser.add_argument("--roles", nargs="+", choices=EVALUATED_ROLES, default=list(EVALUATED_ROLES))
    parser.add_argument("--config", help="Explicit role-config path (else local override, else example).")
    parser.add_argument("--cases", default=str(DEFAULT_CASES_PATH))
    parser.add_argument("--output", default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--keep-alive", type=float, help="Benchmark-only residency override (seconds); never written to config files.")
    parser.add_argument("--repeats", type=int, default=1, help="Identical repeats per case (variability evidence).")
    parser.add_argument("--no-residency", action="store_true", help="Skip /api/ps residency samples.")
    parser.add_argument("--gpu", action="store_true", help="Also sample nvidia-smi total GPU memory (read-only).")
    parser.add_argument("--warmup", action="store_true", help="One unmeasured warm-up call per role before scored runs (for warm/resident benchmarks).")
    args = parser.parse_args(argv)

    output = (PROJECT_ROOT / args.output).resolve()
    if not output.is_relative_to((PROJECT_ROOT / "evals/results").resolve()):
        parser.error("Output must stay inside evals/results")

    report = run_evaluation(
        config_path=Path(args.config) if args.config else None,
        models=args.models,
        roles=tuple(args.roles),
        cases_path=Path(args.cases),
        output_path=output,
        keep_alive=args.keep_alive,
        repeats=args.repeats,
        residency=not args.no_residency,
        gpu=args.gpu,
        warmup=args.warmup,
    )
    print(short_summary(report), flush=True)
    print("Saved sanitized production-path results to " + str(output.relative_to(PROJECT_ROOT)), flush=True)
    if output.is_relative_to((PROJECT_ROOT / "evals/results").resolve()):
        summary_path = output.with_name(output.stem + "_summary.md")
        summary_path.write_text(summary_markdown(report), encoding="utf-8")
        print("Saved summary to " + str(summary_path.relative_to(PROJECT_ROOT)), flush=True)


if __name__ == "__main__":
    main()
