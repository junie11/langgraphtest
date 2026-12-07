# Task-1 execution-repair closure review (2026-12-05)

Status: **closed**. This review used saved artifacts only; no model inference,
download, executor expansion, commit, or push was performed.

## Verification method

- Read-only verifier: `work/local/execution-repair/2026-12-04-cross-module/controller/verify_closure.py`
- Machine-readable result:
  `work/local/execution-repair/2026-12-04-cross-module/controller/closure_verification.json`
- Result: **33/33 closure checks passed**.

## Artifact verification

- **Response identity:** `saved/raw_response.txt` is byte-identical to the
  `qwen2.5-coder:7b` / `coding_v3_cross_module_bug` packet response
  (`cf6657c5c8430a31c6b9724af26480d414fea9f4682db80157c73abd4f9171f6`).
  The model digest matches the packet (`dae161e2...`).
- **Extraction provenance:** v1 and v2 extraction produce the same code; the
  saved extraction matches `extracted/report.py`, its input/output hashes
  match `extracted/extraction_meta.json`, and
  `semantic_repair_applied=false`. The extracted baseline still imports only
  `format_cents` and still calls `to_cents`, so the missing import is retained.
- **Single repair call:** there is exactly one `repair/inference.json`, one
  `repair/raw_response.txt`, and an `attempt_started.json` recorded before the
  inference. Request hash, request size, response hash, extraction input hash,
  and applied candidate hash all match the saved records.
- **Execution results:** the first attempt failed with
  `NameError: name 'to_cents' is not defined`; the recorded failed-check list
  matches `report.json`. The repair attempt passed all 15 checks. The repaired
  file is byte-identical to the known-good reference
  (`e28bc1d69c35475a9f5f9826cb344ab99ac70539f346f8883d42e0a50b7262dd`).
- **Output-format defects:** both the saved first response and the repair
  response put `report.py` inside the outer fence and then open a nested
  `python` fence. Both have no commentary or sample output. Formatting is
  recorded separately from functional success.

## Repair-input leakage check

The repair input (`repair/request.txt`) contained:

- the unchanged original task prompt and synthetic project context;
- the unchanged saved first response;
- the actual first-attempt check names and traceback.

It did **not** contain the reference solution text or the reference-specific
import `from money import format_cents, to_cents`, and did not contain hidden
test source (`run_checks.py`, check module source, `subprocess` code, or test
helpers).

One nuance is recorded explicitly: the task's own stated sample output
`{'count': 2, 'total': '$49.75'}` appears three times - once in the original
task prompt and twice as `expected stdout` in the diagnostics. No other
expected values were present (`$0.00` and `4975` occur zero times). Thus there
was no reference-solution leak and no hidden-test-source leak; the only
expected output present was the task prompt's own visible target, duplicated
in the diagnostics.

## Narrow conclusion

One selected failure in the saved qwen2.5-coder:7b task-1 response was repaired
successfully after execution feedback: the first attempt failed with the
retained missing `to_cents` import, and the single repair attempt passed the
independent checks.

This is evidence for **this task and this one repair only**. It does not
estimate general repair reliability, compare models, or justify a hardware
purchase.

## Closure evidence

- `controller/report.json`
- `controller/closure_verification.json`
- `controller/diagnostics/first_attempt_saved.json`
- `controller/diagnostics/repair_attempt.json`
- `controller/repair/inference.json`, `request.txt`, `raw_response.txt`
- `controller/extracted/` and `controller/repair/extracted_report.py`
- `work/tasks/002-local-model-evaluation/execution_repair_recovery_handoff.md`

## Next step

A second bounded experiment is proposed, not implemented, in
`work/tasks/002-local-model-evaluation/execution_repair_second_experiment.md`.
