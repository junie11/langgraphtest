# Design

Keep the existing receipt graph intact while adding a separate local development workflow. Introduce validated role loading and a model factory. Classify into assistant/coding/receipt/clarify with typed output; invalid output requests clarification.

The coding worker proposes changes in a task worktree. A separate tool layer enforces path and command permissions. Check commands come from approved configuration, not generated strings. A fresh review context receives the acceptance criteria, diff, and actual check results.

Atomic private checkpoints record progress and side-effect outcomes. Shared handoffs contain sanitized summaries. Keep graph topology, permission enforcement, retry limits, and side-effect handling in ordinary Python.

Resolved before implementation execution: the isolation mechanism, permitted paths/commands, private-data exclusion, cancellation, exclusive ownership, restart recovery, and side-effect reconciliation are specified in docs/design/isolation-and-checkpoints.md (design only; executor/checkpoints NOT implemented). Deterministic receipt routing remains as-is; checkpoint support in the installed LangGraph version (1.2.11) and quality/latency thresholds for optional models are still open questions noted at implementation time.
