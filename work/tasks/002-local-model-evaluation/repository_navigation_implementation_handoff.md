# Repository navigation v1 deterministic implementation handoff

The Task Tracker benchmark is newly proposed v1 material with its own frozen
contract, not a reconstruction. The implementation uses the shared 22,830
context cap and refuses a changed cap or implementation output reservation.
No production routing or role configuration was edited. No inference was
authorized or run.

## Implementation and scope

- `local_assistant/evaluation/repository_navigation/controller.py` verifies the
  frozen contract and fixture hashes, exposes an in-memory fixture-only action
  interface, assembles deterministic prompts, applies preflight, and drives the
  two-model scripted matrix. Final assembly uses the accepted implementation-mode
  responder with an in-memory recorder. There is no live generation backend.
- `submission.py` extracts complete returned files, records formatting separately,
  and applies byte-preserved contents to a fresh workspace.
- `grader.py` checks fixed inventory and invocation identity, computes judgments on
  the host, and keeps incomplete generation ungraded. `observe.py` is the only
  probe mounted into the pinned container. The disposable workspace and probe
  are read-only, networking is disabled, and references and expected outcomes
  stay outside both mounts. Observations and probe source remain candidate-readable
  in this cooperative setup. The evaluator bounds process output and time and
  separates a timeout after probe startup from failure to start the environment.
- `tests/evaluation/test_repository_navigation.py` reproduces the four frozen
  prompt hashes, validates the exact sixteen-navigation plus four-implementation
  scripted matrix, and exercises isolation, malformed calls, state boundaries,
  partial responses, incomplete evidence, and targeted grading variants.

Navigation preflight rejection is recorded as `context_limit` with a blocked
preflight record and consumes no attempted decision. The already frozen rule
allows B to use the complete files it successfully read if its independent
final preflight passes. Final preflight rejection is `blocked` and ungraded.
A required runtime preflight failure blocks the experiment before scored calls.
No context cap, conditions, budgets, or identities are changed to force a pass.

## Mandatory checks before any inference approval

| Check | Non-generating verification | What would require execution |
|---|---|---|
| Template and token overhead | Recover each pinned model's exact installed chat template and tokenizer metadata from authorized local artifacts or a read-only metadata inspection. Pin the runtime/template versions. Render the frozen initial, eighth-decision, A, and maximum B vectors with the exact renderer. Verify roles, control tokens, generation suffix, thinking off, absent tool schemas, and the per-message/fixed allowance. Use the matching offline tokenizer to count rendered inputs and confirm available output reserve. | `prompt_eval_count`, runtime fallback/truncation behavior, and observed generated token counts can be checked only when a scored request is processed. Offline evidence must suffice for preflight. |
| Effective context | Capture the outgoing request with a fake transport, without calling a model. Assert selected digest, effective `num_ctx=22830`, output caps 128/1024, temperature 0, thinking off, and no tool definitions. Inspect runtime settings for overrides or clamping. | A recording client proves request construction. Actual runner allocation is confirmed from approved runtime telemetry or server logs when a model is loaded. No extra control generation is allowed. |
| Memory | Record host RAM and GPU free VRAM without loading a model. Estimate each model separately from exact weight size, KV cache dimensions and dtype at 22,830 tokens, and version-specific graph/activation/batch overhead. Include a documented margin and verify the intended single-model placement does not silently use a different execution regime. | Actual peak VRAM/RAM, offload, and residency require a loaded runner. Observe those on the authorized scored calls only. An optional load-only measurement would require separate permission and is outside this experiment budget. |

Stub and saved metadata evidence do not prove runtime memory feasibility.
If the offline renderer, effective context, or memory evidence is missing or
fails, record preflight as blocked. A failing check during a scored attempt
is recorded as an incomplete experiment with no replacement call.

## Later scored experiment

`qwen3:8b` and `qwen2.5-coder:7b` each have one curated A arm and one
model-selected B arm. Each B arm has eight navigation decisions maximum at 128
output tokens. A complete scored experiment has exactly four fresh
implementation calls at 1,024 output tokens, and no more than sixteen
navigation calls. The full twenty-call matrix was exercised with scripts.
No retries, repairs, fallback, warm-up calls, or additional generation probes.
Task 2's original repair remains unsuccessful. Its 13 blocked checks remain
unverified.

## Recorded validation

- `.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation.py -k 'not pinned_evaluator'` returned 0 with **33 passed**.
- `env TASK_TRACKER_DOCKER=1 .venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation.py -k pinned_evaluator` returned 0 with **13 passed** using the verified local image ID `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`. The validation includes reference, a different valid sorting implementation, targeted negatives, recoverable formatting, and a real candidate timeout.
- `.venv/bin/python -m pytest -q tests --tb=short` with mocked loopback sockets available produced **180 passed, 13 opt-in Docker skips, and one pre-existing receipt collision failure** in `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`. The first sandboxed broad run could not open those mocked loopback sockets; the rerun supersedes those infrastructure errors.
- Repository-wide collection still stops at the historical duplicate `smoke_test.py` basename in the task-1 and task-2 experiment directories. Both directories were preserved.
- Workflow validation and `git diff --check` passed.

Freeze SHA-256 is `6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a`.
The historical task-2 v4 report and final manifest rehashed to
`4cf8f9bccae79781207f326d816d27cf4ce0364b225d061f6ffddb47bf30287e` and
`147ee9341d0d807c28b1092c1777b25f590a78eae204ca7c1ee4a3c4027da28d`.
No historical outputs, reference or fixture bytes, or benchmark settings changed.
