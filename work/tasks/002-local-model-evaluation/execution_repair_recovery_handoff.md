# Execution-repair recovery handoff (2026-12-05)

Status: the already-authorized bounded execution-and-repair experiment is
complete and closed by a separate read-only review. One repair inference was
used. No new model, broader executor, commit, or push was added. Closure:
`execution_repair_closure.md`; proposed next experiment:
`execution_repair_second_experiment.md`.

## Recovery inventory before work

- `work/local/execution-repair/2026-12-04-cross-module/controller/saved/raw_response.txt`
  was present and byte-identical to the saved packet response (SHA256
  `cf6657c5c8430a31c6b9724af26480d414fea9f4682db80157c73abd4f9171f6`).
- `baseline/` was a byte-for-byte fixture copy. `reference/` and `wrong_*`
  were placeholder copies of the still-buggy fixture `report.py`, not the
  intended known-good/incorrect solutions.
- `checks/` and `workspace/` were empty. No extraction output, manifest,
  report, diagnostics, or repair artifact existed.
- Therefore extraction, sandbox/check validation, baseline execution, and
  repair inference had not occurred in a recoverable form. Existing files
  were preserved; v1 extraction files were copied to `revisions/`.

## Completed steps

1. Preserved the frozen v1 rule and extractor in
   `controller/revisions/extraction_rule.v1.md` and
   `controller/revisions/extract_report.v1.py`. Current v2 keeps the same
   semantics and adds output overwrite protection.
2. Verified the extractor against 13 synthetic/edge tests: exact saved
   response, no semantic repair, v1/v2 equivalence, filename markers, missing
   marker/fence, wrong opener, extra content, multiple blocks, nested fence,
   empty response, overwrite refusal, and distinct output/meta paths.
3. Extracted the saved response without adding code:
   `controller/extracted/report.py`. It still imports only `format_cents` and
   still calls `to_cents`, so the missing import is retained.
4. Built the controller manifest and fixture hash baseline. Only `report.py`
   is model-owned; `money.py` and `app.py` hashes are fixed.
5. Ran a Docker smoke test (`python:3.12-slim`, no network, read-only
   workspace/checks, /tmp writable, no Ollama env, resource limits): all 7
   checks passed.
6. Validated the checks against three baselines. Reference: all 15 checks
   passed. Hardcoded wrong solution: sample passed, empty-input checks failed
   as intended. Saved runtime failure: `NameError: name 'to_cents' is not
   defined`; the expected failure set was reproduced.
7. Applied the saved response to the disposable workspace and ran the checks:
   first-attempt success was `false`; 5 checks failed with the NameError.
   Apply + checks took `0.8343676620279439` s (no inference).
8. Ran exactly one repair inference with the real
   `LocalSpecialistResponder` (coding role, qwen2.5-coder:7b, limit 1024,
   num_ctx 4096, temperature 0, keep_alive 900 in memory, think false, no
   tools). It completed (`done_reason=stop`, not truncated) in `30.4388` s.
9. Extracted the repair response with the same fail-closed rule and applied
   only `report.py`. All 15 checks passed. The repaired file is byte-identical
   to the hand-authored reference (`e28bc1d69c35475a9f5f9826cb344ab99ac70539f346f8883d42e0a50b7262dd`).

## Exact validation outcomes

- Extractor tests: `13 passed`.
- Sandbox smoke: `passed=true`, 7/7 checks.
- Reference known-good: `passed=true`, 15/15 checks.
- Wrong hardcoded: `passed=false`; sample passes, empty-input checks fail.
- Saved runtime failure: `passed=false`; functional/interface/regression
  sample checks fail with `NameError: name 'to_cents' is not defined`.
- First attempt: `first_attempt_success=false`; failed checks were
  `functional.sample_app_output`, `interface.total_cents_sample`,
  `interface.build_report_sample`, `interface.build_report_keys`,
  `regression.sample_output_unchanged`.
- Repair: `repair_attempted=true`, `repair_success=true`; 0 failed checks.
- Instruction compliance: both responses changed only `report.py`, contained
  the complete file, had no commentary/sample output/run claims; both put the
  filename inside the fence rather than before it (format defect).
- Repo checks: `.venv/bin/python -m pytest -q tests` -> **141 passed, 1 failed**
  (only the known pre-existing
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`);
  `scripts/workflow.py validate` -> valid; `git diff --check` clean; HEAD
  unchanged at `20d10bc96bfb0475e3131aa7b263f2b158a03491`; no commits/pushes.

## Repair-inference usage

- Limit across sessions: **1**. Used: **1**. Prior repair inferences observed:
  **0**. Status before the call: **certain** because no repair artifact,
  request, response, checks, extraction output, or workspace existed.
- The inference was run once; no retry or second repair was made.

## Artifacts

Controller root:
`work/local/execution-repair/2026-12-04-cross-module/controller/`

Key files:

- `report.json` - bounded experiment report and exact outcomes
- `manifest.json` - fixture, baseline, candidate, and validation hashes
- `extracted/report.py`, `extracted/extraction_meta.json` - first response
- `diagnostics/first_attempt_saved.json` - actual first-attempt diagnostics
- `repair/request.txt`, `repair/raw_response.txt`, `repair/inference.json`
- `repair/extracted_report.py`, `repair/extraction_meta.json`, `repair/apply.json`
- `diagnostics/repair_attempt.json` - post-repair check result
- `first_attempt_workspace/` - preserved pre-repair workspace copy
- `workspace/` - workspace after the repair was applied
- `revisions/` - preserved v1 extraction rule and extractor
- `tests/test_extract_report.py` - extractor edge-case tests

## Remaining work

- Owner review of the bounded result; no hardware conclusion is drawn.
- Keep the separate qwen3:8b task-2 `store.list_claims(status=None)`
  contract failure separate from this task-1 runtime result.
- No further inference, model, broader executor, commit, or push is part of
  this step.
