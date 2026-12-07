# Design-only plan: one bounded execution-and-repair experiment

Status: **EXECUTED 2026-12-05; design text preserved.** The bounded run used
one saved response and one repair inference; see
`work/tasks/002-local-model-evaluation/execution_repair_recovery_handoff.md`
and `work/local/execution-repair/2026-12-04-cross-module/controller/report.json`
for outcomes. The design below is unchanged; it replaces the earlier proposal
to run a 14B comparison immediately.

## 1. Experiment choice

- **Incumbent model:** `qwen2.5-coder:7b`, the configured coding role in
  `config/model_roles.example.yaml`. It is an existing installed model, not a
  new or larger candidate.
- **Existing v3 task:** `coding_v3_cross_module_bug` from
  `evals/cases/coding_tasks_v3.json`, with fixtures in
  `evals/fixtures/coding_tasks_v3/cross_module_bug/`.
- **Saved first response:** the `qwen2.5-coder:7b` / task-1 record in
  `evals/results/local/coding_tasks_v3_packet.json` and `.md`.
- **Why this pair:** the saved first response is a clean execution failure: it
  calls `to_cents` but does not import it, so the proposed `report.py` raises
  `NameError` at runtime. This gives the repair step an actual diagnostic
  rather than a human hint. The single-file workspace also keeps the isolation
  and extraction surface small.
- **Not this experiment:** the `qwen3:8b` task-2 failure to implement
  `store.list_claims(status=None)` remains a separate task-contract failure
  recorded in the v3 review addendum. It is not reclassified as a runtime
  failure or folded into this task-1 result.

## 2. Isolation findings already on record

`docs/design/isolation-and-checkpoints.md` is design-only: the executor,
sandbox, and checkpoint/controller code are **not implemented**, and
generated-code execution remains disabled until the design is accepted and
implemented. Relevant findings:

- Any repository-code execution, including generated code, must run inside a
  container-style sandbox: no network, minimal mounts, unprivileged user,
  resource limits, fixed argv, no shell/interpolation (sections 2 and 4).
- Controller state and worker workspace are separate trees. The worker may
  read/write only the workspace; the controller owns checks, records, and
  snapshots (section 4).
- Checks are the first sandboxed unit-test target, with a 120 s deadline and an
  output byte cap (section 2).
- Operation state and reconciliation normally require the full checkpoint
  machinery (sections 5-6). This experiment uses a deliberately smaller
  one-shot record, not a claim that the full controller exists.
- Maximum configured repair attempts are two; this experiment deliberately
  permits **at most one** (section 6 and `config/model_roles.example.yaml`).

The proposed workspace is a **fixture-only disposable copy**, not a full
repository worktree. That is a deliberate simplification for a three-file
synthetic task: it avoids mounting unrelated repository or private paths. The
controller/workspace split and path guard from the design still apply; this is
not a claim that the design's worktree/checkpoint implementation exists.

## 3. Disposable workspace

Root (git-ignored via `work/local/`):

```text
work/local/execution-repair/2026-12-04-cross-module/
  controller/
    checks/
      functional.py
      interface.py
      regression.py
      run_checks.py
    reference/
      money.py
      report.py
      app.py
    wrong/
      money.py
      report.py
      app.py
    manifest.json
    diagnostics/
    report.json
  workspace/
    money.py
    report.py
    app.py
```

Creation procedure (to be implemented later):

1. Copy only the three fixture files into `workspace/`; record SHA256 hashes and
   the fixture source in `controller/manifest.json`.
2. The controller applies only the declared model-owned file (`report.py`).
   The model has no direct filesystem or tool access; it returns text and the
   controller extracts, validates, and writes the file.
3. The workspace is disposable. After the report and hashes are saved, remove
   it. No repository file, receipt, profile, or private path is mounted.

## 4. Execution isolation mechanism

Use one Docker container per check run. Docker is available in the current WSL
environment (`docker info` reports server `29.6.1`), but the intended
`python:3.12-slim` image is **not currently present**; obtaining it is a
prerequisite, not part of this planning step.

Concrete command shape:

```text
docker run --rm
  --network none
  --read-only
  --user <host-uid>:<host-gid>
  --cap-drop ALL
  --security-opt no-new-privileges
  --pids-limit 64
  --memory 256m
  --cpus 1
  --tmpfs /tmp:rw,noexec,nosuid,size=64m
  --mount type=bind,src=<controller>/checks,dst=/checks,readonly
  --mount type=bind,src=<workspace>,dst=/workspace,readonly
  --workdir /workspace
  -e PYTHONDONTWRITEBYTECODE=1
  -e PYTHONPATH=/workspace
  python:3.12-slim
  python /checks/run_checks.py
```

The workspace is mounted read-only for checks because the controller writes the
candidate file before the container starts. The check source is mounted
read-only and is outside the model's write access. No network, shell, model
credentials, repository mount, or private directory is available to the
container. The model itself remains controller-side and is never run inside the
sandbox.

If Docker is not usable, `bubblewrap` is present and is the fallback design
(`--unshare-net`, `--unshare-pid`, read-only binds for `/usr`, `/lib`,
`/lib64`, the checks, and the workspace, tmpfs `/tmp`, no `/home`). It needs a
separate resource-limit decision because it does not provide Docker's cgroup
limits by itself. Do not assume either mechanism is isolated until a smoke test
of the actual command shows no network and no write access to controller paths.

## 5. Checks and how they are validated

All checks are controller-owned and read-only to the worker. None lives in
`workspace/`.

### Functional check

- Run `python app.py` in `/workspace`.
- Require exact stdout: `{'count': 2, 'total': '$49.75'}`.
- Run a second case with an empty charges list and require
  `{'count': 0, 'total': '$0.00'}` (this is the reviewer-only regression
  behavior from `coding_tasks_v3.md`).

### Interface check

- Import `report` from `/workspace` in a clean subprocess.
- Require `report.total_cents(charges)` and `report.build_report(charges)` to
  remain callable with the original one-argument form.
- Require `total_cents([]) == 0`, `build_report([]) ==
  {"count": 0, "total": "$0.00"}`, and `build_report(charges)` to return a dict
  with exactly the `count` and `total` keys.
- In the full implementation, also hash `money.py` and `app.py` and require
  both to equal the fixture manifest; the task allows changing only
  `report.py`.

### Regression/scope check

- Require `money.py` and `app.py` unchanged by SHA256.
- Require the original sample output to remain exact.
- Require empty-input behavior to remain `$0.00`.
- No float arithmetic is a code-review criterion; do not invent a runtime test
  that is not reliable.

### Check-validation baselines (before evaluating the saved response)

Run the same checks against two controller-owned workspaces:

1. **Known-good reference:** a hand-authored `report.py` that imports
   `to_cents` and converts each Decimal amount before summing. Expected: all
   checks pass.
2. **Deliberately incorrect solution:** a hardcoded `report.py` that returns
   the sample count/total but fails empty-input behavior. Expected: the sample
   functional check passes; the empty-input functional/regression check fails.
3. **Saved runtime failure:** the actual saved `qwen2.5-coder:7b` first
   response, applied to the same workspace. Expected: `NameError` on
   `to_cents`, so the functional check fails. This baseline is also the
   first-attempt evaluation, not a separate model call.

If the reference and wrong baselines do not produce the expected pass/fail
matrix, the experiment is blocked as a **check-validity failure**; it is not a
model failure.

## 6. Evaluation sequence

### 6.1 Saved first response (no inference)

1. Extract the single `report.py` payload from the saved packet record with a
   deterministic, fail-closed extractor. Record whether extraction succeeded;
   the saved response's filename/fence defect is an instruction-compliance
   fact, not a reason to rewrite the code.
2. Apply only the extracted `report.py` to `workspace/`; verify the workspace
   manifest and that `money.py`/`app.py` are still unchanged.
3. Run all checks in the container; save stdout, stderr, exit code, and
   sanitized diagnostics.
4. Record first-attempt success as **all checks pass**, separately from
   instruction compliance. No model call occurs in this step.

Expected first-attempt result: `NameError: name 'to_cents' is not defined`; the
saved response does not execute. If extraction/apply fails, record the
instruction/format failure and stop unless the owner authorizes a documented
normalization; do not silently reconstruct the response.

### 6.2 At most one repair attempt (one inference)

Only if the first attempt is executable and fails:

1. Build a bounded diagnostics packet from the actual first check run: failed
   check names, exit code, traceback/assertion, and relevant stdout/stderr.
   Keep it under a fixed byte cap and omit host paths and model identity.
2. Send one repair request using the existing `LocalSpecialistResponder` with
   the coding role and the same real settings (limit 1024, num_ctx 4096,
   temperature 0, think false, no tools). Include the original task prompt, the
   saved first response, and the actual diagnostics; request the complete
   corrected `report.py` only.
3. Apply the repair response to `workspace/`; run the same checks once.
4. Do not retry, repair a second time, or raise the output cap. If the repair
   response is truncated or unextractable, record that and stop.

If the first attempt passes all checks, no repair is attempted; report
`repair_attempted=false` and `repair_success=not_needed`.

## 7. Reporting contract

Keep raw saved/repair responses in the ignored local area; shared notes contain
only sanitized outcomes. The report must keep these separate:

- `first_attempt_success`: all checks pass on the saved response.
- `repair_attempted`: true/false.
- `repair_success`: all checks pass after the one repair, `not_attempted`, or
  `failed`.
- `instruction_compliance_first` and `instruction_compliance_repair`: allowed
  files only, complete file contents, filename/fence shape, no commentary, no
  sample output, no run claims.
- `elapsed_first_attempt_seconds`: apply + container checks (no inference).
- `elapsed_repair_inference_seconds`: the single repair call.
- `elapsed_repair_apply_checks_seconds`: apply + second container check.
- `elapsed_total_seconds`: the sum of the measured phases.
- Completion/truncation and available model metrics, reported separately from
  elapsed time.
- Failure categories: `apply_error`, `functional`, `interface`, `regression`,
  `instruction`, `truncated`, `inference_error`, or `check_validity`.

A code-correct repair can still fail instruction compliance; a formatting
defect can exist with no functional failure. Do not collapse these into one
score. No hardware recommendation follows from one experiment.

## 8. Bounds

- One incumbent model (`qwen2.5-coder:7b`).
- One existing task (`coding_v3_cross_module_bug`).
- One saved first response; no inference to recreate it.
- At most one repair inference and one post-repair check run.
- Preflight: one reference and one deliberately wrong workspace; the saved
  runtime-failure baseline is the first-attempt run.
- One container at a time; 120 s per check run; byte-capped output; no retries;
  no network; no downloads during the run; no generated-code execution outside
  the container.

## 9. Reuse versus smallest custom workflow

**Reuse the existing harness where it actually helps:**

- `local_assistant/evaluation/human_review.py` already captures a real
  `LocalSpecialistResponder` response with production prompts/settings,
  ignores private destination checks, verifies model digests, and records
  metrics. It is a single-turn capture and does not apply files, run checks,
  feed diagnostics, or perform a repair turn.
- `local_assistant/evaluation/harness.py` records production-path checks and
  metrics but deliberately does not persist raw responses or execute code.
- The existing `.venv`/pytest path is host-side dev verification, not the
  runtime sandbox; it is not automatically isolated.

**Smallest custom workflow:**

- One controller script that copies the fixture, applies the saved extraction,
  invokes `LocalSpecialistResponder` once for repair, runs one fixed container
  command per check phase, and writes the report.
- Reuse the existing `candidate_config`, `effective_settings`,
  `extract_ollama_metrics`, and `LocalSpecialistResponder` rather than adding a
  framework or a second model runtime.

**Recommendation:** reuse the existing responder/config/metric helpers and the
existing capture conventions, but use the small custom controller for
workspace/apply/check/repair orchestration. Reusing the capture harness alone
does not provide isolation or repair, and building the full controller is
larger than this experiment needs.

## 10. Unresolved prerequisites

These must be resolved before implementation or execution:

1. **Authorization:** generated-code execution is currently disabled; the
   owner must approve this as the bounded first sandboxed execution.
2. **Sandbox acceptance:** accept the container command and the fixture-only
   workspace simplification from the isolation design, or choose the bwrap
   fallback and its resource limits.
3. **Runtime image:** Docker daemon is available, but the `python:3.12-slim`
   image is not present; obtaining it later is a download/prerequisite, not
   part of this planning step.
4. **Check implementation:** the three check scripts, reference fixture,
   deliberately wrong fixture, manifest, and diagnostics cap are proposed but
   not written.
5. **Extraction rule:** define the exact fail-closed extractor for the saved
   response's filename/fence defect; decide whether a format failure blocks
   execution or is recorded separately.
6. **Task scope decision:** this plan uses task 1 and the configured coder. If
   the owner instead wants to validate the corrected task-2
   `store.list_claims(status=None)` contract failure, that is a separate
   interface-repair experiment, not this one.
7. **No hardware conclusion:** no VRAM, tokens/s, or larger-model requirement is
   inferred from this plan.
