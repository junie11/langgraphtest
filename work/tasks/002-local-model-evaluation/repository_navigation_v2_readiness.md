# Repository-navigation version 2 offline readiness

- Version 2 freeze SHA-256 `4e5c934edf225b4b21d97c8e664be496746d06b0228d514240165f264f2b52d2`
- Parent freeze SHA-256 `6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a`
- Context amendment 1 approval SHA-256 `454f213539a3e60c8d4e7f565280e36e62ecea59f52d071eed85d62e2acb75c2`

| Frozen request | Messages | Serialized bytes | Required under byte policy | Message SHA-256 |
|---|---:|---:|---:|---|
| Initial navigation | 2 | 3,027 | 3,475 | `b21034cbc2360a20d8a6bdb263eccb9e3249ade543ff26dc353484e1757928c0` |
| Eighth navigation, seven worst-search exchanges | 16 | 21,934 | 22,830 | `46059e8655601be3fab6e9dbd06bd65a4b6d478b27fee0ea1660ddd01f4a76a6` |
| A implementation | 2 | 4,508 | 5,852 | `e750a8eb28f62c0ec9aee5987d9211159c9786a022d3be7f63481518251997b2` |
| B implementation, all six sources | 2 | 4,942 | 6,286 | `7894d900b038bec48186d99526248e07f4a5e7e980e40c40c2fc42b89e2b59fb` |

The frozen-input checks verified the shared fixture, parent hashes, and
version 2 contract. The byte-policy vectors reproduced all four message
hashes. The scripted runtime used the approved context cap of 5,126 with
synthetic token counts. Both versions completed 16 navigation and four
implementation calls in the script. The sent messages matched the preflight
and journal hashes. Mock transport checked all four vectors for both models
with the same cap and the stage reserves. The experiment entry point refused
cross-version clearances, a missing amendment flag, and absent explicit
inference approval.

The review-a896b7e4 fixes restore the version 1 report fields and bind
version 2 to the approval hash named by its freeze. The matrix rejects a
missing amendment before any runtime work. Default-suite tests reject a
clearance with the right version and wrong freeze, exercise both versions'
readiness reports, and check that version 2 enforces the proposal bound.

The harness ran with Docker and pinned-model opt-ins disabled.

```sh
/home/j_cerasulo/projects/langgraphtest/.venv/bin/python -m pytest -q tests/evaluation && /home/j_cerasulo/projects/langgraphtest/.venv/bin/python scripts/workflow.py validate
```

```text
118 passed, 16 skipped, 28 errors in 1.65s
```

All 28 errors occurred in synthetic loopback fixture setup with
`PermissionError: [Errno 1] Operation not permitted`. The sandbox denied
socket creation and the escalation request failed. The chained validation
did not run. Running validation separately succeeded.

```text
Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.
```

The three repository-navigation test modules completed with
`103 passed, 16 skipped in 0.99s`. `git diff --check` exited 0 with no output.

## Not measured

- Real pinned-tokenizer counts for version 2 requests and the proposal-bound
  check with real counts. The default-suite synthetic audit exercises only
  the code path using constructed counts.
- Pinned manifest, template, and GGUF reading.
- Memory estimates from real model metadata.
- The exhaustive 64-subset audit.
- Byte-for-byte reproduction of version 1 `offline.json` and the amended
  clearance. This was not re-run because it needs the pinned model files.
- Runner-log suitability, live GPU memory, model residency, and runtime version.

## Commands for later approval only

After owner authorization, use the pinned model directory and runner log
with fresh runtime measurements. The two output directories are under the
repository's ignored evidence path.

```sh
mkdir -p work/local/repository-navigation/readiness
.venv/bin/python -m local_assistant.evaluation.repository_navigation.readiness \
  --contract-version 2 --context-amendment-1 \
  --model-root "$OLLAMA_MODELS" --runner-log "$OLLAMA_SERVER_LOG" \
  --gpu-free-mib "$GPU_FREE_MIB" --gpu-total-mib "$GPU_TOTAL_MIB" \
  --ollama-version "$OLLAMA_VERSION" --loaded-models "$OLLAMA_LOADED_MODELS" \
  > work/local/repository-navigation/readiness/v2-clearance.json
```

After separate run approval, use the SHA-256 of the approved clearance
file as `V2_CLEARANCE_SHA256`.

```sh
.venv/bin/python -m local_assistant.evaluation.repository_navigation.experiment \
  --contract-version 2 --context-amendment-1 \
  --model-root "$OLLAMA_MODELS" --runner-log "$OLLAMA_SERVER_LOG" \
  --readiness work/local/repository-navigation/readiness/v2-clearance.json \
  --readiness-sha256 "$V2_CLEARANCE_SHA256" \
  --output work/local/repository-navigation/scored/v2-run-001.json \
  --approve-inference
```

Offline verdict: version 2 is defined, built and validated offline, and is NOT yet cleared for a scored run. Remaining, both outside this work: owner approval of the version-2 contract and of a run, and a clearance generated against the version-2 freeze. Inference is not authorised.
