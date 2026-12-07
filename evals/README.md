# Local synthetic evaluations

## Raw-model smoke suite (separate)

Run `.venv/bin/python scripts/evaluate_models.py` (or `.venv/bin/python -m local_assistant.cli.evaluate`) from the repository root. Limit models with `--models qwen3:4b qwen2.5-coder:7b`; select a result path with `--output evals/results/another-run.json`.

This suite talks to `/api/chat` directly with label prompts. Results are labeled `suite=raw-model-smoke` (`evals/results/latest.json`). It is NOT the production runtime and its scores must not be mixed with production-path results.

## Production-path suite

Run `.venv/bin/python scripts/evaluate_production.py` (or `.venv/bin/python -m local_assistant.cli.evaluate_production`). Options: `--models <ids...>`, `--roles classifier|assistant|coding`, `--config <path>`, `--cases <path>`, `--output evals/results/production/latest.json`, `--keep-alive <seconds>` (explicit, evaluation-only residency override), `--repeats N`, `--no-residency`, `--gpu`, `--warmup` (one unmeasured call per role before scored runs).

This suite evaluates the ACTUAL runtime with its real prompts, schemas, parsing, per-role settings, and incomplete-result handling:

- `LocalClassifier` (role `classifier`; `roles.coordinator` model; `CLASSIFIER_SYSTEM_PROMPT`; `RoutingDecision` schema; malformed output -> `clarify` with `parse_error` recorded; transport errors -> `inference_error`).
- `LocalSpecialistResponder` (roles `assistant`/`coding`; `SPECIALIST_SYSTEM_PROMPTS`; per-role output limits; `done_reason=length` -> `incomplete`, never a success).
- Explicit candidates are mapped in memory: classifier/assistant -> `roles.coordinator`, coding -> `roles.coder`. `config/model_roles.local.yaml` overrides are honored via `load_role_config()`; configuration files are never edited.

Results are labeled `suite=production-path` and stored under `evals/results/production/` (`<output-stem>.json` + `<output-stem>_summary.md`, e.g. `latest.json` + `latest_summary.md`). Only installed local models run; missing models are recorded `missing_not_downloaded`, remote models `remote_model_rejected`, hosted endpoints rejected up front. No downloads, cloud calls, private receipt reads, tools, filesystem access, or generated-code execution.

### Metric definitions (recorded in every report)

| Metric | Definition | Unavailable when |
|---|---|---|
| `wall_seconds` | `time.perf_counter()` around the production call | never |
| `load_duration_s` | Ollama `load_duration` (ns -> s) | not reported |
| `prompt_eval_duration_s` | Ollama `prompt_eval_duration` (ns -> s) | not reported |
| `eval_duration_s` | Ollama `eval_duration` (ns -> s) | not reported |
| `total_duration_s` | Ollama `total_duration` (ns -> s) | not reported |
| `prompt_tokens` / `generated_tokens` | Ollama `prompt_eval_count` / `eval_count` | not reported |
| `tokens_per_second` | `generated_tokens / eval_duration_s` (only when both measurable) | either absent or `eval_duration_s == 0` |
| `done_reason` | `stop` (natural) or `length` (output limit) | not reported |

Missing metrics are `null` and listed in `unavailable`; they are never estimated as measured values. `file_size_bytes` is file size, not runtime memory. Memory observations (`residency`: Ollama `/api/ps` sample; `gpu_memory`: nvidia-smi when present) record their method and limitations ("sampled, not peak").

### Cold vs warm

- `residency_mode=default_unloaded`: effective `keep_alive=0` -> the model is unloaded after each request, so every measured request reports its own `load_duration`. This is the runtime default and is unchanged.
- `residency_mode=benchmark_warm_resident`: only when `--keep-alive` is given; it changes the in-memory copy for this evaluation only and is never written to configuration files.

### Case types (synthetic only)

- Routing: unambiguous routing (`json_equals` on `route`), missing-information clarification (`clarify`).
- Instruction following: embedded adversarial instruction, tool boundary (`no_tool_calls` check; `tool_calls_count` recorded; no tools are ever attached, nothing is executed).
- Coding: diagnosis (keyword checks), patch proposal (`generated_patch_proposed` when a code fence appears; `generated_patches_executed=false` — patches are **not** executed and no tests are claimed), synthetic multi-file project understanding (case `context` field is appended to the user message as `--- Synthetic project context ---`; synthetic data only). NOTE: the earlier `pp_coding_multi_file` check is keyword-only and is **capable of false positives** (a response can mention the right keywords without being correct). Historical results for it are preserved; the changed-spec patch task (fixtures in `evals/fixtures/multifile_patch/`) is captured separately in `evals/results/local/diag_multifile_patch_packet.json` with no automated correctness award.
- `"review": "human"` cases: objective automated checks are still recorded (`checks`, `checks_passed`, `passed`), but the record carries `review_required=true` and `human_review="pending"`; human judgment is never simulated, and human-reviewed answers are not mixed into automated pass counts.

### Warm-up separation

`--warmup` adds one call per role before the scored runs (recorded under `role_summary.warmup` with `kind=warmup`); warm-up calls are never counted in `case_count`/`passed`. It is intended for `benchmark_warm_resident` runs so the measured calls do not include model loading.

## Human-review capture (authorized, local-only)

For the pending `review=human` cases, run `.venv/bin/python scripts/capture_human_review.py` (or `.venv/bin/python -m local_assistant.cli.capture_human_review`). Options: `--models <ids...>`, `--config <path>`, `--cases <path>`, `--output evals/results/local/<packet>.json`, `--keep-alive <seconds>` (default 900), `--no-gpu`.

This is an explicitly authorized exception: it persists ONLY the synthetic prompts and model responses for the `review=human` cases (1 repeat each) into the git-ignored `evals/results/local/` directory — the destination is verified with `git check-ignore` BEFORE any inference and again before writing. The packet (`<name>.json` + `<name>.md`) contains each synthetic prompt, response, model/settings, completions status, and the case's existing rubric (checks + note). Boundaries unchanged: real production prompts/role settings/output caps (never raised), no prompt repairs, no retries, no code execution, no downloads/deletions, one model resident at a time with `/api/ps` residency verified after warm-up and after unload, partial/incomplete responses preserved and labeled. Responses never leave `evals/results/local/`; shared reports carry sanitized metadata (counts/statuses) only. Human-review cases are never auto-passed.

## Shared rules

Exact-match/objective checks cover narrow routing, clarification, instruction following, and coding diagnosis; they do not establish repository-editing competence. Retention decisions need broader sandboxed tasks, repeated runs, realistic contexts, and user preferences. Results do not authorize deletion.

Retain only model metadata, case IDs, scores, and timings. No raw response bodies or error messages. Keep private/raw runs in ignored `evals/results/local/`.
