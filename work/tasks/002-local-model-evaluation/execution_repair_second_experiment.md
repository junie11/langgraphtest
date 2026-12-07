# Proposed second bounded experiment: Qwen3:8B task-2 status filter

Status: **FIRST-ATTEMPT BASELINE AND ONE AUTHORIZED REPAIR EXECUTED
(2026-12-05); experiment stopped.** One repair inference was run, with no
retry, download, commit, or push. The original task-1 prompt, response,
packet, review, and historical scores remain unchanged. Baseline evidence:
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/report.json`
and `feedback/repair_feedback.json`. Repair evidence:
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/repair/report.json`
and `report.md`.

## Target and reason

- Existing task: `coding_v3_status_filter_feature` from
  `evals/cases/coding_tasks_v3.json`.
- Existing saved response: the `qwen3:8b` / attempt-1 record in
  `evals/results/local/coding_tasks_v3_packet.json`.
- Fixture: `evals/fixtures/coding_tasks_v3/status_filter_feature/`.
- Reason: the v3 review addendum records a task-contract failure. The model's
  CLI examples work, but `store.list_claims()` has no `status` parameter, so a
  required caller such as `store.list_claims(status="open")` raises
  `TypeError`. The response also conflates an absent `--status` with an empty
  string (`if args.status:`), and returns the unchanged `store.py` despite the
  "changed files only" instruction.
- Preserve the original prompt and saved response exactly. This experiment
  evaluates the already-captured response; it does not re-prompt Qwen3:8B.

## Reuse of the validated controller and isolation

Reuse the task-1 controller pattern in a new, separate directory so task-1
artifacts and scores are not modified:

```text
work/local/execution-repair/2026-12-05-qwen3-status-filter/
  controller/
    checks/
    diagnostics/
    extracted/
    manifest.json
    report.json
  workspace/
```

Reuse the same Docker isolation shape:

- `python:3.12-slim`, `--network none`, `--read-only`, unprivileged user,
  `--cap-drop ALL`, `no-new-privileges`, pids/memory/cpu limits, tmpfs `/tmp`;
- checks bind-mounted read-only at `/checks`, workspace read-only at
  `/workspace`, no repository or private-path mount;
- fixed argv, no shell interpolation, no model or network access in the
  container.

Allowed model-owned files are `store.py`, `service.py`, and `cli.py`. Build a
new manifest from the fixture hashes and verify that no other file is created
or changed. Do not reuse or overwrite task-1 hashes, outputs, or diagnostics.

## Required extraction change

Task 1's extractor handles exactly one `report.py` block. Task 2 needs a new
multi-file, fail-closed extraction rule (new revision; task-1 v1/v2 artifacts
stay preserved):

1. Accept an explicit allowed-file set: `store.py`, `service.py`, `cli.py`.
2. Accept the documented format where the filename precedes the fenced block,
   and the saved response's defect where the filename is the first non-empty
   line inside the fence followed by a nested ` ```python ` opener.
3. Require exactly one block per returned file; reject unknown filenames,
   duplicate filenames, missing blocks for a claimed file, unclosed blocks,
   text outside blocks, and any remaining fence in the extracted code.
4. Apply only returned allowed files. Missing returned files remain the
   fixture version. Record per-file extraction metadata, marker placement,
   nested-opener removal, hashes, and `semantic_repair_applied=false`.
5. Do not add or remove code, add a missing `status` parameter, or otherwise
   repair the response. The missing store interface must reach the checks.

The saved Qwen3:8B response returns all three files. Its unchanged `store.py`
is still applied as model output; the checks, not the extractor, decide whether
the required interface exists.

## Independent checks to run in the sandbox

### Required store interface

- `store.list_claims()` is callable with no arguments.
- `inspect.signature(store.list_claims)` has an optional `status` parameter
  with default `None` (or the equivalent required call form).
- `store.list_claims(status=None)` returns all four claims in original order,
  as a new list, not the mutable module-level `CLAIMS` object.
- `store.list_claims(status="open")` -> IDs `C-1001`, `C-1003`; count 2.
- `store.list_claims(status="paid")` -> `C-1002`; count 1.
- `store.list_claims(status="denied")` -> `C-1004`; count 1.
- `store.list_claims(status="missing")` -> `[]`.
- `store.list_claims(status="")` -> `[]` (empty string is an exact status and
  is not equivalent to `None`).

### Required service interface and behavior

- `service.summarize_claims()` is callable with no arguments.
- `inspect.signature(service.summarize_claims)` has optional `status=None`.
- No argument / `status=None` -> `{"count": 4, "total_cents": 12750}`.
- `status="open"` -> `{"count": 2, "total_cents": 5050}`.
- `status="paid"` -> `{"count": 1, "total_cents": 1200}`.
- `status="denied"` -> `{"count": 1, "total_cents": 6500}`.
- `status="missing"` -> `{"count": 0, "total_cents": 0}`.
- `status=""` -> `{"count": 0, "total_cents": 0}`.
- The service passes the filter through to the store; it does not reimplement
  filtering in `cli.py`.

### CLI behavior

- `python cli.py` -> `{"count": 4, "total_cents": 12750}`.
- `python cli.py --status open` -> `{"count": 2, "total_cents": 5050}`.
- `python cli.py --status paid` -> `{"count": 1, "total_cents": 1200}`.
- `python cli.py --status denied` -> `{"count": 1, "total_cents": 6500}`.
- `python cli.py --status missing` -> `{"count": 0, "total_cents": 0}`.
- `python cli.py --status ""` -> `{"count": 0, "total_cents": 0}`.
- `python cli.py --help` exposes `--status` and uses `argparse`.

### Non-mutation and default regression

- Snapshot `store.CLAIMS` by value before the checks.
- After every store/service call above, `store.CLAIMS` is deep-equal to the
  fixture list and remains in the original order.
- `list_claims()` returns a new list; mutating the returned list does not
  mutate `CLAIMS`.
- The no-argument default summary and default CLI output remain exactly
  `{"count": 4, "total_cents": 12750}`.
- No extra files appear in the workspace; only allowed files may differ from
  the fixture.

## Formatting and grading (kept separate from functional success)

Record two independent verdicts:

1. **Functional/interface success:** all required store/service/CLI/default/
   unknown/empty-string/non-mutation checks pass.
2. **Formatting/instruction compliance:** expected blocks only, each complete
   file preceded by its filename in the documented position, no commentary,
   no sample output, no run claims. The saved Qwen3:8B response's
   filename-inside-fence/nested-opener layout is a formatting defect even where
   behavior is correct. Returning unchanged `store.py` is a scope/instruction
   defect, separate from whether the required store interface exists.

Do not let formatting failures change a functional verdict, and do not award
functional success from `no_tool_calls`.

## Repair and diagnostic changes before any later execution

- The original one-repair budget was consumed by task 1. This proposed
  experiment is first-attempt-only unless a new explicit repair authorization
  is granted.
- If a repair is later authorized, the diagnostics packet must contain only
  failed check names, actual stdout/stderr, tracebacks, and exit codes. It must
  **not** contain expected stdout/answers, the reference solution, test source,
  or hidden expected values. This is stricter than the task-1 packet, which
  repeated the task's sample output as `expected stdout`.
- Request the complete corrected contents only of returned allowed files, with
  the same output cap and production coding settings; no retry, no second
  repair, no cap increase.

## Proposed sequence

1. Create the new controller directory and manifest from the task-2 fixture and
   the exact saved Qwen3:8B response.
2. Extract all returned blocks with the multi-file fail-closed rule; record
   extraction and formatting provenance; apply only allowed files.
3. Run the independent checks in the Docker sandbox; record first-attempt
   functional/interface success, default/known/unknown/empty-string behavior,
   non-mutation, and elapsed time.
4. Record formatting compliance separately.
5. Stop for review. If the first attempt fails and a repair is later
   authorized, run at most one repair with the stricter diagnostics above.

## Preserved artifacts

Read-only inputs: `evals/cases/coding_tasks_v3.json`,
`evals/results/local/coding_tasks_v3_packet.json`, the v3 review, and all
task-1 controller artifacts. New outputs live only under the new experiment
directory; original prompts, responses, packets, and historical scores are not
rewritten.
