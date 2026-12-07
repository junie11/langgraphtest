# Isolation and checkpoint design (draft v0.2 - revised)

Status: **design only**. The executor, sandbox, and checkpoint/controller code
are NOT implemented. Generated-code execution remains disabled until this
design is accepted and implemented. This document supersedes the "State and
tools" sketch in docs/architecture.md.

---

## 1. Exact runtime failure behavior

Current behavior is implemented in `local_assistant/core/models.py` and
`local_assistant/core/routing.py` and covered by deterministic tests. The
controller (not yet built) must treat these as the only ways a stage can end.

| Condition | Detected by | Behavior now (implemented) | Controller rule |
|---|---|---|---|
| Connection failure (Ollama down/refused) | `httpx.ConnectError` via `model.invoke` / structured call | `InferenceError` raised, names route+model, no fallback, no retry; graph run fails visibly | Stage must be recorded `failed` (or `outcome_unknown` if the request may have reached the server); never `completed` |
| Read timeout (configured `read_timeout_seconds`, default 300) | `httpx.ReadTimeout` | Same as above: `InferenceError`, single request only (verified: no uncontrolled retry) | `outcome_unknown` if the server may have finished the work after we gave up; explicit reconcile before any retry |
| Malformed classification (invalid JSON, out-of-schema route, output truncated before JSON) | `OutputParserException` from structured output | `RoutingDecision(route="clarify")`; the user is asked a question; no specialist is invoked; no side effect | `clarify` is a terminal user interaction, not a stage `completed` and not a failure; classify-loop metrics count it as incomplete |
| Truncated specialist response (`done_reason="length"`) | `response_metadata.done_reason == "length"` | `IncompleteResultError` raised with `partial_reply` (truncated message preserved in the error); no retry | Must NOT be recorded as `completed`; owner decides: human-draft with explicit incomplete marker, or a bounded re-run as a new operation |

Rules that hold at every level:
- A run that ends in `InferenceError` or `IncompleteResultError` returns NO
  success state to the caller (LangGraph propagates the exception; no partial
  state is published).
- `clarify` never invokes tools, never writes files, and never records a
  completed stage.
- There is exactly one request per inference call; retries only happen as new
  explicit operations, never automatically.

Test evidence (deterministic, no inference): `tests/core/test_routing.py` and
`tests/core/test_models.py` - connector to `httpx.ReadTimeout` fires with
exactly one request; transport errors -> `InferenceError`; parse errors ->
`clarify` without invoking a specialist; truncated -> `IncompleteResultError`
with `partial_reply`; the graph propagates both error types.

---

## 2. Sandbox boundary: repository-code execution requires the sandbox

- ANY execution of repository code by the runtime - including `pytest`,
  `scripts/check.sh`, `python -m compileall`, or generated code - runs ONLY
  inside the sandbox (isolated workspace subprocess, no network, no personal
  mounts). The controller never executes repository code on the host, and the
  host process performs only non-executing actions: reading/writing
  checkpoints, diffing, and calling the hardened inference client.
- Dev-time verification (a human or external assistant running `.venv/bin/
  python -m pytest -q` in the repo during development) is NOT runtime code
  execution. It is upstream of the runtime and does not authorize runtime
  execution on the host.
- Until a container-style sandbox (no network, minimal mounts, unprivileged
  user, resource limits) exists, generated-code execution stays DISABLED.
  The sandboxed unit-tests path is the first implementation target because
  checks are the most common and highest-risk command.
- The sandbox provides: `pytest -q` with 120s deadline and output byte cap;
  `git diff --check`; `compileall` for the task workspace. Commands are fixed
  argv lists; no shell and no interpolation of model or user text.

---

## 3. Sanitized task-workspace snapshot

The controller must be able to reproduce the exact source state a task was
designed against, including pre-existing uncommitted work, WITHOUT copying
private configuration or records.

Layout (controller-owned, ignored area):

```
work/local/controller/<task>/
  checkpoint.json          # latest atomic checkpoint
  lock                    # verified-ownership lock (see section 5)
  operations/<op_id>.json # operation records (see section 6)
  snapshots/<snapshot_id>/ # sanitized snapshot
    manifest.json
    approved/             # approved uncommitted source changes as *.patch
    base_tree/            # pristine copy of tracked files at base commit? NO -
```

Snapshot creation rules:
1. The base tree is the git worktree at the recorded base commit (obtained by
   `git worktree add` / `git archive`), never a copy of the working tree.
2. Uncommitted changes are transferred as unified diffs produced by
   `git diff` and by `git diff --no-index` for untracked files, stored under
   `approved/`. Only paths on the explicit approved list are included:
   source files, tests, and docs that the task explicitly names or that are
   currently modified tracked source files under the repository root.
3. EXCLUDED by rule (deny-list, checked before hashing): `reports/`,
   `receipt_profiles.json`, `policy.*.json` (except `policy.example.json`),
   `config/model_roles.local.yaml`, `work/local/`, `evals/results/local/`,
   `.env*`, `__pycache__/`, `.pytest_cache/`, `.venv/`. If a denied path
   appears in `git status` or a patch, the snapshot FAILS and is not
   recorded; the controller never "best-effort skips" private data silently.
4. `manifest.json` records for each included path: path, source
   (tracked-modified / untracked-approved), sha256 of the approved content,
   and the patch id. Manifest is written before any patch is applied and
   re-verified after.
5. Restoring a snapshot = create worktree at base commit + apply
   `approved/*.patch` in order + verify hashes. The worktree is the worker
   workspace (section 4); the snapshot itself is never mutable by the worker.

---

## 4. Controller-owned state vs worker workspace

Two sibling trees, and the split is enforced by path rules, not by pids or
best practices:

```
work/local/<task>/
  controller/       # OWNED BY CONTROLLER: checkpoint.json, lock,
                    # operations/, snapshots/
    .lock           # exclusive create; see section 5
  workspace/        # OWNED BY CONTROLLER, USABLE BY WORKER:
                    # sanitized git worktree (base commit + approved patches)
```

Access rules (unambiguous):
- Controller may read/write `controller/` and `workspace/`.
- Worker (sandboxed subprocess) may read/write ONLY paths inside
  `workspace/`; its cwd is `workspace/`; its environment contains no
  credentials, no `OLLAMA_*` variables, no proxy variables, and no path to
  the controller area.
- The path guard resolves every path (`Path.resolve()`) and requires
  `is_relative_to(workspace)`; symlink escapes and `..` traversal are
  rejected. Tmp-dir writes (pytest caches) stay inside the workspace.
- The worker CANNOT read `checkpoint.json`, `lock`, `operations/`, or
  `snapshots/`; the controller CANNOT be influenced by worker output beyond
  captured stdout/stderr (byte-capped, sanitized before recording).
- Inference: the worker never calls the model; the controller calls the
  hardened client (loopback-only, `trust_env=False`, `follow_redirects=
  False`, finite timeouts). Model output is untrusted data, never
  instructions.

---

## 5. Lock recovery: verified ownership and liveness, not TTL alone

Lock file (`controller/.lock`) contents (JSON, written atomically):
`{schema, task, owner_token, hostname, pid, created_at, heartbeat_at,
lease_seconds, nonce}`.

Recovery rules (checked in order; TTL is a hint, never a verdict):
1. If no lock file -> acquire with a fresh `owner_token` (uuid) and a
   heartbeat thread updating `heartbeat_at` every `lease_seconds/3`.
2. If the lock exists and `hostname` matches this host AND `pid` is alive
   (verified via `os.kill(pid, 0)` and `/proc/<pid>` identity check) ->
   owner is LIVE: wait or abort, never steal.
3. If `hostname` matches and PID is dead (verified) -> the owner is gone;
   safety re-acquire is allowed ONLY after:
   a. the dead owner's operations are reconciled (section 6), and
   b. the new lock is created with a NEW `owner_token`, and
   c. the old lock's checksum/contents were unchanged since first read
   (compare-and-swap via `os.rename` on the temp file).
4. If `hostname` differs or identity cannot be verified (e.g., different
   machine, PID reused - check process start time too) -> DO NOT auto-recover;
   record `blocked: owner_unverifiable` in the checkpoint and require human
   intervention.
5. Stale heartbeat with a LIVE owner -> escalate: extend nothing; record
   `degraded_heartbeat` and keep waiting until `lease_seconds` expires; then
   treat per rules 2-4 (still never steal a live, verified owner).
6. There is no "TTL expiry = free to steal": TTL only gates when a dead or
   unreachable owner may be considered for recovery, and only after
   reconciliation.

---

## 6. Operation states and reconciliation

Every side effect (patch application, file move, command run, checkpoint
write-batch) is an operation with a unique id and one of five states:

```
prepared -> running -> completed
                  \-> failed
                  \-> outcome_unknown (interrupted while possibly applied)
```

- `prepared`: recorded BEFORE any side effect with input hash (exact argv /
  patch id / path), expected preconditions, and owner token. No side effect
  may begin unless its record is `prepared`.
- `running`: recorded immediately before the side effect starts, with
  started_at. Side effect executes only between `running` and a terminal
  state.
- `completed`: recorded after verification that the side effect really
  happened (e.g., patch applied and `git diff` matches expected; exit code /
  hash of check output recorded). Only `completed` ops are ever skipped on
  resume.
- `failed`: the action ran and definitively failed (nonzero exit, verification
  mismatch). Retrying is a NEW operation and only within the configured bound
  (max_repair_attempts = 2); attempts are counted in the checkpoint.
- `outcome_unknown`: the action may or may not have taken effect (kill during
  run, timeout on an API call, crash after `running`). NEVER auto-retried.

Reconciliation before ANY retry (resume procedure):
1. Load checkpoint; verify worktree HEAD/base and dirty inventory against
   `manifest.json`; mismatch -> abort with `mismatch`.
2. For each op:
   - `completed` -> skip (idempotency key).
   - `prepared` (never ran) -> discard record, re-prepare, then run.
   - `failed` -> new op if attempts remain, else `blocked`.
   - `running` with verified-live owner -> do not touch; wait or abort.
   - `running` with verified-dead owner -> determine the side effect's actual
     outcome deterministically (file exists with expected hash? command
     marker file? patch applies cleanly with `--check`?) and correct the
     state to `completed` or `failed`; if it cannot be determined, mark
     `outcome_unknown` and STOP - the owner decides (never guess-and-rerun,
     because that is how duplicate patches/moves/claims happen).
   - `outcome_unknown` -> STOP with explicit decision request.
3. Only after all ops are reconciled does the next stage begin.

Inference/classification stages never produce side effects, so they record
`completed` only for a classified route or a natural-stop specialist reply;
`clarify`/`failed`/`outcome_unknown` never count as progress.

---

## 7. Cancellation stops active work, not just the next stage

- Cancellation is cooperative AND forceful.
- Model calls: the controller wraps each inference call with a cancel token;
  cancellation triggers (a) setting a `cancel_requested` flag that the
  controller checks before each stage, and (b) terminating the in-flight call
  by killing the worker/session that owns it (the sandboxed process), which
  closes the httpx connection. The finite `read_timeout_seconds` guarantees
  the maximum wait is bounded even if termination is delayed. The local
  Ollama server keeps computing but its result is discarded; no model is
  deleted or unloaded by cancellation.
- Subprocesses (pytest/checks): launched via `subprocess.Popen` with
  `start_new_session=True` and no shell; cancellation sends SIGTERM to the
  whole process group, waits a 10s grace, then SIGKILLs the group. Pid
  collection is recorded: the operation becomes `running -> outcome_unknown`
  because a killed test run has no trustworthy verdict. A later resume
  re-runs it as a NEW operation (old one stays `outcome_unknown`, never "the
  check failed").
- Checkpoints: on cancellation, the controller writes a checkpoint with
  stage/cancel state; nothing is marked completed unless it was verified
  before the cancel arrived.
- No cancellation path may delete, move, or mutate receipt/private paths;
  the path guard applies to cancellation-side cleanup too.

---

## 8. Non-goals (unchanged)
No commits/pushes/auto-deploys, no model deletion, no browsing, no host
inference fallback, no file access outside approved scope, no
generated-code execution until the sandbox exists. Reviewer output cannot
expand authorization. Receipt behavior stays untouched and separately tested.
