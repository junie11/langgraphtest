# Task-2 grader revision v2 and recovery handoff (2026-12-05)

Status: **COMPLETE; no model inference.** Historical v1 grader, candidates,
diagnostics, and reports are preserved unchanged. Navigation implementation
remains deferred.

## Recovery context

The independent task-2 grader review returned "Correct before relying on
results" with seven confirmed defects. The review was read-only, so no grader
corrections existed when the prior session reached its compaction limit. The
task-2 repair inference had already completed; this revision did not rerun it
or call any model.

## Exact grader revision

- Name: `task2-2026-12-05-grader-v2`
- Path:
  `work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/revisions/grader_v2/`
- Full file hashes and review-finding mapping:
  `controller/revisions/grader_v2/report_v2.json`
- Human summary:
  `controller/revisions/grader_v2/report_v2.md`
- Historical v1 remains at `controller/checks/`, `controller/run_checks.py`,
  and `controller/diagnostics/`.

## Corrections applied

1. Fresh result files per group, group exit/timeout checks, exact expected
   check inventory, and a separate `infrastructure_ok` before any pass.
2. `build_feedback_v2.py` emits only controller-authored diagnoses and check
   names. Candidate text, expected values, tracebacks, and hidden test source
   are excluded. The candidate can still read the mounted grader code; that
   remaining isolation limitation is recorded.
3. Added exact-match `OPEN` cases, exact default CLI stdout, perturbed
   in-memory data-dependence checks, full record comparisons, argparse source
   checks, and alias-compatible delegation.
4. Removed the positional-only store gate. The store export is wrapped before
   service import so aliased imports and keyword-only `status` work.
5. Snapshot `CLAIMS` before and after every call, add per-call store/service
   checks, and require two independent no-argument returns.
6. Separate grader assertion failures, candidate errors, blocked prerequisites,
   and could-not-run outcomes. Group stdout no longer carries the result
   protocol.
7. Added `format_check.py`, which requires changed-files-only in addition to
   filename/fence checks, and reports formatting separately from behavior.

## Validation results

All 13 validation variants passed their expected outcome
(`diagnostics/validation_summary_v2.json`):

- Known-good reference: **40/40 pass**.
- Valid alternative (aliased import, keyword-only `status`): **40/40 pass**.
- Deliberately wrong variants all fail for their intended reasons:
  missing store status, service truthiness, CLI truthiness, hardcoded summary,
  persistent mutation, case folding, complete lookup table, mutation between
  calls, manual parser, lossy records, and import crash.

Container: immutable image ID
`sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`,
network `none`, read-only workspace/grader mounts, unprivileged user.

## Baseline and repair regrading

No inference was performed; the saved extracted workspaces were regraded.

| Candidate | v1 counts | v2 counts | v2 passed |
|---|---|---|---|
| baseline | 18 pass, 4 fail, 9 error | 25 pass, 4 fail, 11 blocked, 0 error | false |
| repair | 18 pass, 4 fail, 9 error | 25 pass, 4 fail, 11 blocked, 0 error | false |

Both candidates retain the same four failed assertions:

- `store_interface_status_optional`
- `service_status_empty`
- `service_delegates_status_to_store`
- `cli_status_empty`

The v2 blocked checks are the store-filtering calls and the non-mutation checks
that depend on them. Non-mutation remains incompletely verified for this
candidate; the checks that ran observed no mutation. The repair changed only
`cli.py`, so it did not add the store interface, fix service truthiness, or fix
the empty-string service path.

v2 format verdict: **false**. The response uses filename-inside-fence placement
and returns an unchanged `store.py`; changed-files-only fails.
`all_requirements_satisfied_v2` is false. Historical v1 format evidence is
preserved separately.

Evidence:

- `controller/revisions/grader_v2/diagnostics/regrade_summary_v2.json`
- `controller/revisions/grader_v2/diagnostics/regrade_v2_baseline.json`
- `controller/revisions/grader_v2/diagnostics/regrade_v2_repair.json`
- `controller/revisions/grader_v2/diagnostics/format_v2.json`
- `controller/revisions/grader_v2/diagnostics/feedback_v2_baseline.json`
- `controller/revisions/grader_v2/diagnostics/feedback_v2_repair.json`

## Inference-budget status

- Task-2 repair attempts used: **1**; retries: **0**.
- Task-1 repair budget: **exhausted**.
- Further model inference authorized: **no**.
- Inference run during this revision: **none**.

## Preserved inputs

Candidate hashes were rechecked after regrading:

- Baseline: `cli.py` `9321c433...`, `service.py` `e306cd10...`, `store.py`
  `71620e07...`.
- Repair: `cli.py` `7d1803fe...`, `service.py` `e306cd10...`, `store.py`
  `71620e07...`.

Key v1 hashes match the review baseline, including `checks/*`, runners,
`report.json`, `feedback/repair_feedback.json`, and the saved candidate files.

## Remaining limitations

- One selected synthetic task and one saved repair response; no success-rate
  or general repair-reliability claim.
- The candidate container can still read the mounted v2 grader code. A fully
  hidden oracle across a process/filesystem boundary is not implemented.
- The v2 feedback is not used for inference; no further repair is authorized.
- Formatting is reported separately and still fails for this response.
- Docker identity is pinned by the recorded image ID.

## Next step

Review the v2 validation and regrade evidence. No further inference, download,
commit, or push is authorized by this handoff. Navigation implementation stays
deferred.
