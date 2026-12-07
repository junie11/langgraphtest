# Design: production-path local model evaluation

## Section 1 - Real runtime, per role
- Classifier role: `LocalClassifier` with `CLASSIFIER_SYSTEM_PROMPT` and the
  `RoutingDecision` structured-output schema; malformed output -> `clarify`
  (parse_error recorded), transport errors -> `InferenceError`.
- Assistant/coding roles: `LocalSpecialistResponder` with real
  `SPECIALIST_SYSTEM_PROMPTS`, per-role output limits, tools never attached,
  `IncompleteResultError` on `done_reason=length` (partial content observed in
  memory only, never persisted).
- Candidate -> role mapping: `classifier|assistant -> coordinator`,
  `coding -> coder` (see `local_assistant/evaluation/config.py`).
- Raw-model smoke harness (`cli/evaluate.py`) stays separate and is labeled
  `suite=raw-model-smoke`; production results are labeled
  `suite=production-path` and stored under `evals/results/production/`.

## Section 2 - Configuration and candidates
- `load_role_config()` is used so `config/model_roles.local.yaml` overrides
  the example (both for the production harness and the raw smoke harness).
- `--models` may name ANY installed local candidate; the candidate is mapped
  into the role via an in-memory copy (`candidate_config`), never by editing
  `model_roles.example.yaml` or the local override.
- Local-only validation is preserved: `validate_role_config` (loopback only),
  `require_installed_model` (no download), `reject_remote_model`.
- Effective settings recorded from the actual request configuration
  (`effective_settings`): role, role config key, output limit, context limit,
  temperature, keep_alive, think, parallel calls, config source, residency
  mode. Allowlisted keys only; private config contents and absolute personal
  paths never serialized.

## Section 3 - Measurements
- Defined in `METRIC_DEFINITIONS` and captured by
  `extract_ollama_metrics`: wall seconds, Ollama load/prompt-eval/eval/total
  durations (ns -> s), prompt/generated token counts, tokens/second
  (eval_count / eval_duration_s), done_reason. Missing metrics are `None` and
  listed in `unavailable`; never estimated.
- Residency/memory: `snapshot_residency` (Ollama `/api/ps` sample) and
  `gpu_memory_sample` (nvidia-smi, read-only) record method and limitations
  ("sampled, not peak"; file size != runtime memory).
- Cold vs warm: `residency_mode` is `default_unloaded` when the effective
  keep_alive is 0 (models are unloaded after each request -> each measured
  request reports its own load_duration), or
  `benchmark_warm_resident` for an explicit `--keep-alive` override, which is
  confined to the evaluation run and never written to configuration files.
  Runtime residency defaults are unchanged.

## Boundaries
- No raw responses, error bodies, or generated content in reports.
- No execution of generated code or patches; models receive no tools and no
  filesystem access.
- No config edits, no downloads, no commits/pushes.
