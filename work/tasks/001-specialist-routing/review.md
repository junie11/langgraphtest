# Foundation review

Status: foundation complete; autonomous SDLC runtime not implemented.

## Verified evidence
- Workflow structure/configuration validation passed.
- Six negative boundary checks rejected non-loopback/malformed endpoints and cloud fallback.
- All five installed models completed six synthetic cases; see evals/results/summary.md and latest.json.
- Existing pytest suite: 38 passed, 1 failed, identical to the pre-change baseline. The failure is test_receipt_organizer.py::test_apply_refuses_name_collision.
- Privacy ignore rules were checked for local profiles, personal policies, runtime checkpoints, and raw evaluation records. Profiles/policies were not already tracked in the queried paths. Ignore rules are not a complete privacy audit or an access-control mechanism.
- A pre-existing README trailing-space warning was removed while adding the workflow section. Final diff whitespace validation is required after this record is written.

## Scope and limitations
Added shared instructions, design/privacy documents, task memory, local role configuration, a read-only validator, and a synthetic Ollama harness. Appended README and ignore rules. Existing chatbot source, dependencies, receipt tools, tests, and personal data were not edited. Nothing was committed, pushed, uploaded, or deleted.

Role configuration is not yet connected to the legacy chatbot. These smoke cases do not demonstrate autonomous coding ability. No model retention decision should be made without broader measurements. The next agent should follow plan.md and preserve the existing dirty worktree.

---

# Milestone 1 review: local model-role loading and specialist routing

Status: plan items 1-3 done; items 4-7 (sandbox, checkpoints, bounded loop, broader evals) pending.

## Verified evidence
- `local_models.py` validation rejects hosted/HTTPS endpoints, credentialed/query/fragment/path endpoints, cloud fallback, parallel calls, empty roles, and cloud-like model names; accepts loopback `127.0.0.1`, `localhost`, `[::1]`.
- Missing models raise `ModelNotInstalledError` stating no download was attempted; remote models are rejected via `/api/show` `remote_model`/`remote_host` flags.
- Redirects and proxies are forbidden at the HTTP layer (tested against an in-process loopback server).
- `pytest -q`: 82 passed, 1 failed - the only failure is the pre-existing `test_receipt_organizer.py::test_apply_refuses_name_collision`; nothing else regressed.
- Specialist graph tests prove each of the four routes dispatch to its own node, unknown/malformed classifier output falls back to `clarify`, the graph has exactly five nodes and no tools, and the receipt route never builds a model and returns only the deterministic handoff message.
- Live read-only Ollama checks: all five configured models detected locally and accepted via `/api/tags` + `/api/show`; no downloads, no remote services.
- Live synthetic smoke with qwen3:4b: two prompts classified to `assistant` and `coding` (153.65s / 142.95s cold, includes loading; not a benchmark).
- `scripts/workflow.py validate` still passes; `git diff --check` clean.

## Scope and limitations
Added runtime role loading, typed specialist routing, and deterministic tests. Existing chatbot source, receipt tools, tests, dependencies, and personal data were unchanged. Nothing was committed, pushed, uploaded, or deleted.

The coding specialist only describes changes; it cannot edit files or run commands because the sandbox (plan item 4) is not implemented. The receipt route intentionally hands off to the dedicated receipt assistant. The classifier quality was observed on two synthetic prompts only; no retention decision follows from that. The baseline filename-collision failure remains open and must be investigated separately, not inside routing work.

---

# Milestone 2 review: latency and inference-client diagnostics

Status: diagnostics complete; small factory fixes applied; plan items 4-6 NOT implemented and not authorized.

## Verified evidence (measured, synthetic only)
- Latency reproduced per component: classify 9.18s, assistant 22.51s, coding 27.76s (as-shipped); full graph 19.16s after fixes. The previously recorded 142.95s/153.65s were NOT reproduced.
- Direct API decomposition shows thinking is on by default (think=null -> ~300-346 eval tokens; has_thinking=true) and that keep_alive=0 reloads the model every request (load 3.8-15.5s per call, including the "second" call).
- Payload recorder (loopback, no inference) confirms the client sends think:null, num_predict absent, keep_alive 0.0, stream true, options {num_ctx 4096, temperature 0}, tools [], and structured format dict; httpx follow_redirects=True, trust_env=True, timeout=None.
- No proxy env vars, no OLLAMA_API_KEY, endpoint loopback-only version 0.40.16.
- Post-fix payload: think:false, options include num_predict 256, client follow_redirects=False (verified on the real client object).
- Post-fix timings: classify 3.78s, assistant 9.01s, coding 13.43s, full graph 19.16s.
- pytest: 83 passed, 1 failed (only the pre-existing receipt filename-collision test). workflow validate passed; git diff --check clean; HEAD unchanged.

## Statements deliberately not asserted
- "Cold loading caused the original delay" - NOT supported; loads are 3.8-15.5s and the original numbers did not reproduce.
- "All network paths reject redirects/proxies" - NOT supported before the fix: the unit test covers only the urllib helper; the ChatOllama/httpx path followed redirects and trusted env proxies.
- Model retention - no decision; this is timing/safety inspection, not capability evaluation.

## Scope and limitations
Changes confined to `local_models.py`, `config/model_roles.example.yaml`, `test_local_models.py`. No receipt code, no dependency upgrades, no plan 4-6 work, no code execution, no commits/pushes/removals. Remaining hardening items (trust_env, timeout) and the residency/truncation trade-offs are recorded as unresolved, pending owner input.

---

# Milestone 3 review: inference control (proxies, timeouts, per-role limits)

Status: implemented in the real client paths; plan items 4-6 NOT implemented; generated-code execution NOT enabled.

## Verified evidence (deterministic tests + loopback recorders + live smoke)
- Sync and async inference clients: `trust_env=False`, `follow_redirects=False`, finite `httpx.Timeout` (connect/read configurable; default 10s/300s) - asserted on the real client objects. Loopback validation and redirect rejection preserved.
- Real `LocalClassifier` request captured by a loopback recorder: `think: false`, `num_predict: 64` (classify limit), `num_ctx: 4096`, `keep_alive: 0.0`, JSON `format` present.
- Stalled loopback server: `httpx.ReadTimeout` fires at the configured 1s read timeout; exactly one request (no retry).
- Transport errors become `InferenceError` (route+model named, no fallback, no retry); parse errors -> `clarify`; graph propagates `InferenceError` (no state advanced as success).
- Per-role limits: classify 64 / assistant 512 / coding 1024; `done_reason=length` sets `truncated: True` in response metadata.
- Live smoke: classify 4.66s (route=coding), assistant 13.34s truncated=True (512 cap), coding 21.04s done=stop (534/1024).
- Full suite: 96 passed, 1 failed (pre-existing receipt filename-collision); workflow validate passed; diff check clean; HEAD unchanged.

## Statements deliberately not asserted
- Proxy/redirect protection is now verified on the real client object for sync AND async, but no outbound network test proves exhaustively that no proxy can be reached; the env has no proxy vars (measured) and `trust_env=False` disables env-derived proxies.
- `keep_alive=0` residency cost (3.8-15.5s load per request) is measured, not fixed; residency trade-off deferred.
- No claim of autonomous coding capability; no model retention decision.

## Scope and limitations
Changes confined to `local_models.py`, `specialist_routing.py`, `config/model_roles.example.yaml`, and the two test files. No receipt code, no dependency upgrades, no unrelated refactors, no code execution, no commits/pushes/removals, no private data access. The isolation/checkpoint design is proposed in handoff.md and awaits owner authorization.

---

# Milestone 4 review: revised isolation/checkpoint design + incomplete-result enforcement

Status: design revised (not implemented); incomplete results can no longer pass as successful.

## Verified evidence (deterministic tests, no inference)
- `httpx.ReadTimeout`/`ConnectError` -> `InferenceError`; exactly one request on a stalled loopback server (no uncontrolled retry).
- Malformed classification -> `clarify`; test asserts only `clarify_specialist` runs (no specialist, no side effect).
- Truncated specialist response -> `IncompleteResultError` with `partial_reply` carrying `truncated: True`; no retry (one model call); graph `invoke` propagates the error, so no success state is produced.
- Suite: 98 passed, 1 failed (pre-existing receipt filename-collision); workflow validate passed; diff check clean; HEAD unchanged.
- Design revision covers: sandbox requirement for all repo-code execution, sanitized snapshot with explicit approved-patch transfer and deny-list, controller-owned checkpoint/lock vs worker workspace access rules, verified-ownership lock recovery (no TTL-only steal), operation states with `outcome_unknown` reconciliation, and cancellation that stops active model calls/subprocesses.

## Statements deliberately not asserted
- No executor/sandbox/checkpoint code exists yet; the design is a specification, not an implementation.
- No claim that cancellation was tested end-to-end (code does not exist); the design specifies process-group termination and bounded in-flight waits as requirements.
- No claim of autonomous coding capability; no retention decision.

## Scope and limitations
Design + small code change (`IncompleteResultError` enforcement) + tests only. No receipt code, no dependency upgrades, no executor, no commits/pushes/removals, no private data access. Generated-code execution remains disabled.

---

# Milestone 5 review: project organization (package, CLI entries, test grouping)

Status: organization complete; behavior preserved; executor/sandbox/checkpoint code still NOT implemented.

## Verified evidence
- Reusable logic moved into the `local_assistant` package (`core/` models+routing, `receipts/` conventions/organizer/profiles/review/sync/chatbot/manage, `cli/` six entry points). Root and `scripts/` launchers are thin shims; every documented command still runs.
- `__file__`-based paths replaced by `local_assistant.core.paths` (`PROJECT_ROOT`, `data_path`); `receipt_profiles.json`, `receipt_conventions.json`, `config/` still resolve to the repository root; private records untouched.
- Config validation consolidated to the single `local_assistant.core.models.validate_role_config`; the workflow CLI keeps a ValueError-compatible adapter (same failure/exit behavior).
- Tests grouped by component under `tests/core/` and `tests/receipts/` with shared synthetic fixtures in `tests/conftest.py`; no test bodies or assertions changed.
- Suite: **98 passed, 1 failed** - the only failure is the pre-existing receipt filename-collision test, now at `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`; nothing else regressed.
- `.venv/bin/python scripts/workflow.py validate` and `.venv/bin/python -m local_assistant.cli.workflow validate`: passed. `git diff --check`: clean. HEAD unchanged; no commits/pushes.

## Statements deliberately not asserted
- No executor/sandbox/checkpoint code exists yet; the design remains a specification (docs/design/isolation-and-checkpoints.md).
- No claim of autonomous coding capability; no retention decision.

## Scope and limitations
Moves/imports/path resolution only for domain modules; CLI separation; test regrouping; config-validation consolidation after the moved code passed its checks. No receipt logic changed, no dependency upgrades, no private data access, no commits/pushes/removals of user data. Generated-code execution remains disabled.
