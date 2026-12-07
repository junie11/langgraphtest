# Intent

Build a local multiagent assistant for conversation and coding while preserving receipt tools. Development assistants should continue from repository artifacts without prior chat history.

## Future runtime acceptance criteria
- Explicit assistant/coding/receipt/clarification routes use configured local roles.
- Ambiguous requests ask questions instead of editing code.
- Existing receipt behavior and data boundaries remain intact.
- Missing models produce useful errors; no hosted fallback or automatic downloads.
- Tools enforce authorization independent of model output.
- Validated checkpoints resume without repeating completed side effects.
- Tests cover invalid routing, missing models, checkpoint mismatches, and retry exhaustion.
- Synthetic results include model identity, settings, scores, latency, and limitations.

This setup creates project memory and evaluation foundations; it does not complete the runtime criteria.
