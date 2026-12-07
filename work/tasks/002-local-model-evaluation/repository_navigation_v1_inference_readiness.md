# Repository navigation v1 inference readiness

**No-go on the measured host.** Offline token accounting and fake transport
passed. Qwen3:8B exceeds the available GPU memory under the stated FP16,
single-sequence, all-GPU assumptions. The loaded runner's log format and
allocator behavior are still unverified. Inference has no authorization.

## Verified without loading a model

Both local Ollama manifest hashes match the frozen model digests. Both
template blobs match the hashes referenced by those manifests. The offline
audit reads only the GGUF metadata prefix to obtain the Qwen2 pre-tokenizer,
vocabulary, merges, token types, and model dimensions. It checks the model
blob's size against the manifest and records the prefix hash. It makes no
claim to have rehashed all tensor bytes.

The hash-pinned no-tools branch interpreter renders the Ollama template
logic for the frozen roles and assistant-generation suffix. Qwen3 appends
`/no_think` to the final user message and emits its empty thinking prefix.
Qwen2.5-Coder preserves the explicit coding system message and opens the
assistant turn. Template and rendered-vector hashes are in the evidence.
The local Qwen GPT-2 BPE pass uses the pinned merges and special-token
identities. These are offline counts for the selected branches and message
vectors. Live Ollama tokenizer and Go-template parity remain observable
only from the runtime, and the experiment still uses the frozen byte bound.

| Pinned model | Initial navigation | Largest eighth request | Curated A | All-Python B |
|---|---:|---:|---:|---:|
| Qwen3:8B | 654 | 4,966 | 962 | 1,050 |
| Qwen2.5-Coder:7B | 646 | 4,958 | 954 | 1,042 |
| Reserved output | 128 | 128 | 1,024 | 1,024 |

The highest offline total including reserve is 5,094 tokens. All rendered
vectors fit the serialized byte allowance with room to spare. The 22,830
cap and integer preflight policy are unchanged.

The real ChatOllama request builder was exercised through HTTPX
`MockTransport` for eight requests. Each had exact frozen messages,
`options.num_ctx=22830`, the stage's 128 or 1,024 `num_predict`,
temperature 0, thinking off, no tools, and keep-alive zero. Every fake
invocation made exactly one POST. This verifies what the client sends.

Evidence:
`work/local/repository-navigation/2026-12-06-task-tracker/readiness/offline.json`,
SHA-256 `d51a3df68ae18859c644a3e77591d0a3a5f07736dea26dd3b824d3ec610de850`.
The freeze manifest still hashes to
`6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a`.

## Memory estimate

Read-only telemetry reported an RTX 2000 Ada Laptop GPU with 8,188 MiB total
and 7,960 MiB free. The WSL host reported 14,911,604 KiB available RAM.
Free memory is a point-in-time observation.

KV calculation is `22,830 × layers × KV heads × (K dimension + V dimension)
× 2 bytes`, assuming FP16 K and V, one sequence, and all layers on one GPU.
K and V dimensions are 128 each. Qwen3 has 36 layers and 8 KV heads.
Qwen2.5-Coder has 28 layers and 4 KV heads. The weight estimate uses the
local GGUF size as a proxy. The estimate adds 768 MiB for graph, activation,
and batch working storage and a 512 MiB margin. These are planning allowances,
with no live allocator guarantee.

| Model | Weights MiB | KV MiB | Subtotal MiB | Estimated free VRAM required MiB | Result |
|---|---:|---:|---:|---:|---|
| Qwen3:8B | 4,983.3 | 3,210.5 | 8,193.8 | 9,473.8 | Exceeds total VRAM before allowances |
| Qwen2.5-Coder:7B | 4,466.1 | 1,248.5 | 5,714.6 | 6,994.6 | Fits the estimate, live feasibility unverified |

Do not turn the paired experiment into a one-model run or silently use CPU
offload, KV quantization, or a smaller context. Re-establish memory feasibility
for both pinned models on an appropriate host before seeking approval. This
estimate does not rule out all alternative runtime placements.

## Checks observable only during an authorized run

Use a dedicated per-run Ollama runner log under the ignored readiness directory.
Before starting, record the runtime version and verify it emits
`n_seq_max` and `n_ctx_per_seq` fields. For each scored generation the runner
records the log offset before sending the single request, then inspects the
newly appended bytes. It requires one sequence and a per-sequence allocation
of at least 22,830. The sent option remains exactly 22,830, even if the
allocator reports upward alignment. A missing field, clamping, or incompatible
log fails the arm and blocks subsequent calls. The check runs on the scored
calls themselves and adds no load or generation probe. Use one model at a
time with keep-alive zero. Correlate the dedicated logs and device telemetry
to the single request in flight. Runtime prompt counts, peak memory, and
placement are collected evidence only. They do not authorize further calls.

## Formatting and outcome accounting

The extractor accepts an allowed filename immediately before its Python block
or inside it, optionally with one nested Python opener in the recovery form.
Recovery removes just the wrapper and records violations. Recoverable prose,
inside-fence filenames, nested openers, and returned unchanged files fail
format independently of behavior. Unknown or duplicate paths, ambiguous
nesting, and incomplete or empty blocks reject extraction. The audit fixed
physical line splitting so LF and CRLF are preserved and Unicode line
separators in Python strings cannot masquerade as Markdown fence boundaries.
Recovered bodies are applied byte-for-byte. No repair, semantic edit, or
additional model call is involved.

| Outcome | Implementation completion | Grading |
|---|---|---|
| Preflight blocked or arm skipped after an infrastructure stop | No attempted call | Ungraded, no extraction |
| Generation transport failure or timeout | Attempted, incomplete | Ungraded, no extraction |
| Output-limit termination | Attempted, truncated | Partial response retained, ungraded |
| Natural completion with invalid extraction | Attempted, completed | Extraction rejected, behavior ungraded |
| Natural completion with candidate execution timeout | Attempted, completed | Candidate timeout, incomplete inventory and ungraded behavior |
| Completed grading | Attempted, completed | Behavior, format, inventory and combined verdict reported separately |

Always report implementation completion over **four planned arms** and
separately over actual implementation attempts. Zero attempts means the
attempted-call rate is undefined. Report graded arms and combined task
successes separately, with combined task success over four planned arms.
A complete result inventory may contain failed or blocked checks. It is not
proof that every requirement was verified. Navigation reports used decisions
out of **16 planned slots** separately. A natural early finish leaves unused
slots and triggers no padding calls.

## Exact command, for later approval only

Run from the repository root after verifying both models on a feasible host,
preparing a passing readiness gate with matching freeze hash and model digests,
and obtaining explicit inference approval:

```sh
.venv/bin/python -m local_assistant.evaluation.repository_navigation.experiment \
  --readiness work/local/repository-navigation/2026-12-06-task-tracker/readiness/run-001-approved.json \
  --runner-log work/local/repository-navigation/2026-12-06-task-tracker/readiness/runtime.log \
  --output work/local/repository-navigation/2026-12-06-task-tracker/scored/run-001.json \
  --approve-inference
```

The passing gate is intentionally absent. The command was tested with the
actual no-go `offline.json` in its place and returned exit 2,
`status=blocked`, `reason=readiness_gate`, `generation_calls=0`.
A complete experiment requires exactly four implementation calls across the
two frozen models and conditions. There are sixteen navigation slots, no
warm-ups, no extra generation probes, no retries, no repairs, and no fallbacks.
Task 2's original repair remains unsuccessful and its thirteen blocked
checks remain unverified.
