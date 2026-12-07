# Privacy boundaries

Keep personal veterinary records separate from shared source and synthetic fixtures. Do not publish uncommitted files merely to clean the worktree.

Shared artifacts may contain generic requirements, interfaces, synthetic cases, model IDs, sanitized scores/timings, and non-sensitive failure descriptions. Exclude personal receipt paths, pet profiles, policy details, patient information, amounts, credentials, and real user prompts.

Reports, receipt_profiles.json, personal policy.*.json files (except policy.example.json), local model overrides, work/local/, raw evaluation records, and .env files remain ignored. Existing data is preserved. Ignore rules do not untrack previously committed files and are not access controls. Before any future publication, inspect tracked paths and the staged diff and run a suitable secret scan. Stage exact approved files, never everything by default. No automated commits/pushes.

Evaluation sends only versioned synthetic cases to loopback Ollama. It never loads receipts, profiles, reports, or conversation history. Store scores and timings, not raw responses or error bodies. Local runtime checkpoints require separate retention/access rules; coding workers must not receive blanket access to receipt roots.
