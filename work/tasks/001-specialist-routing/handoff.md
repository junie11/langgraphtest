# Handoff

Task: 001-specialist-routing. Stage: design revision complete (isolation/checkpoints revised); executor, sandbox, and checkpoint code NOT implemented. Plan items 4-7 still pending.

Branch: main. HEAD at setup and at this handoff: 20d10bc96bfb0475e3131aa7b263f2b158a03491 (no commits).

## Milestone: revised isolation/checkpoint design + incomplete-result enforcement

### Exact failure behavior (implemented, deterministic tests)
| Condition | Behavior (code + tests) |
|---|---|
| Connection failure | `httpx.ConnectError` -> `InferenceError` (route+model named), no fallback, no retry; graph run fails visibly |
| Read timeout | configured `read_timeout_seconds` -> `httpx.ReadTimeout` -> `InferenceError`; loopback recorder test proves exactly ONE request (no uncontrolled retry) and a finite wall-clock failure |
| Malformed classification | `OutputParserException` -> `RoutingDecision(clarify)`; no specialist invoked (test asserts `clarify_specialist` only), no side effects |
| Truncated specialist response | `done_reason="length"` -> NEW `IncompleteResultError` raised with `partial_reply` (truncated message preserved, `truncated: True` in its metadata); no automatic retry; graph propagates the error, so an incomplete result can NEVER advance as successful |

Code changes for this milestone: added `IncompleteResultError` to `local_models.py`; `LocalSpecialistResponder.respond` raises it instead of returning a truncated reply as success. Tests added: `test_truncated_response_raises_incomplete_result`, `test_graph_propagates_truncated_incomplete_result`, `test_malformed_classification_cannot_invoke_a_specialist`, plus prior transport/parse/redirect/timeout coverage.

### Revised design (design only; docs/design/isolation-and-checkpoints.md)
1. **Sandbox**: ANY runtime execution of repository code (pytest, check.sh, compileall, generated code) requires the sandbox; the controller never executes repo code on the host. Dev-time verification by humans/assistants is separate. Generated-code execution stays DISABLED until a container-style sandbox exists.
2. **Sanitized task-workspace snapshot**: base tree from the worktree/base commit + approved uncommitted changes as git unified diffs in `approved/`; deny-list (reports/, receipt_profiles.json, policy.*.json, config/model_roles.local.yaml, work/local/, evals/results/local/, .env*) - a denied path in status or patch FAILS the snapshot, never silently skipped; `manifest.json` with per-path sha256; restore verifies hashes.
3. **Controller/worker separation**: `work/local/<task>/controller/` (checkpoint.json, lock, operations/, snapshots/) vs `work/local/<task>/workspace/` (sanitized worktree). Worker may read/write ONLY inside workspace (cwd + resolve/is_relative_to guard, no `..`/symlinks); worker env carries no credentials/proxy/`OLLAMA_*`; worker cannot read controller files; only the controller calls the hardened inference client.
4. **Lock recovery**: lock has owner_token, hostname, pid, created/heartbeat, lease, checksum. Verify liveness (host match + pid alive + process start time) before anything; steal ONLY verified-dead local owners after reconciliation with a NEW token via atomic compare-and-swap; unverifiable/different-host -> block + human intervention; TTL never grants a steal by itself.
5. **Operation states**: `prepared -> running -> completed | failed | outcome_unknown`. Reconciliation before any retry: completed skip; prepared re-prepare; failed new op within max_repair_attempts=2; running+live owner wait/abort; running+dead owner -> deterministically verify the side effect (hash/marker/`--check`) -> completed/failed, else `outcome_unknown` and STOP; `outcome_unknown` never auto-retried (prevents duplicate patches/moves/claims).
6. **Cancellation**: stops ACTIVE work - model calls are bound by finite read timeouts and the owning worker process is terminated (closing the httpx connection; Ollama's in-flight result is discarded, no model deleted); subprocesses run in their own process group (`start_new_session`, no shell) and get SIGTERM to the group, 10s grace, then SIGKILL; killed ops are recorded `outcome_unknown` (never "check failed"), re-run later as a new op; checkpoints never mark unverified work completed; path guard applies to cleanup.

### Exact check results (this milestone)
- `.venv/bin/python -m pytest -q`: 98 passed, 1 failed (only pre-existing `test_receipt_organizer.py::test_apply_refuses_name_collision`). 96 prior + 2 new (graph/responder) + updated truncation tests.
- New tests are deterministic; no live inference was needed for this milestone (previous live smoke evidence stands: classify 4.66s, assistant 13.34s truncated=True, coding 21.04s done=stop).
- `.venv/bin/python scripts/workflow.py validate`: passed. `git diff --check`: clean. HEAD unchanged; no commits.

### Changed paths (this milestone)
`local_models.py`, `specialist_routing.py`, `test_specialist_routing.py` (incomplete-result enforcement + tests); `docs/design/isolation-and-checkpoints.md` (NEW design doc), `docs/architecture.md`, `work/tasks/001-specialist-routing/design.md`, `README.md`, `work/active.yaml`, `handoff.md`, `review.md`. No receipt code, no dependency upgrades, no executor/sandbox code, no private data, no commits/pushes.

## Milestone: project organization (local_assistant package, CLI entries, test grouping)

Status: organization complete, behavior preserved. Executor, sandbox, and checkpoint code still NOT implemented. Repository stays at HEAD 20d10bc96bfb0475e3131aa7b263f2b158a03491 (no commits).

### Old -> new path mapping (moves + import/path updates only)
| Old path | New path |
|---|---|
| `local_models.py` | `local_assistant/core/models.py` |
| `specialist_routing.py` | `local_assistant/core/routing.py` |
| `receipt_conventions.py` | `local_assistant/receipts/conventions.py` |
| `receipt_organizer.py` | `local_assistant/receipts/organizer.py` |
| `receipt_profiles.py` | `local_assistant/receipts/profiles.py` |
| `vet_receipt_review.py` | `local_assistant/receipts/review.py` |
| `sync_receipt_overrides.py` | `local_assistant/receipts/sync_overrides.py` |
| `langgraphBasicChatBot.py` | `local_assistant/receipts/chatbot.py` |
| `manage_receipt_profiles.py` | `local_assistant/receipts/manage_profiles.py` |
| `scripts/workflow.py` logic | `local_assistant/cli/workflow.py` |
| `scripts/evaluate_models.py` logic | `local_assistant/cli/evaluate.py` |
| `test_local_models.py` | `tests/core/test_models.py` |
| `test_specialist_routing.py` | `tests/core/test_routing.py` |
| `test_receipt_organizer.py` | split into `tests/receipts/test_conventions.py`, `test_organizer.py`, `test_profiles.py`, `test_chatbot.py` |
| `test_vet_receipt_review.py` | split into `tests/receipts/test_review.py`, `test_sync_overrides.py`, `test_profiles.py`, `test_chatbot.py` |

### New entry points and preserved launchers
- New CLI entry modules: `local_assistant/cli/{chat,specialist,manage_profiles,sync_overrides,workflow,evaluate}.py`; run with `python -m local_assistant.cli.<name>`.
- Thin shims keep every documented launch command working unchanged: root `langgraphBasicChatBot.py`, `specialist_routing.py`, `sync_receipt_overrides.py`, `manage_receipt_profiles.py`, and `scripts/workflow.py` / `scripts/evaluate_models.py` (the scripts shims add the repository root to `sys.path` and delegate).
- `bash scripts/check.sh` is unchanged.

### Configuration-path resolution
`local_assistant/core/paths.py` provides `PROJECT_ROOT` and `data_path(name)`. The moved `__file__` users (`conventions.DEFAULT_CONVENTIONS_PATH`, `profiles.DEFAULT_REGISTRY_PATH`, `chatbot.RECEIPT_PROFILES_PATH`, `models.ROOT`, `cli.workflow.ROOT`) now resolve to the repository root, so `receipt_profiles.json`, `receipt_conventions.json`, and `config/` keep their established locations; private records were never read, moved, or copied.

### Config-validation consolidation
The duplicate `validate_config` from `scripts/workflow.py` was removed. `local_assistant/cli/workflow.py` now reuses the single validator `local_assistant.core.models.validate_role_config` through a small ValueError-compatible adapter (the documented `scripts/workflow.py validate` failure type/exit status is unchanged); `cli/evaluate.py` imports `ROOT, validate_config` from `cli.workflow`.

### Exact check results (this milestone)
- `.venv/bin/python -m pytest -q`: **98 passed, 1 failed** - the only failure is the known pre-existing receipt filename-collision test, now at `tests/receipts/test_organizer.py::test_apply_refuses_name_collision` (FileExistsError not raised, unchanged).
- `.venv/bin/python scripts/workflow.py validate`: passed. `.venv/bin/python -m local_assistant.cli.workflow validate`: passed.
- `scripts/evaluate_models.py --help`, `local_assistant.cli.{sync_overrides,manage_profiles} --help`: run OK.
- `git diff --check`: clean. HEAD unchanged; no commits/pushes. No private data accessed.

### Changed paths (this milestone)
`local_assistant/` (new package: core/paths.py + moved core/receipts/cli modules), `tests/` (new: conftest.py + component-grouped tests), root shims `langgraphBasicChatBot.py`, `specialist_routing.py`, `sync_receipt_overrides.py`, `manage_receipt_profiles.py`, `scripts/workflow.py`, `scripts/evaluate_models.py`, `README.md`, `AGENTS.md`, `docs/architecture.md`, `docs/design/isolation-and-checkpoints.md`, `evals/README.md`, `work/active.yaml`, `work/tasks/001-specialist-routing/handoff.md`, `review.md`. No receipt logic changed, no dependency upgrades, no executor/sandbox/checkpoint code, no private data, no commits/pushes.

## Next step
Owner review of the project-organization milestone (above) and the revised design ([docs/design/isolation-and-checkpoints.md](docs/design/isolation-and-checkpoints.md)) plus the incomplete-result tests. On acceptance, implement plan items 4-6 in this order: (1) controller/checkpoint + verified lock, (2) sanitized workspace snapshot + path guard, (3) allowlisted sandboxed checks (pytest/check) with operation states and reconciliation; generated-code execution stays disabled. Re-verify branch/HEAD/status first.
