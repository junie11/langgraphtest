# Task-2 prompt reconciliation and grader v3 handoff

Status: **complete; no model inference, downloads, commits, or pushes**
(2026-12-06).

## Prompt conflict and repair status

- The task-2 repair is marked **unsuccessful under its original configuration**
  (`response_mode=explanation`).
- The historical coding system prompt requires explanation-only output, while
  the historical user/repair request requires complete changed-file contents and
  no commentary. The conflict is identified; the saved run does not isolate
  model capability from the conflict, so causal attribution remains
  undetermined.
- Established from saved artifacts: exact request SHA-256
  `32f800f290a37e62dbfc16a55646875c02f488bafc7e2264df4b108f7b5e8d47`,
  exact response SHA-256
  `a154ccfed150d9236a4af48e32331e01cf85a23a842a2085c620a117cf6da8e0`,
  inference settings, completion, and runtime class.
- Reconstructed from current source: the exact historical system prompt and
  message assembly. The source mtime observed before this milestone's additive
  edit predates the capture; the packet did not serialize the system message.
- Historical prompts, responses, candidates, diagnostics, and reports are
  preserved.

Artifacts: `controller/prompt_audit/prompt_audit.{json,md}`,
`controller/prompt_audit/complete_messages_{explanation,implementation}.json`,
`controller/prompt_audit/complete_messages_summary.json`, and
`controller/repair/outcome_v3.json`.

## Implementation-response mode

- `local_assistant/core/routing.py` now has explicit `explanation` and
  `implementation` modes. The default remains `explanation`, preserving current
  behavior. `implementation` permits complete code deliverables for the coding
  route and removes the explanation-only contradiction.
- `capture_human_review(..., response_mode=...)` and the capture CLI
  `--response-mode` expose the mode for future experiments.
- A deterministic stub/recorder verified the complete assembled messages with
  no inference. Both modes place the system message first and the exact saved
  request last; only the coding system prompt differs.
- Tests: `tests/core/test_routing_response_modes.py` passes, and the existing
  routing/evaluation suite passes (77 passed).

## Grader v3 corrections

New additive tree:
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/revisions/grader_v3/`.
v1 and v2 remain untouched.

Corrections cover the requested priorities: unique invocation/run IDs and
freshness checks; separate execution health, check completeness, and candidate
outcomes; strict feedback allowlists; actual CLI-to-service delegation and
service dependence on returned store rows; argparse dataflow with valid aliases
and no unused parser; exception-path mutation snapshots and per-probe state
reset; missing-interface versus internal TypeError; explicit dependent outcomes
after import failure; and per-candidate format plus combined verdicts.

Validation used the pinned image
`sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`.

- 18 candidate variants: all intended outcomes matched.
- 3 infrastructure faults (stale result, missing result, timeout): all intended
  outcomes matched, with explicit `could_not_run` checks and both health and
  completeness false.
- Strict feedback tests reject unknown fields, names, outcomes, counts,
  duplicates, and missing checks. Synthetic format tests cover a valid format,
  marker inside the fence, unchanged-file return, and hash mismatch.
- Reference and valid alias/keyword-only fixtures pass 46/46.

## Regrade (existing saved candidates only)

| Candidate | v3 behavior | Health | Completeness | Counts | Format | Combined |
|---|---|---|---|---|---|---|
| baseline | false | true | true | 28 pass / 5 fail / 13 blocked | false | false |
| repair | false | true | true | 29 pass / 4 fail / 13 blocked | false | false |

Repair failed assertions: `store_interface_status_optional`,
`service_status_empty`, `service_delegates_status_to_store`,
`cli_status_empty`. Baseline adds `cli_delegates_status_to_service`.

The repair remains unsuccessful. The unchanged-file return and filename-inside
fence keep format false for both candidates, so combined verdicts remain false.

## Evidence

- `controller/revisions/grader_v3/report_v3.{json,md}`
- `controller/revisions/grader_v3/diagnostics/validation_summary_v3.json`
- `controller/revisions/grader_v3/diagnostics/regrade_summary_v3.json`
- `controller/revisions/grader_v3/diagnostics/format_summary_v3.json`
- `controller/revisions/grader_v3/diagnostics/feedback_format_validation_v3.json`
- `controller/prompt_audit/`
- `controller/repair/outcome_v3.json`

## Remaining limitations

- Cooperative synthetic candidates only; not a general execution platform.
- Mounted grader source and candidate-process result generation provide no
  adversarial oracle secrecy or result authenticity.
- The exact historical system message is reconstructed, not serialized.
- The conflict prevents conclusive capability-versus-conflict attribution.
- No inference was run; navigation inference remains deferred until this mode
  and grading revision are accepted.
