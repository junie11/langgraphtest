# Repository navigation v1, context amendment 1: inference readiness

> **Update, 2026-12-07:** scored run 001 was approved and run. It spent 17
> calls and its report was lost to a summary defect. See "Scored run 001"
> below. No result exists and no further run is authorized.

**Offline verdict: go for separate inference approval. Inference is not
authorized.** The owner approved context amendment 1 on 2026-12-07 by proposal
SHA-256 `29fff7c9ff5b43cfdfe6269822b215eec230acd9cd139ff959ec033af1df716f`.
The approval covers the context contract only. No model was loaded and no
token was generated in preparing this report.

The parent freeze, the 22,830-token no-go evidence, and the proposal are
unchanged and remain historical records. The earlier readiness report
(`repository_navigation_v1_inference_readiness.md`) still describes the
parent contract and is superseded only for the context cap, memory estimate,
runner-log field, and execution command.

## Contract in force

| Item | Value |
|---|---|
| Parent freeze | `6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a` |
| Approved proposal | `29fff7c9ff5b43cfdfe6269822b215eec230acd9cd139ff959ec033af1df716f` |
| Approval record | `evals/fixtures/repository_navigation_v1/context_amendment_1.approved.json`, `454f213539a3e60c8d4e7f565280e36e62ecea59f52d071eed85d62e2acb75c2` |
| Shared `num_ctx` | 5,126 for both models, both arms, both stages |
| Accounting | Pinned offline rendering and GGUF BPE count, plus full output reserve, plus a 32-token parity allowance |
| Output reserves | 128 navigation, 1,024 implementation (unchanged) |
| Unchanged | Model identities and digests, prompts, fixture, reference, actions, scoring, 16 navigation slots, exactly four implementation calls, no retries, repairs, fallbacks, warm-ups, or probes |

The amendment is opt-in through `--context-amendment-1 --model-root`. Without
it the code applies the parent byte policy at 22,830, and the parent audit
still reproduces `offline.json` byte for byte
(`d51a3df68ae18859c644a3e77591d0a3a5f07736dea26dd3b824d3ec610de850`). The
exhaustive amendment audit also reproduces
(`b788b5ca886606889db2a6df0171a26187a9842a4bacf8dbfba1164fbaefd22d`). The
proposal pins the controller and memory-estimator sources as they were at
audit time; both files have since been edited for the amendment wiring, so
those two source hashes are historical and the reproduced outputs are the
current evidence.

## Verified without loading a model

Evidence:
`work/local/repository-navigation/2026-12-06-task-tracker/readiness/amendment-1-offline.json`,
SHA-256 `b89030ae91dddaa9ab556ac2d6d1c36dfb1fa34844eda8646ba5ed1f132bd593`.
All four gates passed: template, fake transport, memory, runner log.

**Token preflight.** Both installed manifests match the frozen digests and
both template blobs match their pins. Message bytes for all four vectors match
the parent freeze hashes.

| Pinned model | Vector | Prompt tokens | Required (prompt + 32 + reserve) | Slack under 5,126 |
|---|---|---:|---:|---:|
| Qwen3:8B | Initial navigation | 654 | 814 | 4,312 |
| Qwen3:8B | Eighth navigation | 4,966 | **5,126** | **0** |
| Qwen3:8B | A implementation | 962 | 2,018 | 3,108 |
| Qwen3:8B | B implementation, all six files | 1,050 | 2,106 | 3,020 |
| Qwen2.5-Coder:7B | Initial navigation | 646 | 806 | 4,320 |
| Qwen2.5-Coder:7B | Eighth navigation | 4,958 | 5,118 | 8 |
| Qwen2.5-Coder:7B | A implementation | 954 | 2,010 | 3,116 |
| Qwen2.5-Coder:7B | B implementation, all six files | 1,042 | 2,098 | 3,028 |

The audit asserts that each model's largest prompt-plus-reserve equals the
bound the approval was granted on (5,094 and 5,086). The cap has zero slack on
the attainable worst case by design.

**Wire settings.** Eight requests through the real ChatOllama request builder
over HTTPX `MockTransport` each carried `options.num_ctx=5126`, the stage's
128 or 1,024 `num_predict`, temperature 0, thinking off, no tools, keep-alive
zero, the exact frozen messages, and exactly one POST. The check now compares
against the contract value passed by the caller. The earlier form compared
the wire value to the configuration that produced it.

**Memory estimate.** Fresh read-only telemetry: RTX 2000 Ada laptop GPU,
8,188 MiB total, 7,960 MiB free, no model resident. Same assumptions as the
parent estimate: GGUF size as weight proxy, FP16 K and V, one full-length
sequence, all layers on the GPU, 768 MiB working allowance, 512 MiB margin.

| Model | Weights MiB | KV at 5,126 MiB | Required free MiB | Headroom MiB |
|---|---:|---:|---:|---:|
| Qwen3:8B | 4,983.3 | 720.8 | 6,984.1 | 975.9 |
| Qwen2.5-Coder:7B | 4,466.1 | 280.3 | 6,026.5 | 1,933.5 |

These are estimates. The free-memory figure is a point-in-time reading and
the gate also requires that no model is resident when it is taken. The
running server reports a quantized KV cache setting, which would make live KV
use smaller than this FP16 estimate. That setting was not changed.

**Runner log.** The runtime reports version 0.40.16 and one parallel
sequence. Its server log records the per-sequence context as `n_ctx_seq`, not
the `n_ctx_per_seq` named in the parent report. The scored-run parser accepts
either name. Readiness is established from the fields written by earlier
loads in that log, read with the same parser the scored run uses. Only those
fixed fields are extracted. The evidence stores a hash of the log path, not
the path.

## Enforcement during a scored run

Each of these stops further calls with no replacement call. One exception is
inherited from the parent contract: a navigation request that does not fit
ends navigation with `context_limit`, and the implementation call still runs
if its own request fits.

- The pinned manifest, template blob, or tokenizer metadata differs.
- The request does not fit the pinned template branch: first message system,
  last message user, strictly alternating turns, no tools.
- Offline prompt tokens plus 32 plus the reserve exceed 5,126.
- The runtime's reported prompt token count differs from the offline count by
  more than 32, or is absent.
- The live runtime version differs from the one the clearance recorded, or a
  model is still resident after a 60-second wait. Checked before every call,
  so no call is spent.
- The bytes the log gained during the call do not hold exactly one load
  record, or that record shows more than one sequence or a per-sequence
  context below 5,126. This is the truncation and clamp check.
- The log file is rotated, truncated, or rewritten in place during a call.
  The last 4,096 bytes before the call are compared afterwards.
- The implementation request the responder assembled differs from the
  request that was preflighted.
- Generation ends for a reason other than a natural stop or the output limit.

**Defect fixed before this report.** The first amendment wiring passed
assistant turns to the token preflight under the client library's role name.
The pinned renderer rejects that role, so every navigation arm would have
stopped at its second decision. The request is now converted back to contract
roles, and a scripted test drives all twenty calls through the scored entry
path.

## Observable only during an authorized scored run

- Live template and tokenizer parity. The first scored call is the first
  comparison of the runtime prompt count against the offline count.
- The effective per-sequence context the runner allocates at 5,126,
  including any upward alignment.
- Actual allocation, GPU placement, residency, and peak memory.
- That the log records a fresh load for every call with keep-alive zero.

No extra generation probe is planned for any of these.

## Open point for the owner

The parent report called for a dedicated per-run runner log. The clearance
here is bound to the runtime's ordinary server log instead, because producing
a dedicated log means restarting the runtime with redirected output. The
ordinary log is sufficient if nothing else uses the runtime during the run.
The check cannot tell whose load record it reads. Another client loading a
model mid-run with a smaller context or more sequences would stop the
experiment, and one with a context of at least 5,126 could stand in for a
scored call's missing record. If a dedicated log is preferred, restart the
runtime with its output redirected and rerun the offline audit against that
file, because the clearance is bound to the log path.

## Exact command, for later approval only

`OLLAMA_MODELS` is the local model directory and `OLLAMA_SERVER_LOG` is the
log file the clearance was bound to. Run from the repository root with
nothing else using the runtime:

```sh
.venv/bin/python -m local_assistant.evaluation.repository_navigation.experiment \
  --readiness work/local/repository-navigation/2026-12-06-task-tracker/readiness/amendment-1-offline.json \
  --runner-log "$OLLAMA_SERVER_LOG" \
  --readiness-sha256 b89030ae91dddaa9ab556ac2d6d1c36dfb1fa34844eda8646ba5ed1f132bd593 \
  --output work/local/repository-navigation/2026-12-06-task-tracker/scored/amendment-1-run-001.json \
  --context-amendment-1 --model-root "$OLLAMA_MODELS" \
  --approve-inference
```

The command names the evidence by hash, so an edited or regenerated
clearance file is refused. After approval and before any call, the entry
point re-reads the live runtime version, residency, and free GPU memory and
refuses to start if any differs from the clearance.

Gate behavior was checked without the approval flag and without any call:

| Invocation | Result |
|---|---|
| Amended clearance, amended path, approval flag withheld | Refused: explicit approval required. No output file |
| Parent no-go evidence on the amended path | `blocked`, `readiness_gate`, zero generation calls |
| Amended clearance on the parent 22,830 path | `blocked`, `readiness_gate`, zero generation calls |
| Amended clearance with the evidence hash omitted | `blocked`, `readiness_gate`, zero generation calls |

Memory should be re-read immediately before an approved run. If free VRAM has
dropped or a model is resident, regenerate the clearance first:

```sh
.venv/bin/python -m local_assistant.evaluation.repository_navigation.readiness \
  --model-root "$OLLAMA_MODELS" --context-amendment-1 --runner-log "$OLLAMA_SERVER_LOG" \
  --gpu-free-mib <free> --gpu-total-mib <total> --ollama-version <version> --loaded-models <count>
```

A complete experiment is exactly four implementation calls across the two
models and two conditions, with at most sixteen navigation calls. Outcome
accounting, denominators, and formatting recovery are unchanged from the
parent readiness report.

## Recorded validation

- `.venv/bin/python -m pytest -q tests/evaluation/test_repository_navigation.py tests/evaluation/test_repository_navigation_amendment.py -k 'not pinned_evaluator'`
  with `TASK_TRACKER_MODEL_ROOT` set: **53 passed**. This is the 36 parent
  tests plus 17 amendment tests. Without the variable the two tests that read
  pinned model metadata skip.
- `env TASK_TRACKER_DOCKER=1 ... -k pinned_evaluator`: **13 passed**.
- `.venv/bin/python -m pytest -q tests`: **198 passed, 15 opt-in skips, 1
  failed**. The failure is the known
  `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`. The
  suite is not green.
- Workflow validation and `git diff --check` passed. HEAD is unchanged at
  `20d10bc96bfb0475e3131aa7b263f2b158a03491`.

Changed paths for this milestone: new
`evals/fixtures/repository_navigation_v1/context_amendment_1.approved.json`,
new `local_assistant/evaluation/repository_navigation/context_amendment.py`,
modified `controller.py`, `experiment.py`, and `readiness.py` in that
package, modified `tests/evaluation/test_repository_navigation.py`, new
`tests/evaluation/test_repository_navigation_amendment.py`, new ignored
evidence `readiness/amendment-1-offline.json`, this report, a status note in
`repository_navigation_v1_context_amendment_1.md`, `handoff.md`, and
`work/active.yaml`.

## Independent review and follow-up

A second development assistant reviewed the wiring read-only and found the
role mapping, request parity, parent-path separation, gate logic, and the
zero-slack boundary correct. It recommended blocking the run on two gate
issues. All its findings and their disposition:

| Finding | Disposition |
|---|---|
| 1. Live runtime version not re-checked at entry. The runtime's application log shows a newer version waiting to install, so a restart would change the runtime under an unchanged clearance. | **Fixed.** Version is re-read at entry and before every call. A mismatch spends no call. |
| 2. Log records not attributable to a scored call. | **Reduced, not eliminated.** The runtime must be idle before each call, so the call must load afresh, and the new bytes must hold exactly one load record. All 223 earlier loads in the log wrote exactly one. A second client that loads a model between the idle check and the call would produce a second record and stop the run. The record still carries no request identifier. |
| 3. A failing preflight discarded all arms and telemetry. | **Fixed.** It now ends that arm as infrastructure-incomplete and keeps earlier arms, telemetry, and the summary. A failed preflight is not counted as a navigation decision. |
| 4. The offline "go" is a snapshot, and the clearance file was not hash-verified. | **Partly fixed.** The clearance is bound by hash, and version, residency, and free memory are re-read at entry. Whether the runtime honors 5,126 rather than clamping is still first seen on the first scored call. Earlier loads in this log allocated the context their requests asked for (4,096) while the server default was 16,384, which supports but does not prove that the requested value is honored. |
| 5. Rotation guard incomplete for copy-and-truncate. | **Fixed for a rewritten prefix.** The bytes before the call offset are compared after the call. Filesystem caching through the Windows mount is not testable offline. |
| 6. Completion over attempted calls had a zero denominator. | **Fixed.** The value is null when there were no attempts. A setup failure before a request is sent is still, by design, not an attempt. |
| 7. Tests could not catch findings 1 to 5. | **Partly fixed.** Six tests were added: second load record, in-place log rewrite, changed runtime version, resident model, failing preflight, and the live entry gate. The scripted run now also asserts that the responder's request equals the preflighted request. Real client, reload, and log-flush behavior remain untestable without a model. |
| 8. Report wording on navigation preflight. | **Fixed** above. |

These changes were made after that review and have not themselves been
independently reviewed. While exercising the new entry gate against the live
runtime, the first version of the memory check was found to count reserved
GPU memory as free (8,188 MiB reported against 7,960 MiB actually free); it
now reads free memory directly.

The clearance evidence is unchanged and regenerating it reproduces the same
hash. Current source hashes: `controller.py`
`c8d1e37614ad3f9888516796d968a50c3aace950b7d63edd57ab0e7bdb7b7912`,
`experiment.py`
`2d50a6770fdf021c5f377b4bb38391d200441f1c0d0bc1115ae0762291671c6b`.

## Scored run 001 (2026-12-07) - calls spent, report lost; no result

The owner approved the scored run and accepted the ordinary runtime log. The
run was started once with the command above.

**Outcome: no usable result.** The run made 17 model calls and all runtime
checks held, but the final summary raised `KeyError` and the entry point
wrote only `{"status": "blocked", "reason": "KeyError"}`. Every reply,
navigation ledger, and grade was discarded. The output is preserved as
written: `scored/amendment-1-run-001.json`, SHA-256
`f21f01a2255df4e72b142907ce28d5d0c58a61172b8c746e48709c378f8aa19c`.

**Cause.** When the extractor rejects a reply, the grader returned a result
with no `combined` verdict, and the completion summary indexed that key.
Because the failure came only after all four arms had run, at least one
reply was rejected by the extractor. Which one, and why, is not recoverable.
The defect predates the amendment. The scripted tests replaced the grader
with a stub, so nothing exercised a rejected reply through the summary, and
the independent review did not flag it. Its finding about a late exception
discarding the report described this class of loss; the earlier follow-up
closed the preflight paths only.

**What the runtime log does establish** (fixed runtime fields only; the log
holds no prompt or reply text):

| Arm | Calls | Prompt tokens, implementation | Generated tokens, implementation |
|---|---|---:|---:|
| Qwen3:8B, A | 1 implementation | 962 | 292 |
| Qwen3:8B, B | 5 navigation, 1 implementation | 733 | 217 |
| Qwen2.5-Coder:7B, A | 1 implementation | 954 | 247 |
| Qwen2.5-Coder:7B, B | 8 navigation, 1 implementation | 725 | 246 |

- The runtime allocated a per-sequence context of 5,376 for every call,
  above the requested 5,126, with one sequence. No call was truncated.
- Runtime prompt counts equalled the offline counts exactly where the offline
  value is known: 962 and 954 for the curated A requests, 654 and 646 for the
  first navigation requests.
- Each call loaded its model afresh and wrote exactly one load record.
- No implementation reply reached the 1,024-token limit.
- Both B implementation prompts were smaller than the curated A prompts, so
  each model read fewer files than the curated set before implementing.
- Qwen3 ended navigation after five decisions; Qwen2.5-Coder used all eight.

These are observations about the runtime and prompt sizes. They are not
task results: no pass, fail, or format verdict exists for any arm.

**Fixed after the run, without inference.** The rejected-extraction result
now carries a verdict; the summary tolerates a missing one; any grader fault
is recorded on its arm; the arms are written to a sidecar file after each
arm; and a late failure keeps the arms in the report. Four regression tests
cover these, one of which runs the real grader on unusable replies through
the scored entry path.

**Status.** Run 001 is spent. A further run would be a second run of the
same frozen matrix and needs its own owner approval. It would use a new
output name, since the entry point refuses to overwrite. Inference is not
authorized.

Task 2's original repair remains unsuccessful and its thirteen blocked checks
remain unverified. Apart from the 17 calls of scored run 001, no inference, model loading, downloads, production-router
changes, commits, or pushes occurred.
