# Current and intended architecture

## Current
local_assistant/receipts/chatbot.py (run via `python -m local_assistant.cli.chat`, or the root shim `langgraphBasicChatBot.py`) sets MODEL_NAME to llama3.2, creates ChatOllama, and defines model/tools nodes. It has deterministic receipt routing, calculator tools, and a structured arithmetic router. It has no separate coding worker, persistent SDLC state, or implementation sandbox. New role configuration does not alter this runtime; retain Llama until migration is verified.

local_assistant/core/models.py loads and validates role configuration (loopback Ollama only, no cloud fallback, sequential calls) and builds role models after rejecting missing/remote models without downloads. local_assistant/core/routing.py adds a separate typed classify/specialist graph (assistant, coding, receipt, clarify) with no tools; malformed output requests clarification. The restricted execution sandbox and checkpoints are not implemented yet.

## Intended local SDLC graph
Request -> classify/clarify -> persist intent and acceptance criteria -> design/plan -> authorization check -> implementation step -> deterministic checks -> independent review -> repair, ready, or blocked.

Start with Qwen3 4B coordinator and Qwen2.5-Coder 7B implementer. Review uses a fresh Qwen3 4B context; Qwen3 8B is an optional measured alternative. Roles can share a model. Use sequential stages on the 8 GB GPU, initially 4096 context tokens. Measure switching overhead and larger contexts before adding concurrency. Detect context overflow rather than silently discarding constraints.

## State and tools
Future state includes schema version, task ID, stage, authorized scope, repository/worktree, base/current commits, dirty-file inventory, plan step, checks, attempts, and next action. Atomic operational checkpoints live in ignored work/local/. Shared handoffs contain sanitized summaries only.

The concrete plan for isolation, sanitized snapshots, controller-owned checkpoints/locks, verified lock recovery, operation states, and cancellation is [docs/design/isolation-and-checkpoints.md](design/isolation-and-checkpoints.md) (design only; the executor and checkpoints are not implemented). Before resuming, compare repository identity and current state with the checkpoint. Reconcile mismatches before writing. Use an exclusive task/worktree lock; YAML ownership alone is not a lock (see the design for its verified-ownership rules). Persist before/after side effects and record operation IDs/results to avoid repeating patches, moves, or submissions after interruption.

The tool layer allows reading/searching authorized paths, proposing/applying patches within the task worktree, and running allowlisted checks with time/output limits; any repository-code execution (including pytest) requires the sandbox described in the design. Reject traversal and symlink escapes. Generated code is untrusted: run it only in a restricted environment without personal folders, credentials, or network. Establish that environment before enabling code execution - it is not established yet, so generated-code execution stays disabled. The initial evaluator never executes generated code.

Reviewer output cannot authorize new paths/commands. Start with two repair attempts, then persist a blocked handoff. Ordinary assistant and receipt requests need not enter the coding loop.

## Evaluation limits
The initial synthetic suite tests structured routing, clarification, permission restraint, and small coding-review decisions. It is a smoke test, not a coding-agent benchmark. Model retention needs broader sandboxed implementation tasks, repeated runs, and realistic context. Do not delete models automatically based on scores.

Configuration and active state use JSON-compatible YAML to avoid adding dependencies. Provider-independent files support development handoffs; no hosted provider adapter is required.
