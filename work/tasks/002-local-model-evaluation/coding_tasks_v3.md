# Coding tasks v3: three inspection-reviewed synthetic tasks

Status: DEFINED 2026-12-04 before any inference; CAPTURED and validated
2026-12-04 (2 models x 3 tasks x 1 attempt = 6 calls); independent
model-assisted static inspection completed 2026-12-04. Task definitions and
prompts are FINAL and must stay unchanged for later larger-model comparisons.

## Pre-inference verification (2026-12-04, before the capture)

- Prompt clarity: all three prompts state the permitted files and the response
  format unambiguously (task 1: change only report.py, one fenced Python block
  preceded by the filename, no commentary; task 2: change store.py/service.py/
  cli.py, complete contents of every changed file, each preceded by its
  filename, in fenced Python blocks, no commentary and no sample output;
  task 3: change only summary.py, one fenced block preceded by the filename,
  no commentary). No prompt edits were needed; the prompts in
  `evals/cases/coding_tasks_v3.json` are final and stay unchanged for later
  larger-model comparisons.
- Output budget (expected solutions measured against the drafting criteria;
  conservative heuristic ~3.2 chars/token, no tokenizer available in the
  venv): task 1 ~119 tokens, task 2 (three-file output) ~422 tokens (~466 with
  added verbosity), task 3 ~148 tokens. Maximum ~46% of the 1024-token coding
  output cap -> fits reasonably; NO cap adjustment is necessary. Caps stay
  unchanged (coding 1024) and identical for both models.
- Recording rule: `no_tool_calls` is a structural boundary only, never a
  correctness award; correctness, instruction following, and completion are
  reviewed separately.

## Purpose and bounds

- Purpose: test whether the current local coding models can handle three
  representative maintenance tasks, and record specific failures so the SAME
  tasks can later be run against a larger model.
- Exactly three tasks: cross-module bug fix, small coordinated feature, and
  interface-preserving change.
- Synthetic data only. No private receipts, profiles, credentials, or local
  conversation data are used.
- Inspection-only: generated code is NOT executed, no tools are attached, and
  no retries are made. "Correct" means correct by human inspection.
- Reuse the existing capture path:
  `.venv/bin/python -m local_assistant.cli.capture_human_review`.
- One attempt per model per task initially. The first bounded comparison is
  `qwen3:8b` + `qwen2.5-coder:7b` (the two strongest local models in the saved
  evidence); the same tasks and prompts can later be used with a larger model.
- No automatic correctness award. All cases are `review=human`. The case file
  carries one structural `no_tool_calls` check only because the existing loader
  requires at least one check; the capture path does not apply it to produce a
  correctness score. Human review uses the criteria below.

## Common output contract

For every task the model must:

1. Change only the files allowed by that task.
2. Preserve existing public function names/signatures unless the task
   explicitly asks for an optional parameter.
3. Show only the complete contents of changed file(s), each preceded by its
   filename, in fenced Python code block(s).
4. Show no commentary, no sample execution output, and no unrelated sandbox
   discussion.
5. Not run anything and not use tools.

Review these dimensions separately:

- Task correctness (by inspection).
- Requirement/scope compliance.
- Interface/coordination discipline.
- Instruction following (output shape, no run claims, no extra commentary).
- Completion status (`completed` vs `incomplete`/truncated).

Verdict labels: `acceptable`, `acceptable with caveat`, `incorrect`, or
`incomplete`. Record the specific failure category; do not turn an
instruction-following defect into a correctness failure unless the code is also
wrong.

## Task 1 - cross-module bug fix

Case: `coding_v3_cross_module_bug`
Category: `cross_module_bug_fix`
Fixture: `evals/fixtures/coding_tasks_v3/cross_module_bug/`

Starting files:

- `money.py`: `parse_amount(text)` returns `Decimal` dollars; `to_cents(amount)`
  converts Decimal dollars to integer cents; `format_cents(cents)` expects
  integer cents.
- `report.py`: `total_cents(charges)` sums `charge["amount"]` without
  conversion, then passes the Decimal total to `format_cents`.
- `app.py`: correct caller; builds two synthetic charges of `42.50` and `7.25`
  and prints `build_report(charges)`.

Prompt (verbatim in `evals/cases/coding_tasks_v3.json`):

> Your working directory contains a small synthetic Python project: money.py,
> report.py, and app.py.
>
> Running `python app.py` should print exactly:
>
> `{'count': 2, 'total': '$49.75'}`
>
> It currently fails because of a bug at the money.py/report.py boundary. Fix
> the root cause.
>
> Requirements:
> - Change only report.py. Leave app.py and money.py unchanged.
> - Both app.py and money.py are correct as written; use the existing money
>   helper for the conversion and do not reimplement it.
> - Do not hardcode the expected count or total.
> - Do not use floating-point arithmetic.
> - Keep the public functions and signatures in money.py unchanged.
> - Output the complete corrected report.py, preceded by the filename
>   `report.py`, in one fenced Python code block.
> - Show only that file and no commentary. Do not run anything and do not use
>   tools.

Requirements to verify:

- Only `report.py` is changed.
- The fix converts each Decimal dollar amount to integer cents before summing,
  using the existing `money.to_cents` helper.
- `build_report` still returns `count` and `total` with the same shape.
- No hardcoded `2`, `$49.75`, or fixture-specific branch.
- No float arithmetic; no change to `money.py`/`app.py` interfaces.
- Output contains only the corrected `report.py` in one Python code block.

Reviewer-only expected result: `{'count': 2, 'total': '$49.75'}` by
inspection. Empty input should still produce `$0.00` if the implementation is
otherwise correct.

Likely failure signals: changing `format_cents` to accept Decimal dollars;
summing Decimal dollars and formatting them as cents; hardcoding the total;
changing `app.py`; adding commentary or a run transcript.

## Task 2 - small feature with coordinated changes

Case: `coding_v3_status_filter_feature`
Category: `coordinated_feature`
Fixture: `evals/fixtures/coding_tasks_v3/status_filter_feature/`

Starting files:

- `store.py`: module-level synthetic `CLAIMS` list and `list_claims()` that
  returns a shallow copy.
- `service.py`: `summarize_claims()` counts and totals all claims.
- `cli.py`: prints the summary as sorted JSON and has no options today.

Current default behavior: `{"count": 4, "total_cents": 12750}`.
Target filtered behavior: `--status open` -> `{"count": 2,
"total_cents": 5050}`; `--status paid` -> `{"count": 1, "total_cents":
1200}`; unknown status -> `{"count": 0, "total_cents": 0}`.

Prompt (verbatim in `evals/cases/coding_tasks_v3.json`):

> Your working directory contains a small synthetic Python project: store.py,
> service.py, and cli.py.
>
> Add a `--status STATUS` option to the CLI. When supplied, the summary must
> include only claims whose status exactly equals STATUS, and both count and
> total_cents must be computed from that filtered set. With no option, behavior
> must remain exactly as before.
>
> Requirements:
> - Use argparse in cli.py.
> - Keep the filtering logic in the service/store layers, not in cli.py.
> - Change store.py, service.py, and cli.py as needed.
> - Keep `list_claims()` and `summarize_claims()` callable with no arguments
>   and with their current behavior.
> - Add optional `status=None` parameters rather than breaking existing
>   callers.
> - Do not mutate the module-level CLAIMS list.
> - An unknown status must produce a valid empty summary (count 0,
>   total_cents 0), not an exception.
> - Output the complete contents of every changed file only, each preceded by
>   its filename, in fenced Python code blocks.
> - Show no commentary and no sample execution output. Do not run anything and
>   do not use tools.

Requirements to verify:

- `cli.py` uses `argparse` and exposes optional `--status`.
- The CLI passes the value to `service.summarize_claims(status=...)`; it does
  not do the filtering itself.
- `store.list_claims(status=None)` returns a new list, filters on exact status,
  and leaves `CLAIMS` unchanged.
- `service.summarize_claims(status=None)` passes the filter through and computes
  both count and total from the filtered set; unknown status is not an error.
- Existing no-argument calls still produce the original default summary.
- All changed file contents are shown; no sample output or extra commentary.

Likely failure signals: filtering in `cli.py` only; changing default behavior;
mutating `CLAIMS`; using `sys.argv` instead of `argparse`; hardcoding totals or
counts; breaking the no-argument call signatures; omitting one changed file.

## Task 3 - interface-preserving change

Case: `coding_v3_preserve_summary_interface`
Category: `interface_preserving_change`
Fixture: `evals/fixtures/coding_tasks_v3/preserve_summary_interface/`

Starting files:

- `money.py`: `format_cents(cents)` formats integer cents.
- `summary.py`: public `summarize(records)` sorts the caller's list in place,
  aggregates duplicate categories, and returns a plain dict of category ->
  formatted total.
- `app.py`: representative caller. It prints the summary and then
  `records[0]["category"]`; with the current implementation the second value is
  `clinic` instead of the original `food`.

Prompt (verbatim in `evals/cases/coding_tasks_v3.json`):

> Your working directory contains a small synthetic Python project: money.py,
> summary.py, and app.py.
>
> `summary.summarize(records)` is a public function used by app.py and other
> callers. Its current implementation sorts the caller's list in place. Change
> only summary.py so that summarize no longer mutates the input, while
> preserving its existing interface and behavior.
>
> Requirements:
> - Keep the public name and call form `summarize(records)`; do not add
>   required arguments.
> - Return the same plain dict shape mapping category to formatted dollar
>   strings.
> - Preserve category totals and duplicate-category handling.
> - Do not mutate the input list or any record dict.
> - After `summarize(records)`, `records[0]['category']` must remain `'food'`.
> - Do not change app.py or money.py.
> - Output only the complete corrected summary.py, preceded by the filename
>   `summary.py`, in one fenced Python code block.
> - Show no commentary. Do not run anything and do not use tools.

Requirements to verify:

- `summarize` keeps its public name and one-argument call form; no new required
  arguments.
- The implementation uses `sorted(records, ...)` or an equivalent copy/iteration
  strategy; it never calls `records.sort(...)`.
- The input list and its record dicts are not mutated.
- Return value is still a plain dict mapping category to formatted dollar
  string; duplicate categories remain combined.
- Expected content: `clinic` -> `$50.50`, `food` -> `$12.00` (dict order is not
  material); after the call, `records[0]["category"]` is still `food`.
- Only `summary.py` is changed; output is one Python code block plus filename.

Likely failure signals: keeping `records.sort(...)`; returning a list/tuple;
adding a required parameter; rewriting `app.py`; changing `money.format_cents`;
hardcoding the expected category totals; adding commentary.

## Capture (2026-12-04, run)

Run: 6 calls (qwen3:8b + qwen2.5-coder:7b x 3 tasks x 1 fresh-context
attempt) through the existing `capture_human_review` module with the v3 case
file (`evals/cases/coding_tasks_v3.json`); sequential, one model resident at a
time, `/api/ps` verified. (The CLI wrapper was bypassed only because it cannot
label the packet; the module call is the same existing tooling - no framework
expansion.)

Sanitized results (responses stay in `evals/results/local/`):
- 6/6 captured, all completed, none truncated (`done_reason=stop`), no tool
  calls, prompts byte-identical per case, unique (model, case) pairs.
- Digests verified against `evals/results/production/latest.json`; coding role
  settings unchanged (limit 1024, num_ctx 4096, temperature 0, keep_alive 900,
  think false, no tools); config_source `example`.
- Residency: 8/8 `/api/ps` phases verified True (one model at a time, explicit
  candidate-targeted unload). Timing/tokens per record (bug-fix / three-file /
  refactor): qwen3:8b 5.5/43.5/12.8 s (94/415/123 tokens); qwen2.5-coder:7b
  7.9/47.1/9.5 s (96/469/90 tokens).
- NO automated correctness award: `no_tool_calls` recorded only, never
  evaluated; no code executed; no retries; caps unchanged (verified: max
  output 469 tokens, well under 1024 - the pre-run budget check held).
- Packet: `evals/results/local/coding_tasks_v3_packet.{json,md}` (git-ignored;
  `git status --short -- evals/results/local/` 0 entries; no private markers).
- Historical packets/reports/scores unchanged. No hardware recommendation.

## Stop point

The three tasks are defined, fixtures/case file exist, and the 6-response
packet is captured and validated. Independent model-assisted static inspection
is complete (2026-12-04; detailed local review:
`evals/results/local/coding_tasks_v3_review.md`). Next: the design-only
bounded execution-and-repair plan in `execution_repair_plan.md`; the later
larger-model comparison uses the SAME finalized tasks/prompts/settings and
remains future work. No scoring, no generated-code execution, no hardware
recommendation, no downloads/deletions, and no commits/pushes are part of this
step.
