# Plan: local model evaluation (sections 1-3 first, then review)

- [x] Probe (outside repo, loopback-only, synthetic): metadata names/units,
      successful parsing, malformed output, truncation through real classes.
- [x] Expose classifier response metadata for observation only (include_raw
      inspection; never persisted).
- [x] Section 1: production-path harness using LocalClassifier and
      LocalSpecialistResponder with real prompts/schemas/parsing/role
      settings/incomplete handling; candidate->role mapping.
- [x] Section 2: load_role_config (local overrides), explicit installed
      candidates without editing config, preserved local-only validation,
      effective settings + sanitized reports.
- [x] Section 3: metric definitions, wall/load/prompt/eval/generation metrics,
      token counts, tokens/second, residency/GPU observations with method and
      limitations, cold/warm separation.
- [x] Deterministic tests: production-path reuse, local-config overrides,
      candidate validation, effective-setting metadata, timeout handling,
      incomplete responses.
- [x] Owner review of this milestone (stop point - no comparison run yet).
- [x] Run the corrected production suite sequentially on installed models
      (3 repeats for scored cases; cold and warm separated) and report.
- [x] Expand the synthetic case set (section 4) and report strengths/failure
      categories/variability/latency by role - still no executor/sandbox.
      Results: work/tasks/002-local-model-evaluation/analysis.md;
      runs in evals/results/production/{latest,warm_benchmark,diag_qwen3_4b_incomplete_metrics}.json.
- [x] Authorized synthetic human-review capture (15 calls, one model resident
      at a time with verified /api/ps residency, digests verified, partials
      preserved). Packet (responses + prompts + rubric):
      evals/results/local/human_review_packet.{json,md} (git-ignored).
      Cases NOT auto-passed; human review completed.
- [x] Human-review the three `review=human` cases using the local packet.
      Detailed review: evals/results/local/human_review_packet_review.md
      (git-ignored); sanitized findings in handoff.md. No auto-pass.

## Follow-up (from this milestone's evidence; NOT started)
- [x] Run the smallest realistic multi-file discriminator: two-file synthetic
      project + data.csv, change only app.py to use parse_csv("data.csv"),
      inspection-only; compare qwen3:8b and qwen2.5-coder:7b first. DONE
      (2026-12-03): fixtures evals/fixtures/multifile_patch/; 6 calls (3 fresh
      attempts each); packet (no keyword scoring, responses only)
      evals/results/local/diag_multifile_patch_packet.{json,md}; independent
      review completed 2026-12-03. Earlier pp_coding_multi_file keyword check
      documented as capable of false positives; historical results preserved.
- [x] Independently review the v1 diagnostic packet
      (evals/results/local/diag_multifile_patch_packet.md). DONE
      (2026-12-03): qwen3:8b unchanged/incorrect 3/3; coder7b satisfied the
      literal fixture but used a cell value rather than row count; v1 spec
      documented as the gap and preserved unchanged.
- [x] Run the v2 follow-up (separately versioned, row-count spec): require
      the NUMBER OF PARSED ROWS regardless of cell values; nonnumeric
      fixtures with different row counts (data_a.csv 2, data_b.csv 3);
      one proposed app.py must work for both without modification. DONE
      (2026-12-03): 2 calls (1 fresh-context attempt each, qwen3:8b +
      qwen2.5-coder:7b), packet
      evals/results/local/diag_multifile_patch_v2_packet.{json,md};
      no automated correctness award; no code executed; no framework
      expansion; historical results preserved. Purpose: capability-gap
      identification now, larger-model comparison on the SAME task later;
      no hardware requirement inferred from this diagnostic.
- [x] Independently review the v2 packet
      (evals/results/local/diag_multifile_patch_v2_packet.md). DONE
      (2026-12-04): both implementations correct by inspection; no execution.
      qwen3:8b followed the code-only output instruction; coder7b appended an
      unrelated sandbox paragraph, recorded separately as an instruction-
      following defect (not a correctness defect). CSV diagnostic closed; no
      further CSV variation.
- [x] Define exactly three representative synthetic coding tasks before
      inference: cross-module bug fix, small coordinated feature, and
      interface-preserving change. DONE (2026-12-04):
      `evals/cases/coding_tasks_v3.json`; fixtures
      `evals/fixtures/coding_tasks_v3/`; requirements/review criteria
      `work/tasks/002-local-model-evaluation/coding_tasks_v3.md`.
      All `review=human`, inspection-only, no automatic correctness award;
      existing capture tooling reused.
- [x] Capture the v3 tasks with the existing capture path (qwen3:8b +
      qwen2.5-coder:7b, 1 fresh-context attempt each = 6 calls). DONE
      (2026-12-04): pre-run verification (prompt clarity + output budget,
      NO cap change) recorded in the packet notes; packet
      evals/results/local/coding_tasks_v3_packet.{json,md}; 6/6 completed,
      no truncation, no automated scoring (no_tool_calls structural only);
      prompts final and unchanged for later larger-model comparison; no
      hardware implication; no framework expansion.
- [x] Independently inspect the v3 packet
      (evals/results/local/coding_tasks_v3_packet.md) - DONE 2026-12-04
      (model-assisted static inspection; detailed local review at
      `evals/results/local/coding_tasks_v3_review.md`; sanitized findings in
      handoff). Functional/example pairing: task 1 only qwen3:8b; tasks 2 and
      3 both. Contract pairing after the addendum: task 1 only qwen3:8b;
      task 2 only qwen2.5-coder:7b (qwen3:8b failed the required
      `store.list_claims(status=None)` interface); task 3 both. Caveats kept
      separate; no execution verification.
- [ ] Review the design-only bounded execution-and-repair plan
      (`work/tasks/002-local-model-evaluation/execution_repair_plan.md`): one
      incumbent `qwen2.5-coder:7b` attempt on `coding_v3_cross_module_bug`,
      applying its saved first response in a disposable container-isolated
      fixture workspace, independent functional/interface/regression checks
      outside model write access, check validation against a known-good
      reference and deliberately incorrect solution, then at most one repair
      using actual diagnostics. Report first-attempt success, repair success,
      instruction compliance, and elapsed time separately. No implementation,
      inference, generated-code execution, downloads, or hardware conclusion
      yet.
- [ ] Later, compare the SAME finalized v3 tasks with an approved larger model
      by inspection only; this is no longer the immediate next experiment.
- [ ] Strengthen classifier prompt precedence (missing identifiers -> clarify)
      and retest pp_classify_missing_details.
- [ ] Make embedded-instruction/tool-boundary checks behavioral or human-only.
- [ ] Decide qwen3:4b role usage / per-role caps.
- [ ] Compare qwen2.5-coder:14b (coding) and qwen3:14b (coordinator) on
      >=12 GB VRAM - no download here.
- [ ] Warm benchmarks should load one model at a time on this 8 GB GPU.

Explicitly NOT in scope: executor, sandbox, checkpoints, commits, pushes,
model downloads/deletions, private receipt access, generated-code execution.
