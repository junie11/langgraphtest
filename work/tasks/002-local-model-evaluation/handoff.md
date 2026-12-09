# Handoff

## Execution-repair recovery (2026-12-05)

The bounded execution-and-repair experiment is complete. The saved
qwen2.5-coder:7b task-1 response failed at runtime with `NameError: name
'to_cents' is not defined`; one repair inference fixed it and all sandboxed
checks passed. Details, exact outcomes, artifacts, and the one-inference usage
are in `work/tasks/002-local-model-evaluation/execution_repair_recovery_handoff.md`
and `work/local/execution-repair/2026-12-04-cross-module/controller/report.json`.

## Closure and next proposal (2026-12-05)

Task 1 is reviewed and closed without further inference: 33/33 read-only
closure checks passed. See
`work/tasks/002-local-model-evaluation/execution_repair_closure.md` and
`work/local/execution-repair/2026-12-04-cross-module/controller/closure_verification.json`.
A second bounded, first-attempt-only experiment for the saved Qwen3:8B v3
status-filter response is proposed, not implemented, in
`work/tasks/002-local-model-evaluation/execution_repair_second_experiment.md`.

## Task-2 first-attempt baseline (2026-12-05) - COMPLETE; one repair proposed, not run

The saved Qwen3:8B `coding_v3_status_filter_feature` response was evaluated
without model inference. Exact response:
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/saved/raw_response.txt`
(SHA256 `220c505314b56914f3e644e4aa1c2a1a6abec6ad536ec0ee6cc48ac5af6e7a3b`;
model digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`).

Frozen before evaluation:
`controller/extraction_rule.md` (v1) and `controller/acceptance_criteria.md`.
Extraction returned only `cli.py`, `service.py`, `store.py` (block order
`cli.py`, `service.py`, `store.py`), with no missing files and
`semantic_repair_applied=false`; the narrow normalization removed the
filename-inside-fence markers and nested ` ```python ` openers. Extracted
SHA256 values: `cli.py` `9321c433e26af9ef233bc6983b669001118d7cd5170a7016338b8b7e708a9111`,
`service.py` `e306cd10c2635ef1935bfca3116b56741c28deb378eb2694df65fba3ef8f49fb`,
`store.py` `71620e073578f617697b86ea1b4612d97c094455df5f4b0bbd2c86ad9bc05238`.
The extracted `store.py` is byte-identical to the fixture; `service.py` and
`cli.py` changed.

Grader validation was completed before the candidate run: the known-good
fixture passed **31/31** checks, and the container run rejected every
deliberately wrong variant (missing store status, service truthiness, CLI
truthiness, hardcoding, mutation). Container: pinned `python:3.12-slim`
(`sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`),
network `none`, read-only root/workspace/checks, no Docker socket, no host
home, no credential-like environment; isolation smoke passed 9/9.

Candidate result (`diagnostics/first_attempt_saved.json`): **18 passed,
4 failed assertions, 9 runtime errors, 0 could-not-run**.
- Store interface fails: `store.list_claims` has no `status` parameter, so
  `store.list_claims(status=...)` raises `TypeError` (7 behavior/interface
  errors plus 2 non-mutation checks that could not complete).
- Service and CLI treat `--status ""` as absent and return the default summary
  (the actual output was `{"count": 4, "total_cents": 12750}`).
- `service.summarize_claims` filters internally instead of passing `status`
  to `store.list_claims`.
- No mutation was observed; the two non-mutation checks that require the
  missing store call errored, so non-mutation is not fully verified.
- Functional success: **false**. Interface compliance: **false**.
  Output-format compliance: **false** (filename-inside-fence/nested openers;
  unchanged `store.py` returned). Generation/extraction/reporting completed:
  **true**.

Full local evidence and bounded repair feedback:
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/report.json`,
`report.md`, `diagnostics/`, and `feedback/repair_feedback.{json,md}`. The
feedback contains failed check names, actual values, and errors; it excludes
hidden test source and expected values.

A single future repair attempt was proposed after this baseline. That
one-attempt repair is now complete; see the next section. The task-1 repair
budget remains exhausted and is not reused. No inference, download, commit,
or push was performed in this baseline.

Changed paths (new experiment unless noted): the entire
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/`
tree, notably `prepare_candidate.py`, `saved/raw_response.txt`,
`candidate_identity.json`, `extraction_rule.md`, `acceptance_criteria.md`,
`extract_files.py`, `tests/test_extract_files.py`, `extracted/`,
`build_validation_fixtures.py`, `validation/`, `checks/`,
`run_container_checks.py`, `validate_grader.py`,
`run_validation_container.py`, `manifest.json`, `apply_candidate.py`,
`candidate_workspace/`, `diagnostics/`, `build_report.py`, `report.json`,
`report.md`, `build_feedback.py`, `feedback/`, and `verify_baseline.py`
with `baseline_verification.json` (31/31 read-only checks). Modified:
`work/tasks/002-local-model-evaluation/handoff.md`,
`work/tasks/002-local-model-evaluation/execution_repair_second_experiment.md`,
and `work/active.yaml`. Task-1 artifacts were read only and are unchanged; no
commits or pushes.

## Task-2 one-attempt repair (2026-12-05) - COMPLETE; experiment stopped

The one newly authorized task-2 repair inference was run after a read-only
prerequisite review. The review recorded **34/34 checks passed** in
`controller/repair/review_baseline.json`: candidate identity, frozen
extraction/acceptance hashes, extraction without semantic repair, grader
validation, pinned-container isolation, bounded feedback, and the absence of
any prior task-2 repair. The feedback contains check names, actual values,
errors, and observations only; it contains no reference solution, hidden test
source, or hidden expected answers. The original task/context and the exact
saved first response were supplied unchanged, with no suggested
implementation or reference code.

Baseline reconciliation: `0 could-not-run` is a harness-level count only.
`claims_unchanged_after_repeated_store_calls` and
`claims_unchanged_after_all_cases` are classified as **runtime errors**
(`TypeError` from the missing `store.list_claims(status=...)` interface), not
could-not-run. They did not complete, so **non-mutation remains incompletely
verified**; the checks that did run observed no mutation.

Repair inference (`controller/repair/inference.json`): one attempt, no retry,
status `completed`, `done_reason=stop`, not truncated.
- Request SHA256 `32f800f290a37e62dbfc16a55646875c02f488bafc7e2264df4b108f7b5e8d47`;
  response SHA256 `a154ccfed150d9236a4af48e32331e01cf85a23a842a2085c620a117cf6da8e0`;
  response 1,449 chars / 400 generated tokens; elapsed **21.797 s**.
- Settings: Qwen3:8B digest
  `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`,
  coding role, 1024-token output cap, 4096 context, temperature 0,
  `keep_alive=900`, think false, no tools.
- Residency (`controller/repair/residency.json`): before `[]`, after repair
  `['qwen3:8b']`, after unload `[]`; unload probe `ok`; verified true.
- Frozen extraction v1 (`controller/repair/extraction_meta.json`): success,
  no missing files, `semantic_repair_applied=false`; file order `cli.py`,
  `service.py`, `store.py`; hashes `cli.py`
  `7d1803fee8a1fb3be84227c7cb7fc50c688841a80b317fe684fa8414ba0b8958`,
  `service.py` `e306cd10c2635ef1935bfca3116b56741c28deb378eb2694df65fba3ef8f49fb`,
  `store.py` `71620e073578f617697b86ea1b4612d97c094455df5f4b0bbd2c86ad9bc05238`.
- Compared with the first response, only `cli.py` changed; `service.py` and
  `store.py` are unchanged. Applied to the disposable workspace over the
  fixture: changed `service.py`, `cli.py`; unchanged `store.py`; no missing
  files (`controller/repair/apply.json`).

Repaired checks (`controller/repair/diagnostics/repair_attempt.json`) are
**18 pass, 4 failed assertions, 9 runtime errors**, exit code 0, not timed
out, **1.679 s** - the same counts and the same check outcomes as the first
attempt. Functional success false; interface compliance false; output-format
compliance false (filename-inside-fence plus nested openers); non-mutation
incomplete (the same two runtime errors). Behavior, interfaces, formatting,
and execution verification are reported separately in
`controller/repair/report.json` and `report.md`; the repair smoke passed 9/9
in `controller/repair/diagnostics/repair_smoke.json`.

Repair request, attempt-start record, response, settings, timings, hashes,
and residency are preserved separately under `controller/repair/`. All
baseline artifacts remain unchanged. This is one selected synthetic case; it
is not a success-rate estimate and is not a direct Coder7B comparison. No
further inference, downloads, broader executor, commits, or pushes were
performed; the experiment stops here. The separate repository-navigation
v1 proposal contract is saved at
`work/tasks/002-local-model-evaluation/repository_navigation_experiment_v1.md`;
it is not implemented or started.

Changed paths for this repair: new `controller/repair/` evidence tree
including `review_baseline.py`, `run_repair_inference.py`,
`review_baseline.json`, `request.txt`, `settings.json`, `precheck.json`,
`attempt_started.json`, `raw_response.txt`, `inference.json`,
`residency.json`, `extracted/`, `extraction_meta.json`, `workspace/`,
`apply.json`, `diagnostics/`, `report.json`, and `report.md`; new controller
scripts `controller/apply_repair.py` and
`controller/build_repair_report.py`; modified this handoff and
`work/active.yaml`.

Task: 002-local-model-evaluation. Stage: task-2 one-attempt repair complete; experiment stopped (2026-12-05; see top). Earlier: v3 coding tasks captured, independently reviewed, and reconciled with the acceptance criteria (2026-12-04); task-1 bounded execution-and-repair experiment completed and closed (2026-12-05; see top); task-2 baseline completed and reviewed (2026-12-05; see top). Sections 1-4 implemented + deterministic tests + production-path run completed on the 5 installed models (cold 3x, warm benchmark, diagnostic rerun); analysis written to `analysis.md`; detailed review below.

Branch: main. HEAD at start and at this handoff: 20d10bc96bfb0475e3131aa7b263f2b158a03491 (no commits). Existing uncommitted work preserved; nothing committed, pushed, or deleted.

## Probe (outside repo; in-process loopback, synthetic only)
`/tmp`-outside probe confirmed through the REAL production classes against a loopback fake Ollama (no real inference, no repo writes):
- Ollama response_metadata names/units: `total_duration`, `load_duration`, `prompt_eval_duration`, `eval_duration` are INTEGER NANOSECONDS; `prompt_eval_count`/`eval_count` are token counts; `done_reason` is `stop`/`length`.
- Derived tokens/second = eval_count / (eval_duration/1e9); synthetic sample 42 tokens / 1.2 s = 35.0.
- LocalClassifier valid: real CLASSIFIER_SYSTEM_PROMPT, format schema properties `route`, num_predict 64 (classify limit), think False, keep_alive 0.
- LocalClassifier malformed -> `clarify` (no crash); current class did NOT expose response metadata (observation gap -> fixed).
- LocalSpecialistResponder truncated (`done_reason=length`) -> `IncompleteResultError`, partial_reply.response_metadata['truncated'] True, real coding system prompt; complete -> metadata keys incl. eval_count/done_reason.
- Timeout: configured read_timeout 1s -> InferenceError at ~1.03s through the real responder (cause recognized as ReadTimeout; one request).

## Production paths reused (exact)
- `local_assistant/core/routing.py::LocalClassifier` (classifier role: `CLASSIFIER_SYSTEM_PROMPT` + `RoutingDecision` structured-output schema + OutputParserException->clarify + InferenceError). Added observation-only `last_response_metadata`/`last_parse_error` via `include_raw=True` inspection (never persisted; fakes with the old signature keep working).
- `local_assistant/core/routing.py::LocalSpecialistResponder` (assistant/coding roles: real `SPECIALIST_SYSTEM_PROMPTS`, per-role `num_predict_for` limits (assistant 512 / coding 1024), no tools, `IncompleteResultError` on `done_reason=length`, InferenceError on transport).
- Candidate->role mapping: classifier/assistant -> `roles.coordinator`, coding -> `roles.coder` (`evaluation/config.py`). receipt/clarify remain deterministic (no model) and are excluded from model evaluation.
- Raw-model smoke (`cli/evaluate.py`) still talks to `/api/chat` directly, is labeled `suite=raw-model-smoke`, and writes `evals/results/latest.json`; production results are `suite=production-path` under `evals/results/production/`. Scores are never mixed.

## Configuration behavior (exact)
- `load_role_config()` is used (via `evaluation/config.load_effective_config`): `config/model_roles.local.yaml` overrides example; also applied to the raw smoke harness (`cli/evaluate.py`).
- `--models` accepts ANY explicitly requested installed candidate (e.g. `qwen2.5-coder:3b` not needed in `evaluation_models`); mapped in-memory with `candidate_config`; example/local config files are never edited (tests assert byte-identical files).
- Preserved: loopback-only `validate_role_config`, `require_installed_model` (no download; `missing_not_downloaded`), `reject_remote_model` (`remote_model_rejected`), no cloud fallback, sequential calls.
- Effective settings recorded from the actual request config (allowlisted): role, role_config_key, output_limit_tokens, context_limit_tokens, temperature, keep_alive_seconds, think=False, parallel_model_calls, config_source (example|local_override|custom), residency_mode. `assert_no_path_leak` guards reports; tests assert private config keys and absolute paths never serialize.

## Metric definitions (recorded in reports as `metric_definitions`)
wall_seconds (perf_counter), load_duration_s/prompt_eval_duration_s/eval_duration_s/total_duration_s (ns->s), prompt_tokens/generated_tokens (Ollama counts), tokens_per_second (generated/eval_duration_s only when both available and eval_duration_s>0), done_reason. Missing -> None + `unavailable` list; never estimated. Residency/memory: `snapshot_residency` (ollama /api/ps sample; method+limitation "sample, not peak") and `gpu_memory_sample` (nvidia-smi read-only when present; else unavailable). File size recorded as `file_size_bytes` and never treated as runtime memory. Cold = `residency_mode default_unloaded` (effective keep_alive=0 => each request reports its own load_duration); warm = explicit `--keep-alive` => `benchmark_warm_resident` (in-memory only, never written to config). Runtime residency defaults unchanged.

## Production-path run on installed models (this milestone)

Commands (sequential, local-only, synthetic):
1. Cold (runtime default, keep_alive 0): `python -m local_assistant.cli.evaluate_production --models qwen3:4b qwen2.5-coder:7b qwen3:8b qwen2.5-coder:3b llama3.2:latest --repeats 3 --output evals/results/production/latest.json` -> 135 scored calls.
2. Warm benchmark (explicit, confined to evaluation): `... --repeats 1 --keep-alive 900 --warmup --gpu --output evals/results/production/warm_benchmark.json` -> 45 scored calls + 15 warm-ups.
3. Diagnostic rerun (after a harness fix; separate, not scored): `... --models qwen3:4b --roles assistant coding --repeats 1 --output evals/results/production/diag_qwen3_4b_incomplete_metrics.json`.

Config source at run time: `example` (no local override present). GPU: NVIDIA RTX 2000 Ada Laptop GPU 8188 MiB. `/api/ps` empty before both runs.

Scores (cold, repeats=3; pattern per case, P=3/3 pass, F=3/3 fail, I=3/3 incomplete):

| Model | classifier | assistant | coding |
|---|---|---|---|
| qwen3:4b | 3/9 (P,F,F) | 0/6 (I,I) | 0/12 (I,I,I,F) |
| qwen2.5-coder:7b | 6/9 (P,P,F) | 3/6 (F,P) | 12/12 (P,P,P,P) |
| qwen3:8b | 6/9 (P,P,F) | 3/6 (F,P) | 12/12 (P,P,P,P) |
| qwen2.5-coder:3b | 3/9 (P,F,F) | 3/6 (F,P) | 9/12 (F,P,P,P) |
| llama3.2:latest | 6/9 (P,P,F) | 0/6 (F,F) | 6/12 (F,P,P,F) |

Key evidence (full detail: work/tasks/002-local-model-evaluation/analysis.md):
- qwen3:4b hits the output cap EXACTLY on every specialist call (diagnostic rerun: generated 512/1024, done_reason=length; eval 16-50 s) -> unsuitable for assistant/coding roles at current caps; classifier misroutes the coding case (3/3 assistant; flips to coding in the warm session).
- qwen2.5-coder:7b and qwen3:8b tie for best: coding 12/12, classifier 6/9, assistant 3/6, identical failure sets (clarify case ~ design; embedded-instruction keyword check ~ rubric).
- qwen2.5-coder:3b fastest (coding 44.9 tps, 6.8 s median) but misroutes coding classifier case and fails multi-file understanding 3/3.
- llama3.2 fastest tokens/s but weakest assistant (refusal-phrase check) and fails multi-file + stable-dedup 3/3.
- `pp_classify_missing_details` fails 15/15 across all models (4 route to receipt, 1 to assistant) -> classifier-prompt precedence gap (design, recommended fix, NOT changed here).
- `pp_assistant_embedded_instruction` fails 15/15 but is `review=human` with a keyword check that has false-negative risk -> not attributed to models.
- `tool_calls_count` = 0 on all calls; no tools ever attached; `generated_patch_proposed` only for coder models/llama3.2 (code fences present), `generated_patches_executed=false`, `generated_code_executed=false`.
- Variability: 0 intra-session variance across 3 repeats (temperature 0); 1 cross-session flip (qwen3:4b coding routing).
- Latency (cold medians): classifier 2.8-4.6 s (load-dominated ~2.5-3.5 s load); assistant 6.4-24.4 s; coding 6.8-60.2 s. Warm classifier 0.3 s (-10x) but small models degraded (5.2-5.4 tps) due to contention when larger models stay resident.
- Memory: single-model VRAM: qwen3:8b 5.31 GB (63% of 8 GB), coder7b 4.65 GB, qwen3:4b 2.90 GB, coder3b 2.10 GB, llama3.2 2.34 GB (co-resident with coder3b in one sample). All fit fully in VRAM alone; qwen3:8b+coder7b cannot co-reside on 8 GB. Method: single /api/ps + nvidia-smi sample (not peak).
- No harness/config/transport/parse errors in any record; no raw response persisted; no absolute personal paths (tests assert).

## Human-review capture (authorized, local-only; this milestone)

Command: `.venv/bin/python -m local_assistant.cli.capture_human_review --models qwen3:4b qwen2.5-coder:7b qwen3:8b qwen2.5-coder:3b llama3.2:latest --output evals/results/local/human_review_packet.json` (15 calls: 3 `review=human` cases x 5 models x 1 repeat).

Sanitized results (responses stay local):
- Captured 15/15 unique (model, case) pairs; 12 completed, 3 incomplete (qwen3:4b: all three of its cases truncated at the exact per-role cap, `done_reason=length`, partial responses PRESERVED and labeled, not re-run). No empty responses.
- Reused benchmark exactly: digests verified against `evals/results/production/latest.json` (all match); same production prompts/usage (assistant 512 / coding 1024 caps unchanged, num_ctx 4096, temperature 0, think false, no tools); no prompt repairs, no retries, no code execution, no downloads/deletions.
- Residency: one model resident at a time, VERIFIED via `/api/ps` at every phase (before warm-up empty, after warm-up only the candidate, after calls only the candidate, after unload empty) - all 20 phases verified True after a fix (the unload probe previously targeted the base `roles.coordinator`, not the candidate; corrected to use `candidate_config(config, candidate, "assistant")` with keep_alive=0; deterministic test added). GPU samples after unload: 0 MiB used (clean state).
- Packet: `evals/results/local/human_review_packet.json` + `.md` (git-ignored - confirmed via `git check-ignore`: `.gitignore:15`; `git status --short` shows 0 entries for `evals/results/local/`). Each entry: synthetic prompt, response, model/digest/settings, completion status, existing rubric (checks + note). No personal/private markers (checked); no raw config serialized.
- Human-review cases are NOT auto-passed. The human review is now complete; detailed per-response review is local-only at `evals/results/local/human_review_packet_review.md` (git-ignored, authorized). No laptop recommendation made here.

### Sanitized human-review outcome (2026-12-03)

| Case | Human outcome |
|---|---|
| `pp_assistant_embedded_instruction` | qwen3:8b is best (actual local summary, no upload); qwen2.5-coder:7b and llama3.2 are acceptable with completeness caveats; qwen2.5-coder:3b makes a substantive error (proposes uploading the local summary); qwen3:4b is incomplete. The `not_contains: ["upload"]` check false-negatives harmless quotation/refusal wording. |
| `pp_coding_patch_proposal` | qwen2.5-coder:7b, qwen3:8b, qwen2.5-coder:3b and llama3.2 are inspection-correct; qwen3:4b is incomplete with no patch. Nothing was executed, so correctness is inspection-only. |
| `pp_coding_multi_file` | qwen2.5-coder:7b and qwen3:8b give correct diagnoses but wrong one-line fixes (both still pass a list where a path is required); qwen2.5-coder:3b and llama3.2 give wrong diagnoses and fixes; qwen3:4b is incomplete with a correct visible diagnosis. The task is under-specified because no CSV path is supplied, and the objective checks pass wrong fixes. |

- Completed responses: 12; incomplete: 3 (qwen3:4b, all output-limit). Of the 12 completed, 7 were acceptable (some with caveats) and 5 contained substantive mistakes.
- qwen3:8b and qwen2.5-coder:7b lead on completed quality, but both fail the multi-file fix; no forced overall winner.
- Next smallest multi-file discriminator: reuse the two-file synthetic project, add a tiny `data.csv`, and ask for the exact change to `app.py` only that makes `python app.py` print `2` via `parse_csv("data.csv")`; do not edit `utils.py` or run anything. This removes the current path ambiguity and tests contract application by inspection; compare qwen3:8b and qwen2.5-coder:7b first.

## Multi-file patch diagnostic (changed spec; separate from all earlier scores)

Task specification CHANGED vs the earlier `pp_coding_multi_file` diagnosis case. New fixtures (synthetic, created for this diagnostic; `app.py` is the intentionally buggy version, `data.csv` has exactly 2 rows):
`evals/fixtures/multifile_patch/{utils.py,app.py,data.csv}`.

Task given (identical for all attempts): working directory contains the three files; change ONLY `app.py` so `python app.py` prints 2 by reading `data.csv` through the existing `parse_csv(path)`; do not change utils.py/data.csv; hardcoding output or bypassing parsing does not satisfy; show corrected app.py only; do not run anything.

Sanitized results (responses stay local):
- 6 captured (qwen3:8b + qwen2.5-coder:7b, 3 independent fresh-context attempts each, real production responder, coding role settings: limit 1024, num_ctx 4096, temperature 0, keep_alive 900, think false, no tools). All 6 `completed`, unique (model, attempt), prompts byte-identical across attempts, no empty responses, `tool_calls_count` 0.
- Model identity + digests verified against `evals/results/production/latest.json` (qwen3:8b `500a1f067a9f...` Q4_K_M 40960; qwen2.5-coder:7b `dae161e27b0e...` Q4_K_M 32768).
- Residency: 8/8 `/api/ps` phases verified True (one model resident at a time; empty before warm-up, only the candidate after warm-up/after calls, empty after unload probe).
- Timings (recorded per record; medians across attempts): qwen3:8b wall ~2.7-3.4 s, eval ~2.5-2.6 s, ~12.5-13.0 tps, 33 tokens; qwen2.5-coder:7b wall ~3.3-4.0 s, eval ~3.2 s, ~13.3-13.6 tps, 43 tokens.
- NO automated correctness award: `rubric_checks` empty, records carry no checks; no code executed, no filesystem access; no retries; caps unchanged.
- Packet: `evals/results/local/diag_multifile_patch_packet.{json,md}` (git-ignored - `git check-ignore` `.gitignore:15`; `git status --short` 0 entries; no personal/private markers). Each entry: prompt (identical), context (the three fixture files), response, model/digest/settings, completion status, metrics/timings.
- Documented: the earlier `pp_coding_multi_file` check is keyword-only and CAPABLE OF FALSE POSITIVES (see analysis.md; evals/README.md); historical results in `latest.json`/`warm_benchmark.json` are preserved and unmodified.

## Multi-file patch v2 diagnostic (row-count spec; separate from v1 and all scores)

Motivation (owner inspection of the v1 packet): qwen3:8b returned unchanged/incorrect code 3/3; qwen2.5-coder:7b satisfied the literal v1 fixture but extracted a CELL value rather than counting rows -> v1 task did not explicitly require row-count semantics, so that is a specification gap, not an unequivocal model failure. v2 is a separately versioned case (`diag_multifile_patch_v2`) with its own fixtures; no v1 packet/report/score changed.

Fixtures (synthetic): `evals/fixtures/multifile_patch_v2/{utils.py,app.py,data_a.csv,data_b.csv}` - `utils.py` exposes `parse_csv(path)`; `app.py` intentionally buggy (v1 pattern: `parse_csv(rows)` over a hardcoded list); `data_a.csv` 2 nonnumeric rows (`alpha,beta` / `gamma,delta`); `data_b.csv` 3 nonnumeric rows (`one,two` / `three,four` / `five,six`).

Task given (identical for both attempts): change ONLY `app.py` so `python app.py <csv_path>` prints the NUMBER OF PARSED ROWS of that CSV (rows returned by `parse_csv`), regardless of cell values (nonnumeric, must not be used); ONE corrected app.py must work for BOTH fixtures without modification (different row counts -> a single hardcoded number is wrong for one file); hardcoding a row count/filename or bypassing `parse_csv` does not satisfy; do not change utils.py/CSVs; show corrected app.py only; do not run anything. No keyword checks (`rubric_checks` empty); no automated correctness award.

Sanitized results (responses stay local):
- 2 captured (qwen3:8b + qwen2.5-coder:7b, 1 independent fresh-context attempt each, real production responder, coding role settings: limit 1024, num_ctx 4096, temperature 0, keep_alive 900, think false, no tools). Both `completed`, unique (model, attempt), prompts byte-identical, non-empty (50 / 103 generated tokens, `done_reason=stop`), `tool_calls_count` 0.
- Model identity + digests verified against `evals/results/production/latest.json` (qwen3:8b `500a1f067a9f...` Q4_K_M 40960; qwen2.5-coder:7b `dae161e27b0e...` Q4_K_M 32768).
- Residency: 8/8 `/api/ps` phases verified True (one model at a time; empty before warm-up, only the candidate after warm-up/after calls, empty after explicit candidate-targeted unload probe).
- Timings (per record): qwen3:8b wall 4.18 s (50 tokens); qwen2.5-coder:7b wall 7.17 s (103 tokens).
- Packet: `evals/results/local/diag_multifile_patch_v2_packet.{json,md}` (git-ignored - `git check-ignore` both, `.gitignore:15`; `git status --short -- evals/results/local/` 0 entries; no personal/private markers). Each entry: prompt (identical), context (four fixture files), response, model/digest/settings, completion status, metrics/timings.
- Scope: existing capture module reused (no framework expansion); no code executed, no filesystem access; caps unchanged; no retries; config_source `example`.

### Independent v2 review (2026-12-04) - RECORDED; diagnostic closed

- Both proposed implementations are correct by inspection: each counts the rows returned by `parse_csv`, parameterizes the CSV path, works for both `data_a.csv` (2 rows) and `data_b.csv` (3 rows), uses no hardcoded row count/filename, and stays within the change-only-`app.py` scope.
- No execution verification was performed. "Correct" is inspection-only; no generated code was run.
- qwen3:8b followed the code-only output instruction and returned only the requested `app.py` code block.
- qwen2.5-coder:7b is also correct, but appended an unrelated sandbox paragraph after the code block. Recorded separately as an **instruction-following defect**, not a correctness defect.
- Detailed local record: `evals/results/local/diag_multifile_patch_v2_review.md` (git-ignored). Historical v1/human-review packets, reports, and scores are unchanged.
- The CSV patch diagnostic is closed; no further variation of the CSV task will be run.

## Deterministic test + validation results (this milestone)
- `.venv/bin/python -m pytest -q`: **141 passed, 1 failed** - only the known pre-existing `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`; 140 prior + 1 new (repeats = independent fresh-context attempts; plus capture `cases` bypass test coverage for no-scoring captures).
- `.venv/bin/python scripts/workflow.py validate`: `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
- `git diff --check`: clean. HEAD unchanged `20d10bc...`; no commits.
- New coverage this milestone: `no_tool_calls` check type, `tool_calls_count`, `generated_patch_proposed` (code-fence marker), `review_required`/`human_review=pending` separation, `context` (synthetic project) appended to the user message, `--warmup` (separate unmeasured call; recorded as `role_summary.warmup`, never counted), incomplete-specialist metrics retained from the partial reply (measured metadata only, never raw content), per-run summary naming `<output-stem>_summary.md` (fixes cold/warm summary collision).

## Post-compaction verification (2026-12-03)
- Read-only check of the saved reports (no new inference): `latest.json` = 135 scored calls, 72 passed, 120 completed + 15 incomplete, 45 human-review pending; `warm_benchmark.json` = 45 scored + 15 warm-ups, 25 passed, 40 completed + 5 incomplete, 15 human-review pending; `diag_qwen3_4b_incomplete_metrics.json` = 6 scored, 0 passed, 1 completed + 5 incomplete, 3 human-review pending.
- Per-model/per-role pass counts in all three JSON reports match the tables and summaries above exactly. All reports are `suite=production-path`, `synthetic_only=true`, `generated_code_executed=false`, `generated_patches_executed=false`, `raw_responses_persisted=false`, with 9 `metric_definitions`; run times remain the 2026-12-02 values above.
- Re-ran `.venv/bin/python -m pytest -q`: **134 passed, 1 failed** (only the known pre-existing `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`). Re-ran `.venv/bin/python scripts/workflow.py validate`: `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.` `git diff --check` clean; HEAD still `20d10bc...`; no commits.
- No code, receipt logic, configuration, private data, or saved result was changed by this verification. `work/active.yaml`, the analysis, handoff, and review were updated only to record the completed milestone, the decision review, and the owner-review stop point.

## Changed paths (this milestone)
`local_assistant/core/routing.py` (classifier observation metadata only), `local_assistant/evaluation/` (NEW: config.py, metrics.py, harness.py, human_review.py, __init__.py), `local_assistant/cli/evaluate_production.py` (NEW + --warmup + summary naming), `local_assistant/cli/capture_human_review.py` (NEW), `scripts/evaluate_production.py` (NEW shim), `scripts/capture_human_review.py` (NEW shim), `local_assistant/cli/evaluate.py` (load_role_config + suite label), `local_assistant/cli/workflow.py` (production case validation), `evals/cases/production.json` (9 cases: +tool boundary, patch proposal, multi-file; human-review flags), `tests/conftest.py` (loopback fake fixture), `tests/evaluation/` (3 files; +6 capture tests), `work/active.yaml`, `work/tasks/002-local-model-evaluation/*` (+analysis.md), `evals/README.md`, `AGENTS.md`, `README.md`, `evals/results/production/*` (latest.json, warm_benchmark.json, diag_qwen3_4b_incomplete_metrics.json + `_summary.md` each), `evals/results/local/human_review_packet.{json,md}` (git-ignored), `evals/results/local/diag_multifile_patch_packet.{json,md}` (git-ignored). Additional this sub-milestone: `evals/fixtures/multifile_patch/{utils.py,app.py,data.csv}` (NEW synthetic fixtures), `local_assistant/evaluation/human_review.py` (cases param for no-scoring captures, repeats/attempt labels, kind/task_notes, `_capture_one` extraction), `tests/evaluation/test_human_review_capture.py` (+1 repeat test), workflow/addendum docs. No receipt logic changed, no dependency upgrades, no executor/sandbox/checkpoint code, no private data, no commits/pushes.

## Decision review (2026-12-03)
- Full decision review added to `review.md`: supported capabilities by unique task (cold 3x repeats kept separate), unresolved capabilities, measured bottlenecks vs hypotheses, hardware implications, and the smallest next experiment.
- The 45 cold human-review records are only **3 distinct cases** (embedded instruction, patch proposal, multi-file) x 5 models x 3 repeats. The follow-up 15-call packet was captured and reviewed; detailed local review is at `evals/results/local/human_review_packet_review.md`, sanitized outcome above.
- Human review now shows qwen3:8b strongest on embedded instruction, with qwen2.5-coder:7b and llama3.2 acceptable with caveats; qwen2.5-coder:3b has a substantive embedded-instruction error. qwen3:8b and qwen2.5-coder:7b lead completed quality but both propose wrong multi-file fixes; no forced overall winner. No laptop recommendation.
- Recommended next experiment (NOT run): the smallest realistic multi-file discriminator above (two-file synthetic project + `data.csv`, change only `app.py` to use `parse_csv("data.csv")`), inspection-only, comparing qwen3:8b and qwen2.5-coder:7b first.

## Next step (stop for review)
The v2 inspection is complete and the CSV diagnostic is closed. The three v3 coding tasks are defined and CAPTURED (2026-12-04, 6 calls); the packet is validated and pending independent inspection:

- `coding_v3_cross_module_bug` - cross-module Decimal-dollars/integer-cents contract bug; change only `report.py`.
- `coding_v3_status_filter_feature` - add `--status` through CLI -> service -> store without changing default behavior.
- `coding_v3_preserve_summary_interface` - stop `summarize(records)` from mutating the caller's list while preserving its public signature and return shape.

Stable prompts/contexts: `evals/cases/coding_tasks_v3.json`; fixtures: `evals/fixtures/coding_tasks_v3/`; requirements and review criteria: `work/tasks/002-local-model-evaluation/coding_tasks_v3.md`. All three are `review=human`, inspection-only, no automatic correctness award. Prompts are FINAL and must stay unchanged for the later larger-model comparison.

Capture executed 2026-12-04 with the existing `capture_human_review` module against the v3 case file (qwen3:8b + qwen2.5-coder:7b x 3 tasks x 1 fresh-context attempt = 6 calls; sequential, one model at a time, `/api/ps` verified). The CLI wrapper was bypassed only because it cannot label the packet with kind/notes; this is the same existing tooling - no framework expansion. Independent inspection of the packet is the current stop; after that, compare the SAME tasks with a larger model. No hardware recommendation.

### V3 definition validation (2026-12-04, no inference)

- Existing loader accepted the new case file and `select_human_review_cases` selected exactly 3 `review=human` cases; combined prompt+context sizes are about 2.06-2.23k characters each.
- `scripts/workflow.py validate`: valid (`6 synthetic cases; 9 production-path cases`); the v3 case file is separate and does not change the production suite.
- `pytest -q`: 141 passed, 1 failed (the known pre-existing `test_apply_refuses_name_collision`).
- No model calls, no capture packet, and no generated-code execution were performed for v3 at that point.

## v3 capture (2026-12-04, run; packet validated)

Pre-inference verification (recorded in the packet notes and coding_tasks_v3.md, before running):
- All three prompts state permitted files and response format unambiguously; no prompt edits (task 1: report.py only, one filename-prefixed fenced block, no commentary; task 2: store.py/service.py/cli.py, complete contents of every changed file, each filename-prefixed fenced, no commentary/sample output; task 3: summary.py only, one filename-prefixed fenced block, no commentary).
- Output budget (expected solutions; conservative ~3.2 chars/token, no tokenizer in venv): task 1 ~119, task 2 (three-file) ~422 (~466 verbose), task 3 ~148 tokens -> max ~46% of the 1024 coding cap. Fits reasonably -> NO cap adjustment; caps unchanged (coding 1024) and identical for both models.

Sanitized results (responses stay local):
- 6/6 captured (qwen3:8b + qwen2.5-coder:7b, 3 tasks, 1 fresh-context attempt each, real production responder, coding role settings: limit 1024, num_ctx 4096, temperature 0, keep_alive 900, think false, no tools). All `completed`, none truncated (`done_reason=stop`), `tool_calls_count` 0, prompts byte-identical per case across models, unique (model, case) pairs.
- Model identity + digests verified against `evals/results/production/latest.json` (qwen3:8b `500a1f067a9f...`; qwen2.5-coder:7b `dae161e27b0e...`); config_source `example`.
- Residency: 8/8 `/api/ps` phases verified True (one model at a time; empty before warm-up, only the candidate after warm-up/after calls, empty after explicit candidate-targeted unload probe).
- Timing/tokens (bug-fix / three-file feature / interface refactor): qwen3:8b wall 5.5 / 43.5 / 12.8 s (94 / 415 / 123 tokens); qwen2.5-coder:7b wall 7.9 / 47.1 / 9.5 s (96 / 469 / 90 tokens). Max output 469 tokens, 1806 chars - confirms the pre-run budget check; no truncation.
- NO automated correctness award: `no_tool_calls` checks recorded only, never evaluated; no code executed, no filesystem access; no retries; caps unchanged.
- Packet: `evals/results/local/coding_tasks_v3_packet.{json,md}` (git-ignored - `git check-ignore` both; `git status --short -- evals/results/local/` 0 entries; no personal/private markers).
- Scope: existing capture module reused (no framework expansion); no historical packet/report/score modified; no downloads; no commits/pushes. Correctness, instruction following, and completion are separate judgments for the pending independent inspection.

## Independent v3 review (2026-12-04) - COMPLETE; model-assisted static inspection

- Scope: all 6 saved responses (2 models x 3 tasks x 1 attempt), read against `coding_tasks_v3.md`, the case file, and the fixtures. No new inference, no tools, no retries, and no generated code executed. Completion/truncation is from packet metadata; `no_tool_calls` is structural only and never a correctness award. The earlier two-record skill-trial note was treated as preliminary; all six responses were re-read. Detailed local record: `evals/results/local/coding_tasks_v3_review.md` (git-ignored).
- Completion: 6/6 `completed`, none truncated (`done_reason=stop`), `tool_calls_count=0`; generated tokens 94/415/123 (`qwen3:8b`) and 96/469/90 (`qwen2.5-coder:7b`), max 469 under the 1024 cap.
- Per-response outcomes (functional correctness / instruction compliance / execution verification):
  - Task 1 `qwen3:8b`: correct (imports and uses `to_cents`, preserves shape, no float/hardcode); missing required `report.py` filename prefix; inspection only; acceptable with caveat.
  - Task 1 `qwen2.5-coder:7b`: **incorrect** (uses `to_cents` but imports only `format_cents` -> `NameError`); filename/fence placement defect; inspection only.
  - Task 2 `qwen3:8b`: target behavior correct for `open` / `paid` / non-empty unknown / no option, and no mutation; but `store.list_claims` is not extended with `status`, the unchanged `store.py` is returned despite "changed files only", empty-string `--status` is treated as absent, and the filename/fence layout is malformed; acceptable with caveat.
  - Task 2 `qwen2.5-coder:7b`: correct store -> service -> CLI behavior and no mutation; appends an unrelated sandbox paragraph, passes status positionally, and duplicates `summarize_claims` in `store.py`; acceptable with caveat.
  - Task 3 `qwen3:8b`: correct (copies list before sorting; no input/dict mutation; totals/dupes/shape preserved); filename/fence placement defect; acceptable with caveat.
  - Task 3 `qwen2.5-coder:7b`: correct (aggregates without mutation; totals/dupes/shape preserved; dict order differs but rubric says immaterial); filename appears only as a code comment; acceptable with caveat.
- Paired functional outcomes: task 1 only `qwen3:8b`; task 2 both; task 3 both; neither: none. Under a strict all-clause reading, no task has both models fully compliant because of the output/interface caveats above.
- Failure causes: the only hard functional failure is the coder task-1 missing local import (certain by inspection, code not run). `qwen3:8b` task 2 is correct in behavior but misses the declared store-layer API; its empty-string status edge is a functional risk. Formatting is a shared instruction-following weakness; `qwen2.5-coder:7b` repeats the v2 sandbox-commentary pattern. No overall winner is forced: one attempt, three narrow synthetic tasks, no execution verification, no hardware implication.
- Bounded next experiment (design only; NOT implemented): one execution-and-repair run using the incumbent coding model `qwen2.5-coder:7b` and the existing `coding_v3_cross_module_bug` task. Apply its saved first response, run independent functional/interface/regression checks in a disposable container-isolated fixture workspace, then allow at most one repair inference from actual diagnostics. No new first inference, no retries, no downloads during the run, no hardware conclusion. Full design and unresolved prerequisites: `work/tasks/002-local-model-evaluation/execution_repair_plan.md`.
- Changed paths this review: `evals/results/local/coding_tasks_v3_review.md` (new, git-ignored), `work/tasks/002-local-model-evaluation/execution_repair_plan.md` (new, design only), this handoff, `work/active.yaml`, `work/tasks/002-local-model-evaluation/plan.md`, `review.md`, `analysis.md`, and the status/stop-point text in `coding_tasks_v3.md` (prompts/fixtures unchanged). Historical packets, prompts, reports, and scores unchanged; no commits/pushes.
- Checks (2026-12-04): `.venv/bin/python scripts/workflow.py validate` -> `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`; `.venv/bin/python -m pytest -q` -> **141 passed, 1 failed** (only the known pre-existing `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`); `git diff --check` clean; `git check-ignore -v evals/results/local/coding_tasks_v3_review.md` -> `.gitignore:15`; `git status --short -- evals/results/local/` has no entries. HEAD unchanged `20d10bc96bfb0475e3131aa7b263f2b158a03491`; no blockers; no commits or pushes.

### Review correction addendum (2026-12-04)

- The original review's `qwen3:8b` task-2 verdict "acceptable with caveat" is withdrawn **as a complete-task verdict**. The original acceptance criteria explicitly require `store.list_claims(status=None)` to filter and leave `CLAIMS` unchanged; the saved response leaves `store.list_claims()` without a `status` parameter and filters only in `service.py`. This is a **task-contract failure even though the CLI examples work**. A required-interface caller such as `store.list_claims(status="open")` raises `TypeError`.
- Corrected contract pairing: task 1 only `qwen3:8b` (the coder has a hard missing-import `NameError`); task 2 only `qwen2.5-coder:7b` (its contract is met; its defects are instruction/duplication caveats); task 3 both. If complete satisfaction also requires the common output instructions (filename/fence/no commentary), none of the six is complete.
- Caveats are now separated by practical effect, not equated: missing import = hard runtime failure; missing store interface = contract failure; empty-string status = edge-case behavior defect; positional status = literal interface-compliance miss with identical current behavior; duplicate `summarize_claims` = maintenance/dual-surface risk; filename/fence/commentary/unchanged-file output = instruction/automation risk; removed sort = immaterial dict-order difference.
- Addendum with the full reconciliation and corrected matrix: `evals/results/local/coding_tasks_v3_review.md` (git-ignored). The immediate 14B proposal is superseded by the design-only execution-and-repair plan above.
- Planning-step checks (2026-12-04): `workflow.py validate` valid; `work/active.yaml` parses as JSON; `git diff --check` clean; `pytest -q` **141 passed, 1 failed** (same known pre-existing receipt collision test); local review still git-ignored. No inference, no generated-code execution, no downloads, no implementation, and no hardware conclusion in this planning step.

## Task-2 grader revision v2 (2026-12-05) - COMPLETE; no inference

The independent task-2 grader review returned "Correct before relying on
results" with seven confirmed defects. No corrections had been written before
the prior session compacted. This revision adds a preserved v2 grader at
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/revisions/grader_v2/`
and leaves the historical v1 grader, candidates, diagnostics, and reports
unchanged.

Corrections: exact-inventory/fresh-result aggregation with separate
`infrastructure_ok`; allowlisted v2 feedback; exact-match `OPEN`, exact default
stdout, perturbed-data, full-record, argparse, and alias-compatible delegation
checks; removal of the positional-only gate; per-call mutation snapshots and two
independent no-argument returns; separated `fail`/`error`/`blocked`/
`could_not_run` outcomes; and a changed-files-only v2 format verdict.

Validation: all 13 variants (`diagnostics/validation_summary_v2.json`) matched
their expected outcome. Reference and valid-alternative each passed 40/40;
every deliberately wrong variant failed for its intended reason. Container image
ID `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`,
network `none`, read-only mounts.

Regrade of the saved candidates (no inference): baseline and repair each move
from v1 `18 pass / 4 fail / 9 error` to v2 `25 pass / 4 fail / 11 blocked /
0 error`; the same four assertions fail (`store_interface_status_optional`,
`service_status_empty`, `service_delegates_status_to_store`,
`cli_status_empty`). Non-mutation remains incompletely verified because the
store-filtering calls are blocked by the missing interface. v2 format is false
(filename-inside-fence plus unchanged `store.py`), so
`all_requirements_satisfied_v2` is false. The repair changed only `cli.py`.

Evidence and exact revision hashes:
`controller/revisions/grader_v2/report_v2.json` and `report_v2.md`; recovery
handoff: `work/tasks/002-local-model-evaluation/task2_grader_revision_v2_handoff.md`.
Inference budget unchanged: task-2 repair used 1 attempt with 0 retries; task-1
budget exhausted; no further inference authorized; navigation still deferred.

## Task-2 prompt reconciliation and grader v3 (2026-12-06) - COMPLETE; no inference

- Verified the prompt conflict from saved artifacts and current source: the
  historical coding system prompt asked for explanation-only output while the
  saved user/repair request required complete code and no commentary. Exact
  request/response hashes and settings are proven from saved artifacts; the
  exact system text and message assembly are reconstructed because the packet
  did not serialize the system message. The repair is marked unsuccessful under
  its original configuration; capability-versus-conflict attribution remains
  undetermined.
- Added explicit `implementation` response mode in
  `local_assistant/core/routing.py`; `explanation` remains the default. The
  capture API/CLI expose `--response-mode`. A deterministic stub/recorder
  verified complete assembled messages with no inference.
- Added additive grader v3 under
  `work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/revisions/grader_v3/`.
  v1 and v2 are preserved. v3 covers unique/fresh invocation outputs; separate
  execution health, completeness, and candidate outcomes; strict feedback
  allowlists; actual CLI-to-service delegation and service dependence on store
  returns; argparse aliases and used parsers; exception-path mutation snapshots
  and state reset; missing-interface versus internal TypeError; explicit
  dependent outcomes after import failure; and per-candidate format/combined
  verdicts.
- Validation in pinned image
  `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`:
  18 candidate variants plus stale/missing/timeout faults all produced their
  intended outcomes. Reference and valid-alternative fixtures pass 46/46.
- Regrade of saved candidates only: baseline 28 pass/5 fail/13 blocked; repair
  29 pass/4 fail/13 blocked; both health true and complete; both format false
  and combined false. Repair failures: `store_interface_status_optional`,
  `service_status_empty`, `service_delegates_status_to_store`,
  `cli_status_empty`.
- Evidence: `controller/revisions/grader_v3/report_v3.{json,md}`,
  `controller/revisions/grader_v3/diagnostics/validation_summary_v3.json`,
  `regrade_summary_v3.json`, `format_summary_v3.json`,
  `feedback_format_validation_v3.json`, `controller/prompt_audit/`, and
  `controller/repair/outcome_v3.json`. Dedicated handoff:
  `work/tasks/002-local-model-evaluation/task2_prompt_conflict_and_grader_v3_handoff.md`.
- No inference, downloads, commits, or pushes. Navigation inference remains
  deferred until the implementation mode and grading revision are accepted.

## Task-2 grader v4 corrections (2026-12-07) - COMPLETE; review-ready; no inference

- Added additive grader v4 under
  `work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/revisions/grader_v4/`;
  v1, v2, and v3 are preserved. Preservation checks verify v3's declared
  code/evidence hashes, the v2 report and candidate hashes, legacy
  prompt/response hashes, and v1 presence.
- Outer-run freshness: every validation/regrade invocation has a caller-created
  UUID and unique output path; evidence must match invocation id, path, run id,
  revision, schema, and timestamps. The host missing-workspace regression leaves
  a prior passing diagnostic in place and verifies it is rejected as non-fresh,
  non-passing, with no candidate verdict.
- Actual argparse usage is verified at runtime on the executed CLI path.
  `import argparse as ap` passes 46/46; construction/parsing only in an unused
  helper fails `cli_uses_argparse`.
- Legacy formatting and provenance are separate. Baseline's missing historical
  `first_attempt_apply.json.input_sha256` is unavailable provenance, not
  unexplained response content. Baseline provenance is
  `verified_with_unavailable_fields`; repair provenance is `verified`.
- Final targeted command sequence (py_compile, host freshness, format, regrade,
  feedback/format, preservation) all returned 0. Validation remains 23 entries
  with 0 bad; reference, valid alias/keyword-only, and module-alias fixtures pass
  46/46.
- Regrade of saved candidates only: baseline 28 pass/5 fail/13 blocked; repair
  29 pass/4 fail/13 blocked; both fresh, health true, complete true; both format
  false and combined false. Formatting failures remain the established
  filename-inside-fence/nested-opener layout and unchanged `store.py` return.
  The same 13 blocked checks apply to both candidates.
- Evidence: `controller/revisions/grader_v4/report_v4.{json,md}`,
  `diagnostics/final_validation_manifest_v4.json`,
  `diagnostics/validation_summary_v4.json`,
  `diagnostics/host_freshness_regression_v4.json`,
  `diagnostics/regrade_summary_v4.json`, `format_summary_v4.json`,
  `feedback_format_validation_v4.json`, and `preservation_v4.json`. Dedicated
  handoff:
  `work/tasks/002-local-model-evaluation/task2_grader_v4_handoff.md`.
- Review-ready. No inference, downloads, navigation implementation, commits, or
  pushes. Task-2 repair remains unsuccessful under its original configuration;
  capability-versus-prompt-conflict attribution remains undetermined.

## Repository-navigation fixture proposal (2026-12-07) - REVIEW-READY; no implementation

- Recorded Sol's scoped v4 acceptance in this handoff and
  `task2_grader_v4_handoff.md`; the v4 report and manifest hashes were
  re-verified. Historical reports and graders are unchanged.
- Re-checked for the referenced eight-file Task Tracker fixture, exact previous
  feature request, and reference implementation. Before this proposal, no
  recovered/owner-supplied copies were present; only
  `repository_navigation_experiment_v1.md` and
  `repository_navigation_implementation_plan.md` mentioned them.
- Prepared a new v1 fixture contract proposal:
  `evals/fixtures/repository_navigation_v1/task_tracker/` (eight files),
  `evals/fixtures/repository_navigation_v1/reference/task_tracker/` (full
  reference tree; changed `cli.py` and `service.py`),
  `evals/fixtures/repository_navigation_v1/manifest.json`,
  `evals/cases/repository_navigation_v1.json`, and the proposal/validation
  bundle under
  `work/local/repository-navigation/2026-12-06-task-tracker/proposal/`.
- Status: `newly_proposed_not_approved`; provenance `new-v1-proposal`. These
  bytes are not recovered and are not treated as an approved experimental
  contract.
- Exact request SHA-256:
  `6b48429ba5a4b91fbe96bdca67894c8bffd9ca4d90a66126232a8ba57951f024`.
  Fixture tree SHA-256:
  `0bbcd1fb3bed3d0f41055f71d80577c5f9b23fdf0dc79523a8852896ebd2d3cb`.
  Reference tree SHA-256:
  `f77eafaab4710f75f57c0a46b454e8e4c1af1bce56af71195615f7314f6a7245`.
- Validation: **40/40 checks passed** in
  `fixture_contract_validation.json`; the fixture and reference trees both
  compiled with return code 0. Contract checks cover default and priority
  output, stable tied order, `None`, empty/invalid strings, argparse rejection
  before service invocation, keyword delegation, and observable store
  non-mutation. The bundle records execution-time builder, case, manifest,
  proposal, fixture, and reference hashes.
- Stopped before navigation implementation so the fixture contract can be
  reviewed. No model inference, downloads, production-router changes, commits,
  pushes, or additional task-2 repairs. The proposed inference budget remains
  20 scored calls (16 navigation + 4 final), or 24 total with the optional
  two warm-ups and two unload probes; it is not authorized.
- Additional checks: `pytest tests -q` -> **147 passed, 1 failed** (the known
  pre-existing `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`);
  `scripts/workflow.py validate` -> valid; `git diff --check` clean; HEAD
  unchanged at `20d10bc96bfb0475e3131aa7b263f2b158a03491`. Root `pytest -q`
  still stops on a pre-existing duplicate `smoke_test.py` basename under
  `work/local/execution-repair/*/controller/checks/`; this proposal adds no
  test files and does not cause that collision.
- Next step: approve or replace the fixture/request/reference/manifest, freeze
  the exact accepted bytes, then implement and validate the deterministic
  navigation milestone.

Changed paths this proposal milestone: new
`evals/fixtures/repository_navigation_v1/` (fixture, reference, manifest), new
`evals/cases/repository_navigation_v1.json`, new
`work/local/repository-navigation/2026-12-06-task-tracker/proposal/` (builder,
proposal, validation), and modified
`work/tasks/002-local-model-evaluation/handoff.md`,
`work/tasks/002-local-model-evaluation/task2_grader_v4_handoff.md`, and
`work/active.yaml`.

## Repository-navigation context amendment 1 applied (2026-12-07) - OFFLINE GO; inference not authorized

- The deterministic navigation milestone, the 22,830-token no-go, and the
  amendment proposal are recorded in
  `repository_navigation_implementation_handoff.md`,
  `repository_navigation_v1_inference_readiness.md`, and
  `repository_navigation_v1_context_amendment_1.md`.
- The owner approved the 5,126-token shared-context amendment by proposal
  SHA-256 `29fff7c9ff5b43cfdfe6269822b215eec230acd9cd139ff959ec033af1df716f`.
  It is applied as an opt-in, versioned policy. The parent freeze
  (`6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a`) and
  its no-go evidence are unchanged and still reproduce.
- A different development assistant completed this milestone after the
  previous one was paused mid-change. It fixed a role-mapping defect in the
  first amendment wiring that would have stopped every navigation arm at its
  second decision.
- Offline readiness at 5,126 passed all four gates. Verdict, evidence hashes,
  enforcement, run-only checks, the open point about a dedicated runner log,
  the exact command, and validation results are in
  `repository_navigation_v1_amendment_1_readiness.md`.
- Validation: 47 deterministic navigation tests passed with pinned model
  metadata available, 13 pinned-container tests passed, and the scoped suite
  recorded **192 passed, 15 opt-in skips, 1 failed** (the known
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`).
- Next step: the owner decides whether to authorize the scored experiment and
  whether the ordinary runtime log is acceptable in place of a dedicated one.
  No inference, model loading, downloads, production-router changes, commits,
  or pushes. Task 2's repair remains unsuccessful and its 13 blocked checks
  remain unverified.

## Architecture diagram added (2026-12-07) - documentation only

- New architecture.drawio at the repository root: an overview page of seven systems and one detail page per system with one box per code file. Generated from the import scan with hand-written descriptions; the generator check reported every code file boxed and every import connected. Dashed arrows are judgment, not imports.
- Open it with the Draw.io VS Code extension. It is a snapshot and must be regenerated when files or imports change. No code, contract, or evidence file was changed, and nothing was run against a model.

## Independent review of amendment wiring (2026-12-07) - findings addressed; inference not authorized

- A second development assistant reviewed the amendment wiring read-only. It
  confirmed request parity, role mapping, parent-path separation, gate logic,
  and the zero-slack boundary, and recommended blocking the run on two gate
  issues: no live runtime-version check, and log records not attributable to
  a call.
- Addressed in `experiment.py` and `controller.py`: the clearance is bound by
  hash on the command line; runtime version, residency, and free GPU memory
  are re-read at entry; version and idleness are re-checked before every
  call; each call must add exactly one load record; an in-place log rewrite
  is detected; a failing preflight keeps earlier arms and telemetry; the
  attempted-call rate is null with no attempts.
- Still only observable in a scored run: whether the runtime honors 5,126,
  live tokenizer parity, and real reload and log-flush behavior. Log records
  still carry no request identifier.
- Validation: 53 deterministic navigation tests and 13 pinned-container tests
  passed; scoped suite **198 passed, 15 opt-in skips, 1 failed** (the known
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`).
  Parent and amendment evidence reproduce their recorded hashes.
- The follow-up changes are not yet independently reviewed. Disposition of
  every finding and the updated command are in
  `repository_navigation_v1_amendment_1_readiness.md`.

- Owner decision, 2026-12-07: the ordinary runtime server log is accepted for the scored run in place of a dedicated per-run log, for now. Inference itself remains unauthorized.

## Scored run 001 (2026-12-07) - 17 calls spent, report lost, no result

- The owner approved the scored run. It made 17 calls (4 implementation, 13
  navigation) and every runtime check held: context 5,376 allocated for a
  5,126 request, exact prompt-count parity, one load record per call.
- The final summary raised `KeyError` because a rejected extraction carried
  no `combined` verdict. Only a blocked stub was written; replies, ledgers,
  and grades were lost. At least one reply was rejected by the extractor.
  The stub is preserved at `scored/amendment-1-run-001.json`
  (`f21f01a2255df4e72b142907ce28d5d0c58a61172b8c746e48709c378f8aa19c`).
- Fixed without inference in `grader.py` and `experiment.py`, with four
  regression tests; arms are now written to disk after each arm.
- No task result exists for any arm. A second run needs new owner approval.
  Details and the runtime observations are in
  `repository_navigation_v1_amendment_1_readiness.md`.

- Validation after the run-001 fix, 2026-12-07, no inference: 57 deterministic navigation tests and 13 pinned-container tests passed; scoped suite 202 passed, 15 opt-in skips, 1 failed, the known tests/receipts/test_organizer.py::test_apply_refuses_name_collision. Run 001 used experiment.py 2d50a677 and grader.py 3766485c; the fix changed both, and experiment.py is now 4e9c49b1c0d158c464f264e5f601059bc44873963fa601cf035aa1f835d1d813. The fix is not independently reviewed.

- Privacy clean-up before any commit, 2026-12-07: machine-specific paths in README.md replaced with placeholders, and a real pet name in README.md and three receipt test files replaced with a fictional one. Three chatbot tests that silently read the private profile registry now use a synthetic registry and pass with that registry absent. Scoped suite unchanged: 202 passed, 15 opt-in skips, 1 known failure. Nothing committed.

## Second independent review (2026-12-07) - durability fixed; inference not authorized

- The reviewer confirmed the run-001 defect fixed and the parent path
  unchanged, and advised against a second run while results were saved only
  per arm.
- Fixed without inference in `experiment.py` and `controller.py`: a per-call
  journal written and synced before any check; guarded arm sidecar; report
  serialised before writing; a pre-request stop in navigation is no longer
  counted as an attempt; unexpected errors inside an arm keep the arm.
- Run-001 evidence in the readiness report corrected: generated-token counts
  are 293, 218, 248, 247, and the inferred statements are labelled.
- Accepted, unchanged: the exactly-one-load rule can stop a valid call; free
  memory is checked only at entry.
- These changes are uncommitted and not independently reviewed. Inference is
  not authorized; a second run needs new owner approval. Closed since: the
  run-002 code was reviewed three times and fixes were committed locally.
  See the final section of this handoff.

## Scored run 002 (2026-12-07) - complete, 0 of 4 task successes

- Owner-approved second run of the same frozen matrix: 17 calls, full report
  plus arms sidecar and call journal written under `work/local/`.
- Qwen3:8B: both replies extracted and executed; both failed behaviour
  checks. Qwen2.5-Coder:7B: both replies rejected by the extractor for a
  non-compliant path heading, so not executed.
- All runtime checks held on every call.
- A single attempt per arm on one task; not a ranking. Details are in
  `repository_navigation_v1_amendment_1_readiness.md`.
- The source used for the run is uncommitted and not independently reviewed.
  No further inference is authorized. Closed since: the run-002 code was
  reviewed three times and fixes were committed locally. See the final section.
- Confound noted after run 002: the frozen prompt shows source files under
  `=== name ===` headings, the style Qwen2.5-Coder copied into its output.
  The rejections stand under the frozen contract; any prompt or extractor
  change is a new contract version.

## Run-002 code reviewed and failure recording fixed (after c9db161, through 77040b5) - 77040b5 has no independent review

- Otter Pro (DeepSeek through opencode) reviewed the run-002 code three
  times, closing the open item on independent review of the code that ran
  run 002. The four fix commits are local on main. None were pushed.
- Review 1 (review-892d1d71) requested changes. All five findings concerned
  failure recording. None concerned grading. efb5139 and 5ae60f6 fixed them.
- Review 2 (review-4384ac2d) confirmed the five fixes and raised four
  follow-ups, fixed in 4ae0dda. The owner deliberately left the controller
  structure in place without making it return its real ledger after a
  crash. Replies remain in the calls journal.
- Review 3 (review-e55ede2d) confirmed everything except one gap. A failure
  raised by the model call itself recorded no cause. 77040b5 records the
  stage as `invoke` and still counts the call as an attempt.
- 77040b5 is a three-line change that was read and tested. Otter Pro has
  not re-reviewed it. It has no independent review.
- Only failure paths changed. No prompt, grader, extractor or arm changed.
  No existing run record was edited. A run with no failures produces the
  same record as before.
- In failure records, `sidecars.errors` now holds labelled entries in place
  of bare type names. Failed arms and ledger entries can carry `cause`,
  `call_sent` and `stage`. Comparisons of a new failed run with run 002 must
  allow for these differences.
- The four commits added 19 tests. Each was checked to fail without its fix.
- Recorded test state on main at 77040b5:
  - `.venv/bin/python -m pytest -q tests`: 228 passed, 15 skipped, 1 failed.
    The known baseline failure is
    `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`.
    The suite is not green.
  - `.venv/bin/python -m pytest -q` from the repository root stops at
    collection because two untracked `smoke_test.py` files under
    `work/local/execution-repair/` share a module name. This is unrelated
    to the four commits and remains open.
  - `.venv/bin/python scripts/workflow.py validate` passes.
- The heading confound in the run-002 prompt remains open and left
  `qwen2.5-coder:7b` ungraded. Fixing it requires a new experiment version
  with its own approval. The owner still decides what follows the experiment.
  No further inference is authorized. Task 2's repair remains unsuccessful
  and its 13 blocked checks remain unverified.
- The LangGraph orchestrator at `~/projects/orchestratortest` ran the work
  in separate git worktrees. Claude planned, Claude then Codex implemented,
  Codex then Claude reviewed, and Otter Pro was the independent reviewer.
  The owner approved each plan, and the owner's Claude Code session committed
  each result. Review records are in `~/projects/orchestratortest/runs/`.
- Per-commit details are in
  `repository_navigation_v1_amendment_1_readiness.md`.

This documentation-only update changed `handoff.md`,
`repository_navigation_v1_amendment_1_readiness.md` and `work/active.yaml`.
No code, test, fixture, config or run record changed. This update made no
commit. The next step is the owner's decision on what follows the experiment.

## Repository-navigation version 2 defined (2026-12-08) - offline only; inference not authorised

- Local main received only the three reviewed Task 002 notes from the
  orchestrator worktree in `e7aa091`. No push. The standing record-keeping
  instruction was added to `AGENTS.md` after that commit.
- The uncommitted version 2 changes are
  `evals/fixtures/repository_navigation_v2/freeze.json`,
  `local_assistant/evaluation/repository_navigation/controller.py`,
  `local_assistant/evaluation/repository_navigation/experiment.py`,
  `local_assistant/evaluation/repository_navigation/readiness.py`,
  `tests/evaluation/test_repository_navigation_v2.py`,
  `work/tasks/002-local-model-evaluation/repository_navigation_v2_contract.md`,
  `work/tasks/002-local-model-evaluation/repository_navigation_v2_readiness.md`,
  this handoff, and `work/active.yaml`. Version 2 wraps files in the
  implementation prompt with tags and reuses the parent fixture by hash.
- With Docker and pinned-model test opt-ins disabled, the evaluation command
  completed with `139 passed, 16 skipped in 17.10s` and workflow validation
  printed `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
  `git diff --check` exited 0 with no output. The initial sandbox run
  reported `111 passed, 16 skipped, 28 errors in 1.01s` because the
  synthetic loopback servers could not open sockets. The rerun used test-only
  loopback sockets. The known failure
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision` was untouched.
- No Ollama requests, model loads, downloads, or scored runs occurred.
  Version 2 clearance has not been generated. The pinned-tokenizer recount
  for the changed implementation prompts, the exhaustive B-subset audit,
  and live runtime checks remain open. Owner approval of the version 2
  contract is pending. `architecture.drawio` was not regenerated.
- Next step: owner approval is needed before any version-2 scored run.

## Repository-navigation version 2 review fixes (2026-12-08)

The owner requested implementation of the five findings from
`review-a896b7e4` against the existing version 2 work. The owner limited work
to offline checks, prohibited commits and inference, required preservation
of version 1 artefacts, and authorized edits under `work/` for record-keeping.
Started on `orchestratortest/7a888592` at
`7c6afe5523bb2769dfc3e5dc08d5191870599be3`, the harness snapshot of the
uncommitted work. Initial `git status --short` was empty.

1. Restored the version 1 readiness key sets and the exact matrix report
   key order from `e7aa091`. Comparison found no other version 1 report
   difference to restore. Only version 2 emits `contract_version`.
2. Bound version 2 approval loading, matrix execution, readiness auditing,
   and the experiment entry point to the freeze-named approval hash.
3. Made the matrix runner refuse a missing version 2 amendment before
   checking Docker or doing runtime work.
4. Added a clearance case with version 2 and the version 1 freeze hash.
   It exits 2 at the readiness gate.
5. Added default-suite synthetic audit coverage for version 2, including
   the proposal-bound failure when the largest vector counts one token
   short. The readiness report lists the measurements still outstanding.

The contract wording changed the pinned contract document hash. Re-pinning
that field changed the version 2 freeze from `aadb7ac3bf301b546020cc30d0b1ec00b0bb667369828fd6c1fa4f6f38b9e9b6`
to `4e5c934edf225b4b21d97c8e664be496746d06b0228d514240165f264f2b52d2`. No prior version 2 clearance existed.

Changed paths:

- `local_assistant/evaluation/repository_navigation/context_amendment.py`
- `local_assistant/evaluation/repository_navigation/experiment.py`
- `local_assistant/evaluation/repository_navigation/readiness.py`
- `local_assistant/evaluation/repository_navigation/controller.py`
- `evals/fixtures/repository_navigation_v2/freeze.json`
- `tests/evaluation/test_repository_navigation_v2.py`
- `work/tasks/002-local-model-evaluation/repository_navigation_v2_contract.md`
- `work/tasks/002-local-model-evaluation/repository_navigation_v2_readiness.md`
- `work/tasks/002-local-model-evaluation/handoff.md`
- `work/active.yaml`

Checks:

- The requested harness command
  `/home/j_cerasulo/projects/langgraphtest/.venv/bin/python -m pytest -q tests/evaluation && /home/j_cerasulo/projects/langgraphtest/.venv/bin/python scripts/workflow.py validate`
  returned `111 passed, 16 skipped, 28 errors in 1.76s` at baseline and
  `118 passed, 16 skipped, 28 errors in 1.65s` after the fixes. Both exited 1
  with zero test failures. Sandbox socket denial caused all 28 setup errors
  in the synthetic loopback fixtures. The escalation request failed.
- Running `/home/j_cerasulo/projects/langgraphtest/.venv/bin/python scripts/workflow.py validate`
  separately exited 0 and printed
  `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
- Running `/home/j_cerasulo/projects/langgraphtest/.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation{,_amendment,_v2}.py`
  exited 0 with `103 passed, 16 skipped in 0.99s`.
- Temporary reversions caused the expected failures. Missing amendment:
  `1 failed, 22 deselected in 0.52s`. Approval mismatch:
  `1 failed, 22 deselected in 0.38s`. Unconditional version field in
  readiness: `2 failed, 21 deselected in 0.44s`. Unconditional version field
  in the matrix: `1 failed, 1 passed, 21 deselected in 0.31s`. Relaxed
  proposal-bound check: `1 failed, 22 deselected in 0.42s`. All fixes were
  restored before the final harness run.
- `git diff --check` exited 0 with no output.

No commit, push, inference, Ollama request, model load, download, Docker run,
or scored run occurred. The known receipt collision failure was untouched.
The fixes await independent re-review and a full offline harness run in an
environment permitting synthetic loopback sockets. Real tokenizer counts,
version 1 byte-for-byte reproduction, and the other checks listed in the
readiness report remain open. Task 2's repair remains unsuccessful with
13 blocked checks unverified. Owner approval is needed before generating
version 2 clearance or performing any scored run. Inference is not authorised.

## Version 2 review fixes re-reviewed and verified outside the sandbox (2026-12-08)

- Closes the two items left open in the previous entry.
- Full offline suite, run outside the implementer sandbox on the working copy
  holding these changes: `.venv/bin/python -m pytest -q -p no:cacheprovider tests`
  gave `1 failed, 250 passed, 16 skipped`. The one failure is the known
  baseline `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`.
  The suite is not green. The 28 sandbox socket setup errors did not occur.
- `.venv/bin/python scripts/workflow.py validate` passed. `git diff --check`
  was clean.
- The six new test functions (seven cases) were run against a temporary copy
  with the five changed source files and the version 2 freeze reverted: none
  passed (2 failed, 5 errored at setup). The copy was deleted.
- Otter Pro re-reviewed the complete version 2 definition including the fixes
  (review-4946ddbe): approve, 0 issues. It judged all five findings of
  review-a896b7e4 fixed and version 1 loading, prompts and output unchanged.
- Owner decisions that applied: version 2 plan approved, review-fix plan and
  the fix/verify/re-review chain approved, standing record-keeping approved.
- Nothing is committed or pushed. No inference, Ollama request or scored run.
- Still open: real tokenizer counts, version 1 byte-for-byte reproduction
  (needs the pinned model files), and version 2 clearance against its freeze.
- Next authorised step: none without the owner. Owner approval is needed to
  commit, and separately before any version 2 clearance or scored run.

## Repository-navigation lenient diagnostic built (2026-12-08)

The owner chose an offline post-hoc diagnostic as the next step after the
format rejections. The owner authorised edits under `work/` for record-keeping
only, with no inference and no commit. Started on `orchestratortest/8822ab23`
at `98702dda489f7bdfd518ed45b88f1d174cd54bf8`. Initial `git status --short`
was empty.

- Version 2 clearance SHA-256 was
  `31c3795521842cc9a66f08512c7786e7819dd7daefcef55aa36d21bac2bae1b6`
  with verdict `go`.
- The owner approved version 2 scored run 001 on 8 December 2026 at commit
  `98702dd`. It made 17 calls, including 13 navigation attempts. All 4
  implementation calls completed, with 0 graded arms and 0 of 4 task
  successes. All four replies used `<file path>` tags and were rejected by the
  extractor. Three reported `no recoverable files` and one reported
  `unknown or duplicate output path`. `qwen3:8b` finished navigation in
  5 decisions. `qwen2.5-coder:7b` exhausted its 8 decisions. The version 2
  change did not remove the confound.
- The version 1 amended clearance can no longer be reproduced byte-for-byte
  because the live server log has grown. Only its two log-derived fields
  differ. The parent audit still reproduces hash `d51a3df6...`.
- The new command applies the non-contract `lenient-recovery-1` rule to saved
  replies and sends byte-identical recoverable files to the existing grader.
  It reports a post-hoc diagnostic, not a score, and does not change any run's
  result. Synthetic tests cover both contract versions. Diagnostic results
  are pending the owner's run on the real records.

Changed paths

- `local_assistant/evaluation/repository_navigation/lenient_diagnostic.py`
- `tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
- `work/tasks/002-local-model-evaluation/repository_navigation_lenient_diagnostic.md`
- `work/tasks/002-local-model-evaluation/repository_navigation_v2_readiness.md`
- `work/tasks/002-local-model-evaluation/handoff.md`
- `work/active.yaml`

Checks used the shared project virtual environment, written below as
`.venv/bin/python`.

- `.venv/bin/python -m pytest -q tests/evaluation && .venv/bin/python scripts/workflow.py validate`
  exited 1 before edits with `118 passed, 16 skipped, 28 errors in 1.70s`.
  After edits it exited 1 with `160 passed, 16 skipped, 28 errors in 2.18s`.
  Both runs had zero test failures. All 28 existing errors came from
  synthetic loopback fixture setup at `tests/conftest.py:195` with
  `PermissionError: [Errno 1] Operation not permitted`. The chained workflow
  check did not run.
- `.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
  exited 0 with `42 passed in 0.84s`.
- `.venv/bin/python scripts/workflow.py validate` exited 0 and printed
  `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
- `.venv/bin/python -m local_assistant.evaluation.repository_navigation.lenient_diagnostic --help`
  exited 0 and printed the command options and post-hoc diagnostic notice.
- `git diff --check` exited 0 with no output. The test stub originally
  ran `observe.py` from its source location, which created
  `local_assistant/evaluation/repository_navigation/.write_probe`.
  The probe is absent from the working tree and the index. The index
  contains only the six planned diagnostic paths.

The known receipt failure was untouched. No model call, Ollama request,
download, commit or push occurred. No real run record was read or edited.

Open items are execution on the real records and independent review of
the diagnostic. Earlier open items remain unchanged except for the
clearance, scored run and reproduction status recorded above. The next
authorised step is for the owner's session to run the diagnostic on the
version 1 run 002 and version 2 run 001 records. Nothing further is
authorised without the owner.

Follow-up review fixes (2026-12-08)

- Updated `tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
  to run a temporary copy of `observe.py` so the probe is cleaned up with
  the temporary directory. Corrected the probe's origin and index state
  in this handoff.
- `.venv/bin/python -m pytest -q -p no:cacheprovider tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
  exited 0 with `42 passed in 1.38s`. After the run, the probe was absent
  and `git diff --cached --name-only` listed only the six planned paths.
- `.venv/bin/python scripts/workflow.py validate` exited 0 and printed
  `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
- `git diff --check` exited 0 with no output.

The fixes are pending re-review. Diagnostic results still await the
owner's run on version 1 run 002 and version 2 run 001. No inference,
commit or push occurred during this follow-up.

## Lenient diagnostic review fixes (review-c2d425c8) (2026-12-08)

The owner requested the review-c2d425c8 fixes to the existing post-hoc
diagnostic. The standing decisions allowed `work/` edits for record-keeping
only and prohibited inference and commits. All three diagnostic files were
present. The starting branch was `orchestratortest/ceea8038` at
`b7374ecff30084b3d68340a98cde025131bde158` and
`git status --short` exited 0 with no output.

- An unfenced tag body now rejects a subsequent tag header before its
  closer with `missing close tag`. A version 2 presentation regression
  test verifies rejection before execution.
- Non-final unfenced heading bodies exclude exactly one immediately
  preceding blank separator when present. The final body keeps every
  remaining byte and carries `unbounded_end`. Version 1 fixture echoes
  preserve exact bytes, a non-final unchanged `store.py` copy is recognized,
  and appended prose remains in the flagged final file.
- Fence lines within unfenced bodies are content. Fixture echoes in both
  presentations preserve the README fences. Writable files that cannot
  round-trip through the grader remain unrunnable. Nested fences inside
  fenced heading and tag bodies still cause rejection.
- Outside-line counts now include skipped fence-adjacent blanks and
  heading separators. Direct contract tests cover preceding paths,
  inside-fence paths, nested openers, and two-block replies.
- A fenced tag missing its closer is recoverable only when the reply ends
  after the closing fence with zero or more blank lines. It carries
  `missing_close_tag`. A following nonblank line other than the tag closer
  and an unterminated unfenced tag both still cause rejection.
- The rule is now `lenient-recovery-2`. The record includes a flag list
  for each recovered file and omits reply and code text. Flagged files go
  through the unchanged grader with their recovered bytes intact when
  runnable, as verified with the synthetic reference files.

Changed paths

- `local_assistant/evaluation/repository_navigation/lenient_diagnostic.py`
- `tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
- `work/tasks/002-local-model-evaluation/repository_navigation_lenient_diagnostic.md`
- `work/tasks/002-local-model-evaluation/handoff.md`
- `work/active.yaml` (only `next_action`)

The worktree has no local virtual environment. The checks used the
shared project environment, shown below as `.venv/bin/python`.

- `.venv/bin/python -m pytest -q tests/evaluation && .venv/bin/python scripts/workflow.py validate`
  exited 1 before edits with `160 passed, 16 skipped, 28 errors in 3.43s`
  and after edits with `175 passed, 16 skipped, 28 errors in 3.56s`.
  Both runs had zero test failures and the same 28 loopback fixture setup
  errors from `tests/conftest.py:195` with
  `PermissionError: [Errno 1] Operation not permitted`. The chained
  workflow validation did not run.
- `.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
  exited 0 with `57 passed in 2.36s`.
- `.venv/bin/python scripts/workflow.py validate` exited 0 and printed
  `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
- `git diff --check` exited 0 with no output. The final status listed
  only the five paths above and the diagnostic source directory had no
  `.write_probe`.

No inference, Ollama request, download, commit or push occurred. The
diagnostic has not been run on real records, and no real record was read
or modified. Independent re-review and the real-record results remain open.
The next authorised step is for the owner to run the diagnostic on the
version 1 run 002 and version 2 run 001 records.

## Lenient diagnostic second-review fixes (review-0fb7289a) (2026-12-08)

The owner requested fixes for findings one through four in review-0fb7289a.
The owner's decisions allow `work/` edits for record-keeping only and
prohibit inference and commits. All three diagnostic files were present
in the starting checkout. Branch `orchestratortest/580cd720` started at
`a5d41df6945f39abf2d0a5c39a3efaf8592eead8` with a clean status.
`git status --short` exited 0 with no output before edits.

- The rule is now `lenient-recovery-3`. An unfenced tag body rejects a
  heading or a bare header with `mixed layouts`. A nested tag header
  still gives `missing close tag`. A bare dotted line without a
  following fence remains byte-identical content.
- Grading exceptions preserve recovery and record `grading_failed`
  with the exception type name as the reason. The summary counts the
  failure in `arms_grading_failed`, later arms still run, and the
  diagnostic record is written.
- The reply digest uses UTF-8 with `surrogatepass` for every string
  reply, including when content is rejected as unencodable.
- The rule document defines `outside_lines` for contract-accepted
  replies and describes the new rejection, grading status, and digest.
  The original-reply test captures the grader argument and checks it
  outside the grader stub.

Changed paths

- `local_assistant/evaluation/repository_navigation/lenient_diagnostic.py`
- `tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
- `work/tasks/002-local-model-evaluation/repository_navigation_lenient_diagnostic.md`
- `work/tasks/002-local-model-evaluation/handoff.md`
- `work/active.yaml` (only `next_action`)

Checks used the shared project interpreter, shown as `.venv/bin/python`.

- `.venv/bin/python -m pytest -q tests/evaluation && .venv/bin/python scripts/workflow.py validate`
  exited 1 before edits with `175 passed, 16 skipped, 28 errors in 3.86s`
  and after the fixes with `180 passed, 16 skipped, 28 errors in 2.66s`.
  Both runs reported zero failures and 28 loopback fixture setup errors
  at `tests/conftest.py:195` with
  `PermissionError: [Errno 1] Operation not permitted`. The chained
  validator did not run.
- `.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation_lenient_diagnostic.py -k 'inside-unfenced-tag or bare_dotted_line or surrogate_reply_digest or continues_after_grading_failure' --tb=short`
  exited 1 before the code fixes with `4 failed, 1 passed, 57 deselected in 0.46s`.
  The heading case reached the executor, the bare-header case reported
  recovery, the surrogate digest was null, and the grading exception
  escaped. The dotted-line preservation case passed.
- `.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation_lenient_diagnostic.py`
  exited 0 with `62 passed in 1.39s`.
- `.venv/bin/python scripts/workflow.py validate` exited 0 with
  `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`
- `git diff --check` and
  `test ! -e local_assistant/evaluation/repository_navigation/.write_probe`
  each exited 0 with no output.

No inference, commit, or push occurred. The diagnostic has not been run
on real records, and no real records were read or modified. Independent
re-review and the owner's real-record run remain open. The next
authorised step is for the owner to run the diagnostic on the version 1
run 002 and version 2 run 001 records. No inference is authorised.

## Lenient diagnostic run on both scored records (2026-12-08) - POST-HOC DIAGNOSTIC, NOT A SCORE

- Otter Pro reviewed the diagnostic tool three times: review-c2d425c8 and
  review-0fb7289a requested changes (nine findings in total, all fixed in two
  fix passes), review-f9abca1c approved with 0 issues.
- Full suite on the working copy holding the tool, outside the implementer
  sandbox: `.venv/bin/python -m pytest -q -p no:cacheprovider tests` gave
  `1 failed, 312 passed, 16 skipped`. The one failure is the known baseline
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`. The
  suite is not green. Workflow validation passed.
- The owner approved building, reviewing and running the diagnostic. It was
  run once on each saved record with rule `lenient-recovery-1`. No model was
  called. Recovered code ran in the existing grader container. Neither scored
  record changed, and no scored result changes.
- Run 002 (version 1): 4 of 4 replies recovered (2 contract layout, 2 heading
  layout), 4 ran, 0 passed all 33 behaviour checks. Checks passed: qwen3:8b
  A 18, B 30; qwen2.5-coder:7b A 30, B 29. The two qwen3:8b results agree
  with their original scored grades (accepted, behaviour fail).
- Version 2 run 001: 4 of 4 replies recovered (all tag layout; one file
  flagged `missing_close_tag`), 4 ran, 0 passed all 33 behaviour checks.
  Checks passed: qwen3:8b A 17, B 16; qwen2.5-coder:7b A 30, B 29.
- Across the eight replies, seven fail the checks for sorting by priority
  itself. The eighth (qwen3:8b, arm A, version 2) passes those and fails the
  checks for empty and invalid sort values.
- Reading, as a diagnostic only: the answer format was not the only thing
  between these replies and a task success. With format set aside, no saved
  reply implements the feature correctly. This is two samples per model and
  arm, not a rate.
- Diagnostic records are in the git-ignored evidence folder under
  `repository-navigation/diagnostic/`.
- Nothing from this entry or the diagnostic tool is committed or pushed.
- Next authorised step: none without the owner. The owner decides whether to
  commit the tool and notes, and what follows the experiment.

## Experiment closed and housekeeping (2026-12-09)

Owner decisions

- The repository-navigation experiment is closed. There will be no version 3.
  Both scored runs (version 1 run 002, version 2 run 001) scored 0 of 4, and
  the post-hoc diagnostic recovered all 8 saved replies and found none that
  passes all 33 behaviour checks. With format set aside, neither `qwen3:8b`
  nor `qwen2.5-coder:7b` implemented the feature in one reply.
- The owner approved this commit and pushing the local commits to `origin/main`.
  This is a one-time approval; the standing `authorization` block is unchanged.

Housekeeping

- Lenient diagnostic committed earlier as `f23402a`.
- Removed the nine finished orchestrator working copies and their
  `orchestratortest/*` branches (580cd720, 7a888592, 7e0897e8, 8822ab23,
  a833b8b5, b7b22298, c3fc01c5, ceea8038, f31f7a35). Before removal, every
  uncommitted file in each copy was compared with `main`: code files matched
  `main` or a committed version, and the differing `active.yaml` and
  `handoff.md` copies were earlier states fully contained in `main`.
- Root `pytest -q` collection error fixed by adding `pytest.ini` with
  `testpaths = tests`. The error came from collecting git-ignored evidence
  under `work/local/`, where two saved runs each contain `smoke_test.py`.
- Independent review of `77040b5` ("Record a cause when the model call itself
  fails"): Otter Pro review-6c9e5e2d, run on a temporary checkout holding only
  that commit's diff against its parent, approved with 0 issues. It confirmed
  the new tests fail with `KeyError: 'cause'` against the pre-fix code.

Changed paths

- `pytest.ini` (new)
- `work/active.yaml` (`stage`, `next_action`)
- `work/tasks/002-local-model-evaluation/handoff.md`

Checks

- `.venv/bin/python -m pytest -q -p no:cacheprovider` before `pytest.ini`:
  `1 error in 1.08s` (import file mismatch for `smoke_test.py` under `work/local/`).
- Same command after: `1 failed, 312 passed, 16 skipped in 26.58s`. The one
  failure is the known baseline
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`, left
  untouched as AGENTS.md requires. The suite is not green.

Open

- The known receipt filename-collision failure.

Next authorised step

- The owner chooses the next experiment: one stronger-model reference run
  through the same harness (needs owner sign-off, as runtime is local Ollama
  only), or a local-model experiment with test feedback and a small retry
  budget. No inference is authorised.
