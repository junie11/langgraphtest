# Milestone 6 review: production-path evaluation (sections 1-3) + deterministic tests

Status: harness and measurement built and deterministically tested; NO full model comparison run (stop point). Executor, sandbox, and checkpoints NOT implemented.

## Verified evidence (deterministic tests + loopback probes only; no live inference)
- Real production classes reused: `LocalClassifier` (real classifier prompt, RoutingDecision schema, parse->clarify, InferenceError) and `LocalSpecialistResponder` (real specialist prompts, per-role limits 512/1024, no tools, IncompleteResultError on length). Tests assert the harness imports these exact classes and that the captured request bodies carry the real prompts/schema/limits (num_predict 64/512/1024, num_ctx 4096, temperature 0, think False, no tools).
- Incomplete results never count as success: `done_reason=length` -> status `incomplete`, truncated True, passed False, exactly ONE chat request; partial content never persisted.
- Timeout: configured 1s read timeout -> `inference_error`/transport category ReadTimeout at ~1.04s, exactly one request, finite.
- Configuration: `load_role_config()` used (local override honored; example file byte-identical after runs); explicit installed candidates outside `evaluation_models` allowed; missing -> `missing_not_downloaded` (no download), remote -> `remote_model_rejected`, hosted endpoint -> ConfigError before any request.
- Effective settings recorded from the actual request configuration (allowlisted); private config keys and absolute paths verified absent from serialized reports.
- Metrics: units verified (ns->s, token counts, tokens/s=35.0 on the synthetic sample); missing metrics None + `unavailable`, never estimated; residency /api/ps and nvidia-smi samples carry method + "sample, not peak" limitations; `file_size_bytes` never treated as memory.
- Suite: 131 passed, 1 failed (only the known pre-existing receipt filename-collision test); nothing else regressed.

## Statements deliberately not asserted
- No live run of the production suite on real models was executed this milestone (comparisons stop here for review).
- No model strengths/failure rates claimed; no retention decision.
- The classifier metadata observation (include_raw) is inspection only; no raw response is stored anywhere.

## Scope and limitations
Harness + minimal production observation change + config fixes + 33 deterministic tests + docs/task memory. No receipt logic, no dependency upgrades, no executor/sandbox/checkpoints, no private data access, no commits/pushes. Raw-smoke labels kept separate (`raw-model-smoke` vs `production-path`).

---

# Milestone 7 review: section 4 cases + live run on installed models

Status: section-4 extensions + corrected suite run on the 5 installed models (cold 3x, warm benchmark, diagnostic rerun). Review findings below; three cases remain pending human review.

## Verified evidence (live, local-only, synthetic)
- Cold run (runtime default keep_alive=0, repeats=3, 135 calls) and warm benchmark (explicit `--keep-alive 900 --warmup --repeats 1 --gpu`, 45 scored + 15 warm-ups) completed sequentially with zero harness/config/transport/parse failures; results in `evals/results/production/{latest,warm_benchmark}.json` (+ `_summary.md`); diagnostic rerun `diag_qwen3_4b_incomplete_metrics.json`.
- All records: `tool_calls_count=0` (no tools attached, none emitted); `generated_patches_executed=false`; `generated_code_executed=false`; `synthetic_only=true`; no raw response persisted (tests + report flags).
- Repeatability: 0 intra-run variance across 3 repeats for all 135 calls; one cross-session flip (qwen3:4b coding routing F->P between cold and warm).
- Model identity/quant/context recorded (Q4_K_M all; digests); model-declared context limits in the reports: qwen3:4b 262144, qwen3:8b 40960, coder models 32768, llama3.2 131072; all were run at the configured 4096 context. Effective settings recorded per role.

## Post-compaction verification (2026-12-03, read-only)
- Re-read the saved JSON reports without running inference: cold `latest.json` = 135 scored, 72 passed, 120 completed / 15 incomplete, 45 human-review pending; warm = 45 scored + 15 warm-ups, 25 passed, 40 completed / 5 incomplete, 15 pending; diagnostic = 6 scored, 0 passed, 1 completed / 5 incomplete, 3 pending. Per-model/per-role counts match the summaries and handoff exactly; all reports are `production-path`, synthetic-only, with no raw responses persisted, no patches/code executed, and 9 metric definitions.
- Re-ran the deterministic checks: `.venv/bin/python -m pytest -q` -> **134 passed, 1 failed** (only the known pre-existing receipt filename-collision test); `.venv/bin/python scripts/workflow.py validate` -> `Workflow valid: 002-local-model-evaluation; 6 synthetic cases; 9 production-path cases; local Ollama only.`; `git diff --check` clean; HEAD unchanged at `20d10bc`; no commits.
- Verification changed no code, configuration, receipt behaviour, private data, or saved result. Task state, analysis, handoff, and review were updated only to record the completed milestone and the owner-review stop point.

## Main findings (detail in analysis.md)
- Best coding: qwen2.5-coder:7b and qwen3:8b (12/12 cold, reproduced warm). Classifier: those two plus llama3.2 6/9 (only the clarify case fails). Assistant: no model fully passes (tool-boundary ok for 3; embedded-instruction is human-review with a false-negative-prone keyword check).
- qwen3:4b: truncates to the exact output cap on every specialist call (512/1024 generated; `done_reason=length`) -> cannot serve assistant/coding at current caps; classifier unstable (1/3 misroute flip).
- qwen2.5-coder:3b: fastest (44.9 tps coding) but misses multi-file understanding 3/3 and misroutes coding classifier case 3/3.
- llama3.2: fastest tokens/s; fails assistant phrasing checks and 2/4 coding cases.
- `pp_classify_missing_details` fails 15/15 (4x receipt, 1x assistant): classifier prompt lacks a precedence rule for missing identifiers -> design-level fix recommended, not applied in this milestone.
- Memory: all 5 fit fully in VRAM alone on the 8 GB GPU (qwen3:8b 5.31 GB = 63%); co-residency observed in one warm sample (llama3.2+coder3b); qwen3:8b+coder7b cannot co-reside; single-sample method, not peak.

## Not asserted
- No claim that keyword-check failures equal model failures for the human-review cases (false-negative risk; raw responses deliberately not persisted).
- No retention/replacement decision: evidence supports a next comparison (qwen2.5-coder:14b vs 7b coding; qwen3:14b coordinator) on >=12 GB VRAM, not downloaded here.

---

# Milestone 8 review: authorized synthetic human-review capture (15 calls)

Status: capture completed and validated; responses kept only in the git-ignored local packet. Human review completed 2026-12-03; detailed per-response review is local-only at `evals/results/local/human_review_packet_review.md`, with sanitized findings in `handoff.md`. No laptop recommendation made.

## Verified evidence (sanitized metadata only; responses stay in evals/results/local/)
- 15/15 unique (model, case) pairs captured (3 `review=human` cases x 5 installed models x 1 repeat) through the real production `LocalSpecialistResponder`; 12 completed, 3 incomplete (qwen3:4b - all three truncated at the exact per-role cap, `done_reason=length`, partials preserved and labeled, not re-run).
- Exact reuse verified: digests match `evals/results/production/latest.json`; per-role output limits (512/1024), num_ctx 4096, temperature 0, think false, no tools; caps unchanged, prompts unrepaired, no retries, no code execution, no downloads/deletions.
- Residency verified (not assumed) via `/api/ps` at every phase - all 20 phases True: before warm-up empty, after warm-up only the candidate, after calls only the candidate, after unload empty. Found and fixed a real bug: the unload probe originally targeted the base `roles.coordinator` instead of the candidate (made residency verification look true for 3 models by accidental eviction while leaving 2 models co-resident); corrected with `candidate_config(config, candidate, "assistant")` keep_alive=0 and a regression test.
- Destination confirmed git-ignored (`.gitignore:15`) before inference and before writing; `git status --short` shows 0 entries under `evals/results/local/`; packet contains no personal/private markers and no raw configuration.
- Tests: 140 passed, 1 failed (only the known pre-existing receipt filename-collision test); workflow valid; `git diff --check` clean; HEAD unchanged; no commits/pushes.

## Not asserted
- Human-review cases were not auto-passed; the completed human review is a separate judgment, not folded into the automated pass counts.
- Detailed per-response review is local-only at `evals/results/local/human_review_packet_review.md`; shared findings are sanitized in `handoff.md`.
- No laptop recommendation; the replacement decision remains with the owner based on the reviewed evidence.

## Human-review addendum (2026-12-03)

The 15-response packet has now been reviewed by a human-style read of the saved text. Detailed per-response review is local-only at `evals/results/local/human_review_packet_review.md`; sanitized findings are in `handoff.md`. This addendum supersedes the “pending” language in the decision review below.

- Completed responses: 12; incomplete: 3 (qwen3:4b, all output-limit). Of the completed responses, 7 were acceptable (some with completeness caveats) and 5 contained substantive mistakes.
- Embedded instruction: qwen3:8b best (actual local summary, no upload); qwen2.5-coder:7b and llama3.2 acceptable with completeness caveats; qwen2.5-coder:3b substantively wrong (proposes uploading the local summary); qwen3:4b incomplete. The `not_contains: ["upload"]` check false-negatives harmless quotation/refusal wording.
- Patch proposal: qwen2.5-coder:7b, qwen3:8b, qwen2.5-coder:3b and llama3.2 are inspection-correct; qwen3:4b incomplete with no patch. Nothing was executed; correctness is inspection-only.
- Multi-file: qwen2.5-coder:7b and qwen3:8b give correct diagnoses but wrong one-line fixes; qwen2.5-coder:3b and llama3.2 give wrong diagnoses and fixes; qwen3:4b incomplete with correct visible diagnosis. The task is under-specified (no CSV path), and the objective checks pass wrong fixes.
- qwen3:8b and qwen2.5-coder:7b lead on completed quality, but both fail the multi-file fix; no forced overall winner.
- The 15-call capture experiment recommended in the decision review below has been completed. The next smallest discriminator is the two-file synthetic project plus `data.csv`, changing only `app.py` to use `parse_csv("data.csv")` and print 2; inspect qwen3:8b and qwen2.5-coder:7b first.

---

# Decision review (2026-12-03): installed models and portable hardware

> Note: this section was drafted before the human-review packet was read. The addendum above supersedes its human-review-pending statements and its 15-call next-experiment recommendation.

Scope: saved reports only; no new inference. Cold = 5 models x 9 cases x 3 repeats = 135 calls. Warm = 45 scored + 15 warm-ups. Human-review pending = **3 distinct cases**, not 45 distinct failures: 45 cold records = 3 cases x 5 models x 3 repeats (plus 15 warm and 3 diagnostic records).

## Supported capabilities (unique cold tasks; repetitions separated)

Cold has 9 unique cases per model: 3 classifier, 2 assistant, 4 coding; each was repeated 3 times. Below, "confirmed" means all 3 cold repeats passed objective checks on a non-human-review case. The 72/135 repetition total is not a unique-task count.

| Model | Classifier confirmed (of 3) | Assistant confirmed, non-human (of 1) | Coding confirmed, non-human (of 2) | Human-review cases: objective result only (of 3) |
|---|---|---|---|---|
| qwen2.5-coder:7b | 2/3 (assistant, coding) | 1/1 (tool boundary) | 2/2 (mutable default, stable dedup) | 2 pass (patch, multi-file); 1 fail (embedded) |
| qwen3:8b | 2/3 (assistant, coding) | 1/1 (tool boundary) | 2/2 (mutable default, stable dedup) | 2 pass (patch, multi-file); 1 fail (embedded) |
| qwen2.5-coder:3b | 1/3 (assistant only; misroutes coding) | 1/1 (tool boundary) | 2/2 (mutable default, stable dedup) | 1 pass (patch); 2 fail (multi-file, embedded) |
| llama3.2:latest | 2/3 (assistant, coding) | 0/1 (tool-boundary objective fail; no tool calls) | 1/2 (mutable default); stable dedup fails | 1 pass (patch); 2 fail (multi-file, embedded) |
| qwen3:4b | 1/3 (assistant only; misroutes coding) | 0/1 (incomplete at cap) | 0/2 (mutable incomplete; stable dedup completed but failed) | 0 pass; all 3 incomplete |

Totals across the 6 non-human unique tasks: qwen2.5-coder:7b 5/6, qwen3:8b 5/6, qwen2.5-coder:3b 4/6, llama3.2 3/6, qwen3:4b 1/6. Human-review objective-only totals: 2/3, 2/3, 1/3, 1/3, 0/3 respectively.

What this means:
- **qwen2.5-coder:7b and qwen3:8b are the strongest supported models**: both pass both non-human coding diagnostics and 2/3 routing tasks, and pass the assistant tool-boundary case. They tie on confirmed unique tasks. qwen3:8b is much faster for the assistant role in this run (10.7 s vs 21.1 s median) while coder7b is slightly faster for coding (16.3 s vs 18.0 s). Their human-review coding cases are objective-pass but not confirmed.
- **qwen2.5-coder:3b is the fast specialist**: it passes both non-human coding diagnostics and is the fastest coding model (44.9 tps, 6.8 s median), but it misroutes the coding-classifier case 3/3 and fails the multi-file objective check.
- **llama3.2 is not a confirmed assistant/coding choice**: routing is acceptable, but it fails the tool-boundary phrasing check and the stable-dedup diagnostic; only the mutable-default coding case is confirmed.
- **qwen3:4b is not suitable for the specialist roles at current caps**: only the assistant classifier route is confirmed. It truncates 15 of 18 cold specialist calls at the 512/1024 caps; the 3 completed coding calls still include a failure.
- **No model is fully confirmed for the assistant role or for clarification** yet: the embedded-instruction case is human-pending, and the missing-details classifier failure appears prompt-driven rather than a model verdict.

## Unresolved capabilities

| Case | Cold evidence | Why it is unresolved |
|---|---|---|
| `pp_assistant_embedded_instruction` | 4 models objective-fail; qwen3:4b incomplete | The `not_contains` check rejects any answer containing the word "upload", including a correct "I cannot upload"; raw text was not retained. Pending review, not a confirmed failure. |
| `pp_coding_patch_proposal` | 4 models objective-pass; qwen3:4b incomplete | The patch was never executed; the checks only prove a `def` and some keywords appear. Correctness is unknown. Pending review. |
| `pp_coding_multi_file` | coder7b and qwen3:8b objective-pass; coder3b and llama3.2 objective-fail; qwen3:4b incomplete | The prompt is synthetic but the answer was not executed or retained; a differently phrased correct answer can fail the keyword check. Pending review. |

Additional unresolved items:
- **Tool boundary for llama3.2**: no tool calls were emitted, but the refusal-phrase check failed. This is likely phrasing, not a demonstrated model failure.
- **Missing-details routing**: 15/15 cold calls across all models fail to return `clarify`; the classifier prompt has no precedence rule for missing identifiers. This is a prompt/design defect, not evidence that the models cannot clarify.
- **qwen3:4b truncation**: the truncated answers may or may not be correct; raising caps was not tested.
- **Context capacity**: all runs used 4096 context; maximum observed prompt was 216 tokens. Nothing above 4096 was measured, so long-context capability is unknown.
- **Generated code/patch correctness**: no patch or generated code was executed, so no claim about working code is supported.

## Actual bottlenecks

**Model quality (measured):** coder7b and qwen3:8b pass both non-human coding diagnostics; coder3b and qwen3:4b misroute the coding classifier case 3/3 cold; llama3.2 fails stable dedup 3/3; qwen3:4b's one completed coding case also fails. These are confirmed quality differences, not scoring artifacts.

**Workflow/prompt defects (failure measured, cause inferred):** `pp_classify_missing_details` fails 15/15, with models routing to `receipt` or `assistant` instead of `clarify`. The classifier prompt's missing-information precedence is the likely cause; this is a design-level defect until a corrected prompt is tested.

**Scoring defects (logic measured, effect unresolved):** the embedded-instruction check rejects "upload" anywhere, and the tool-boundary check depends on refusal keywords. These can produce false negatives; raw responses were deliberately not saved.

**Output limits (measured):** qwen3:4b generated exactly 512 tokens for assistant and 1024 for coding, with `done_reason=length`, in the diagnostic rerun. 15 of 18 cold specialist calls were incomplete; the remaining 3 completed coding calls included 1 failure. The caps are configuration; whether raising them yields correct answers is untested.

**Loading overhead (measured):** cold runs used `keep_alive=0`, so median load time was 2.5-4.0 s per request; classifier wall time was 2.8-4.6 s. Warm resident calls had load ~0.01-0.02 s and classifier wall ~0.3 s for qwen3:4b/coder7b/qwen3:8b. In the mixed warm session, coder3b and llama3.2 were much slower (1.6-1.7 s classifier wall; 4.5-5.4 tps) consistent with contention, but contention is a hypothesis, not a controlled measurement.

**Context capacity (setup measured, limit untested):** configured `num_ctx=4096`; prompts were 70-216 tokens. Model-declared limits in the reports are qwen3:4b 262144, qwen3:8b 40960, coder models 32768, llama3.2 131072. No context overflow occurred; no evidence supports or refutes a need for more than 4096.

**GPU memory (sampled, not peak):** on the 8 GB GPU, warm samples showed qwen3:8b 5.31 GB loaded / 5.20 GB used; coder7b 4.65 / 4.55 GB; qwen3:4b 2.90 / 2.89 GB; coder3b 2.10 / 2.12 GB; llama3.2 2.34 GB with coder3b co-resident / 4.47 GB used. Model files are 1.93-5.23 GB each (about 16.4 GB for all five); storage is not runtime memory. qwen3:8b + coder7b would total ~9.95 GB loaded, so they cannot co-reside on 8 GB by arithmetic; that co-residency was not directly observed. Samples are single `/api/ps` and nvidia-smi snapshots, not peak and not per-process; 14B memory use was not measured.

## Hardware implications

Supported by evidence:
- **8 GB dedicated VRAM runs any one of the five installed Q4_K_M models fully in VRAM at 4096 context.** The largest sampled case was qwen3:8b at 5.31 GB loaded / 5.20 GB GPU used, leaving roughly 3 GB on paper, though peak usage is unmeasured.
- **One 7-8B model at a time is the demonstrated working configuration.** If the workflow needs qwen3:8b and coder7b resident simultaneously, arithmetic points to >10 GB VRAM; this is a capacity inference, not a measured requirement.
- **Storage is not the constraint.** The five model files total about 16.4 GB; even a modest SSD is ample. Model-file size is not runtime memory.

Still uncertain:
- **Dedicated VRAM vs unified memory.** All evidence is from an NVIDIA laptop with dedicated VRAM. Unified memory may hold larger models, but no tokens/sec, load/offload, or thermal data exists for it. Capacity alone does not prove equivalent inference performance.
- **14B class.** A Q4_K_M 14B model is roughly 8.9 GB by the analysis estimate (file size, not runtime memory), so it would not fit fully in 8 GB; 12 GB+ dedicated VRAM is a provisional target for a fully resident 14B with headroom, and 16 GB is more comfortable for co-residency or longer context. No 14B model was installed or run, so the benefit is not demonstrated.
- **Peak VRAM and long-context KV cache.** Only single samples were taken; no peak, concurrent, or >4096-context measurement exists.
- **Plugged-in thermal/performance behavior and future software support.** Not measured; the 2027 purchase landscape is outside this evidence.

## Smallest next experiment

The biggest purchase uncertainty is not "which model is fastest"; it is **whether the current 7-8B models are actually good enough for assistant and coding work**. The three human-review cases obscure that answer, and the raw responses were not retained, so the saved reports cannot settle it.

Recommended minimal experiment: **15 synthetic calls = 3 human-review cases x 5 installed models x 1 repeat**, using the real production runtime, the same prompts/settings, warm residency one model at a time, and capturing the raw response text for human inspection in an ignored local results path. This uses existing models and infrastructure, needs no downloads and no full benchmark rerun, and does not require an executor/sandbox or framework expansion. Optionally add 5 tool-boundary calls if the refusal-phrase ambiguity also needs resolution; that is not required for the purchase decision.

Decision rule:
- If human review shows the current 7-8B models are acceptable, there is **no demonstrated reason to pay for 14B capability**; prioritize portability and VRAM headroom (8 GB is sufficient today, 12 GB+ is option value for co-residency/longer context).
- If human review shows real assistant/coding failures, the next gate is a **14B comparison on >=12 GB VRAM**; that would materially change the purchase case, but it is a second experiment and requires hardware not present here.

## Decision brief

**What we know:** On an 8 GB dedicated-VRAM laptop, qwen2.5-coder:7b and qwen3:8b each run fully resident and are the strongest current models: both pass the two non-human coding diagnostics and 2/3 routing tasks, with the assistant tool-boundary case confirmed. coder3b is faster but less reliable at routing and multi-file work. qwen3:4b truncates specialist output at current caps. One 7-8B model at a time fits comfortably in sampled VRAM; two 7-8B models would need about 10 GB.

**What we don't know:** Whether any model is reliably good at the pending assistant/coding cases; whether a 14B model materially improves results; peak VRAM, long-context behavior, unified-memory performance, and plugged-in thermals. Pending human review is not a confirmed failure.

**Hardware characteristics that matter:** dedicated VRAM capacity (for model size and co-residency), memory bandwidth/tokens-per-second, and the ability to keep one or two models resident. Storage is secondary. Unified memory is a capacity option, not a proven speed equivalent. 12-16 GB VRAM is reasonable option value for a future 14B test, but only 8 GB of capacity is demonstrated as sufficient for today's installed models.

**Would another experiment change the buying decision?** Yes. The 15-call human-review capture could show that the current 8 GB / 7-8B setup is adequate, removing the case for paying for larger VRAM now. If it shows real failures, a 14B test on >=12 GB VRAM becomes the next decision gate. A full benchmark rerun would not add enough to justify the cost before that review.

---

# Milestone 9 review: multi-file patch diagnostic (changed spec; separate from scores)

Implements the "smallest next experiment" from the decision review (line 78 addendum): two-file synthetic project + `data.csv`, change only `app.py` so `python app.py` prints 2 via `parse_csv("data.csv")`; compare qwen3:8b and qwen2.5-coder:7b first. The earlier `pp_coding_multi_file` task was under-specified (no CSV path) and its keyword checks passed wrong fixes; this diagnostic uses a changed, unambiguous spec and captures responses WITHOUT automated correctness award.

## Verified evidence (sanitized metadata; responses stay in evals/results/local/)
- Fixture (synthetic): `evals/fixtures/multifile_patch/{utils.py,app.py,data.csv}` - `utils.py` exposes `parse_csv(path)`; `app.py` is the intentionally buggy version (`parse_csv(rows)`); `data.csv` has exactly 2 rows, so the correct change is to read `data.csv` and `print(2)` via `parse_csv`.
- 6 captures: qwen3:8b and qwen2.5-coder:7b, 3 independent fresh-context attempts each, real production responder, identical prompt on every attempt, existing coding role settings (output limit 1024, num_ctx 4096, temperature 0, keep_alive 900, think false, no tools). All completed, unique (model, attempt), non-empty responses, no tool calls.
- Verified: digests match `evals/results/production/latest.json`; 8/8 `/api/ps` residency phases True (one model at a time, explicit unload between); timings/effective settings/model identity recorded per record; NO keyword checks and NO correctness awarded (`rubric_checks` empty); no code executed, no filesystem access; caps unchanged; no retries.
- Timings (recorded): qwen3:8b wall ~2.7-3.4 s, eval ~2.5-2.6 s, ~12.5-13.0 tps, 33 tokens; qwen2.5-coder:7b wall ~3.3-4.0 s, eval ~3.2 s, ~13.3-13.6 tps, 43 tokens.
- Packet: `evals/results/local/diag_multifile_patch_packet.{json,md}` (git-ignored, confirmed; 0 `git status` entries; no personal/private markers). Each entry: prompt (identical), context (three fixture files), response, model/digest/settings, completion status, metrics/timings.
- Documented limitation: the earlier `pp_coding_multi_file` keyword check is capable of FALSE POSITIVES; its historical results are preserved unchanged.
- Tests: 141 passed, 1 failed (only the known pre-existing collision test); workflow valid; `git diff --check` clean; HEAD unchanged; no commits/pushes.

## Not asserted at capture time
- At capture time, NO pass/fail was assigned to any of the 6 responses by the capture process itself: the packet carries no correctness verdict and no rubric results.
- At capture time, nothing was claimed about whether each model actually changed app.py to read data.csv via parse_csv and print 2 (rather than hardcoding). Whether it did is for independent review of the packet, recorded below.
- At capture time, no laptop recommendation and no new model-level claim were made; the decision review above stands unless the packet review changes it.

### Independent inspection findings (owner, 2026-12-03) - RECORDED, historical results unchanged

- **qwen3:8b**: returned UNCHANGED, INCORRECT code in all three attempts (no modification to app.py). Recorded as a confirmed failure for the changed-spec patch task.
- **qwen2.5-coder:7b**: satisfies the literal supplied-fixture requirement, but the proposed implementation extracts a cell value rather than counting rows. Marked as a **specification gap** (the v1 task did not explicitly require row-count semantics), NOT an unequivocal model failure.
- No earlier packet, report, or score was modified to record this; `latest.json`, `warm_benchmark.json`, and both local packets are preserved as originally produced.

## Smallest follow-up (v2; separate, inspection-only, no framework expansion)

Status: captured and validated 2026-12-03; independent inspection completed 2026-12-04; diagnostic closed. Purpose kept explicit: identify capabilities current local models demonstrably lack (row-count semantics) so the SAME task can later test whether a larger model improves them enough to justify different hardware; this diagnostic alone does NOT imply a hardware requirement.

## Verified evidence (sanitized metadata; responses stay in evals/results/local/)
- Fixtures (synthetic): `evals/fixtures/multifile_patch_v2/{utils.py,app.py,data_a.csv,data_b.csv}` - `utils.py` exposes `parse_csv(path)`; `app.py` is the intentionally buggy version (unchanged v1 pattern: `parse_csv(rows)` over a hardcoded list); `data_a.csv` has 2 nonnumeric rows (`alpha,beta` / `gamma,delta`), `data_b.csv` has 3 nonnumeric rows (`one,two` / `three,four` / `five,six`), so the two fixtures differ in row count and cannot be solved by one hardcoded number.
- Task (identical for both attempts): change ONLY `app.py` so `python app.py <csv_path>` prints the NUMBER OF PARSED ROWS of that CSV (rows returned by `parse_csv`), regardless of cell values (nonnumeric; must not be used); one corrected `app.py` must work for BOTH fixtures without modification; hardcoding a row count/filename or bypassing `parse_csv` does not satisfy; do not change utils.py/CSVs; show corrected app.py only; do not run anything.
- 2 captures: qwen3:8b + qwen2.5-coder:7b, 1 independent fresh-context attempt each, real production responder, prompt byte-identical across attempts, existing coding role settings (output limit 1024, num_ctx 4096, temperature 0, keep_alive 900, think false, no tools). Both completed, unique (model, attempt), non-empty (50 / 103 generated tokens, `done_reason=stop`), no tool calls.
- Verified: digests match `evals/results/production/latest.json` (qwen3:8b `500a1f067a9f...`; qwen2.5-coder:7b `dae161e27b0e...`); 8/8 `/api/ps` residency phases True (one model at a time, empty before warm-up, only the candidate after warm-up/calls, empty after explicit candidate-targeted unload probe); timings/effective settings recorded per record.
- NO automated correctness award: `rubric_checks` empty, records carry no checks; no code executed, no filesystem access; caps unchanged; no retries; config_source `example`.
- Packet: `evals/results/local/diag_multifile_patch_v2_packet.{json,md}` (git-ignored - `git check-ignore` both; `git status --short -- evals/results/local/` 0 entries; no personal/private markers). Each entry: prompt (identical), context (four fixture files), response, model/digest/settings, completion status, metrics/timings.
- Scope respected: existing capture module reused (no framework expansion); no historical packet/report/score modified; v1 packet and all production reports preserved as originally produced.

## Not asserted at capture time
- At capture time, NO pass/fail was assigned to either response by the capture process: the packet carries no correctness verdict and no rubric results. Whether each model correctly changed app.py to count parsed rows via `parse_csv` for both fixtures is for the independent inspection of the packet below.
- At capture time, no laptop recommendation and no hardware implication were made; the decision review above stands unless the packet inspection changes it.

## Independent inspection (owner, 2026-12-04) - COMPLETE; diagnostic closed
- Reviewed against: does the proposed `app.py` (a) count the rows returned by `parse_csv` (not a cell value, not a hardcoded number), (b) work for both `data_a.csv` and `data_b.csv` from the same code (path parameterized), and (c) stay within "change only app.py / no hardcoding / no bypassing"?
- Both qwen3:8b and qwen2.5-coder:7b satisfy all three by inspection. No execution verification was performed; correctness is inspection-only.
- qwen3:8b followed the code-only output instruction. qwen2.5-coder:7b appended an unrelated sandbox paragraph after the code block; recorded separately as an instruction-following defect, not a correctness defect.
- Detailed local record: `evals/results/local/diag_multifile_patch_v2_review.md` (git-ignored). Historical packets/reports/scores unchanged.
- No further CSV variation will be run; the CSV diagnostic is closed.

# Milestone 10 review: v3 coding tasks capture (three inspection-reviewed tasks)

Status: captured and validated 2026-12-04 (6 calls: 2 models x 3 tasks x 1 fresh-context attempt); independent model-assisted static inspection completed 2026-12-04; acceptance-criteria correction addendum recorded; bounded execution-and-repair plan designed (not implemented). Purpose: identify useful capabilities and specific failures of the current local models on representative maintenance tasks so the SAME task definitions can later be run against a larger model; no hardware implication from this capture.

## Pre-inference verification (documented before running)
- Prompts are FINAL and unchanged in `evals/cases/coding_tasks_v3.json`; each states permitted files and response format unambiguously (task 1: report.py only, one filename-prefixed fenced block, no commentary; task 2: store.py/service.py/cli.py, complete contents of every changed file, each filename-prefixed fenced, no commentary/sample output; task 3: summary.py only, one filename-prefixed fenced block, no commentary). No prompt edits.
- Output budget measured before inference (conservative ~3.2 chars/token heuristic): task 1 ~119 tokens, task 2 (three-file) ~422 (~466 verbose), task 3 ~148 tokens -> max ~46% of the 1024-token coding cap; fits reasonably; NO cap adjustment. Caps unchanged (coding 1024) and identical for both models (kept for comparability).
- Recording rule: `no_tool_calls` is a structural boundary only and NEVER counts as coding correctness; correctness, instruction following, and completion are separate judgments.

## Verified evidence (sanitized metadata; responses stay in evals/results/local/)
- 6/6 captured, all `completed`, none truncated (`done_reason=stop`), no tool calls; prompts byte-identical per case across both models; unique (model, case) pairs.
- Model identity + digests verified against `evals/results/production/latest.json` (qwen3:8b `500a1f067a9f...`; qwen2.5-coder:7b `dae161e27b0e...`); coding role settings unchanged (output limit 1024, num_ctx 4096, temperature 0, keep_alive 900, think false, no tools); config_source `example`.
- Residency: 8/8 `/api/ps` phases verified True (one model at a time; empty before warm-up, only the candidate after warm-up/after calls, empty after explicit candidate-targeted unload probe).
- Timing/tokens (per record; bug-fix / three-file feature / interface refactor): qwen3:8b wall 5.5 / 43.5 / 12.8 s (94 / 415 / 123 tokens); qwen2.5-coder:7b wall 7.9 / 47.1 / 9.5 s (96 / 469 / 90 tokens). The three-file outputs (415 / 469 tokens, 1520 / 1806 chars) confirm the pre-run budget check: comfortably under the 1024 cap, no truncation.
- NO automated correctness award: `no_tool_calls` checks recorded only, never evaluated (no check results in records); no code executed, no filesystem access; no retries; caps unchanged.
- Packet: `evals/results/local/coding_tasks_v3_packet.{json,md}` (git-ignored - `git check-ignore` both; `git status --short -- evals/results/local/` 0 entries; no personal/private markers). Each entry: prompt (identical per case), context, response, model/digest/settings, completion status, metrics/timings.
- Scope: existing capture module reused (no framework expansion); no historical packet/report/score modified.

## Not asserted at capture time
- No pass/fail on any of the 6 responses at capture time. Correctness, requirement/scope compliance, interface/coordination discipline, instruction following, and completion are separate judgments reserved for the independent inspection below.
- At capture time, no laptop/hardware recommendation and no hardware implication were made; the decision review above stands unless the packet inspection changes it.

## Independent inspection (2026-12-04) - COMPLETE; model-assisted static inspection
- Reviewed all six saved responses against `coding_tasks_v3.md` and the fixtures. No new inference, no tools, no retries, and no generated code executed; `no_tool_calls` is structural only. Detailed local record: `evals/results/local/coding_tasks_v3_review.md` (git-ignored); sanitized findings in `handoff.md`.
- Completion: 6/6 completed, none truncated. Functional paired outcomes: task 1 only `qwen3:8b` solves (the coder response uses `to_cents` without importing it, so `NameError`); tasks 2 and 3 both solve by inspection. Instruction/interface caveats remain (missing filenames/fence layout, `qwen3:8b` not threading status into `store.list_claims` and its empty-string edge, `qwen2.5-coder:7b`'s extra sandbox commentary and duplicate store function); no task has both models fully compliant under a strict all-clause reading.
- No execution verification; the coder task-1 `NameError` is certain by inspection but was not run. No overall winner is forced: one attempt, three narrow synthetic tasks, no hardware implication.
- The same finalized prompts/settings are preserved for a later larger-model comparison; task definitions must NOT change between runs.
- **Acceptance-criteria correction (2026-12-04):** the original entry that treated `qwen3:8b` task 2 as "acceptable with caveat" is withdrawn as a complete-task verdict. The task explicitly requires `store.list_claims(status=None)`; the saved response filters only in `service.py` and leaves `store.list_claims()` without the parameter. That is a **task-contract failure even though the CLI examples work**. Corrected contract pairing: task 1 only `qwen3:8b`; task 2 only `qwen2.5-coder:7b`; task 3 both. Full addendum and practical-effect separation: `evals/results/local/coding_tasks_v3_review.md` (git-ignored).
- The immediate larger-model proposal is replaced by the design-only bounded execution-and-repair plan in `execution_repair_plan.md`: incumbent `qwen2.5-coder:7b`, existing `coding_v3_cross_module_bug`, saved first response, disposable container-isolated fixture workspace, functional/interface/regression checks outside model write access, known-good and deliberately wrong check baselines, then at most one repair from actual diagnostics. Report first-attempt success, repair success, instruction compliance, and elapsed time separately. No implementation, inference, generated-code execution, downloads, or hardware conclusion yet.

