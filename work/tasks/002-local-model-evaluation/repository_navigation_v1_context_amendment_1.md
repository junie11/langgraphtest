# Proposed repository-navigation v1 context amendment 1

> **Status, 2026-12-07: approved by the owner for the context contract only.**
> Inference remains unauthorized. The approval record is
> `evals/fixtures/repository_navigation_v1/context_amendment_1.approved.json`.
> Applied wiring, regenerated evidence, and the readiness verdict are in
> `repository_navigation_v1_amendment_1_readiness.md`. The text below is the
> proposal as approved and is kept unchanged.

**Approval pending.** Adopt model-pinned template rendering and GGUF BPE
accounting in place of the parent contract's whole-request byte policy.
Use a shared context of **5,126 tokens** for both pinned models, both arms,
and both stages. All other parent terms are inherited, including the exact
prompts, fixture, reference, actions and serialization, scoring, the 16
navigation slots, and exactly four implementation calls in a complete run.
No retry, repair, fallback, or extra generation probe is authorized.
The original freeze and 22,830-token no-go evidence remain historical records.

## From measured vectors to a complete bound

The earlier **5,094** figure was a count of one measured offline vector
with its output reserve. The new proof establishes the same figure as
a tight bound **for the declared offline template/tokenizer branches and
frozen fixture**. It is conditional on the pinned runtime consuming those
same rendered messages.

1. Count all 32,231 distinct nonblank literal matching queries of 1–80
   characters. Any matching query must be a substring of a frozen Python
   line. For every query apply the actual search ordering and limit
   rules. The largest reachable search result is 2,125 serialized bytes.
   The 4,096-byte limit is an envelope ceiling. A nominal 4,096-byte search
   reply cannot occur on these frozen inputs.
2. Count all six successful complete Python reads, the file listing, and
   the five fixed continued error forms. Finish terminates and unexpected
   fixture/transport errors stop, so neither extends a transcript.
3. An arbitrary successful no-hit query has an empty fixed result. Its
   action content has at most six serialized bytes per Unicode scalar.
   No-hit assistant framing plus query is at most 548 bytes. Bound that
   side at one token per byte, then add the exact fixed result suffix
   tokens separated by the isolated message-start token. The result is
   at most 575 tokens for ordinary exchanges and 579 for Qwen3's last
   exchange, below the finite maxima. Raw invalid requests and reasoning
   stay outside the counted transcript.
4. Fixed message markers are indivisible special tokens in both pinned
   tokenizers. They separate independent turns. Count the Qwen3 last-user
   suffix separately from ordinary turns. The eighth request has at most
   six ordinary completed exchanges and one last completed exchange,
   following the initial pair. Earlier requests cannot exceed it.
   Repeating the double-quote search seven times attains both computed
   eighth-request maxima. Full-message tokenization independently matched
   the additive count of that witness.
5. Count curated A and all 64 B subsets of the six available Python files.
   All six files produce the largest B prompt in each tokenizer. Full
   128-token navigation and 1,024-token implementation reserves are added
   after counting the rendered prompt.

| Pinned model | Initial navigation input | Ordinary exchange max | Last exchange max | Eighth input + 128 | A input + 1,024 | B input + 1,024 |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3:8B | 654 | 616 | 620 | **5,094** | 1,986 | 2,074 |
| Qwen2.5-Coder:7B | 646 | 616 | 616 | 5,086 | 1,978 | 2,066 |

The audit reproduced saved runtime prompt counts for the same model digests
on historical synthetic inputs, **1,658/1,658** for Qwen3 and **607/607**
for Qwen2.5-Coder. These parity witnesses are additional evidence, not
proof for another runtime version or arbitrary provider transforms.

## Smallest proposed cap and readiness

Use **5,094 + 32 = 5,126**. The 32-token policy is a single request-level
allowance for small fixed framing/control-token differences between the
offline renderer and a pinned runner build. It is not an estimate of
additional conversation content and cannot absorb a different template,
history shape, added tool schema, or a tokenizer mismatch. A bare 5,094
would leave zero tolerance on an attainable request. 5,126 is the smallest
cap under the stated allowance, with no additional per-turn headroom.
Before a scored run, require the pinned runtime/template/metadata to agree
with the certificate. During scored calls, record the observed prompt
count and allocator context. An unexplained accounting discrepancy,
an observed count above the offline count plus 32, or insufficient
effective context blocks further calls without replacement.

Memory estimates retain the parent assumptions: local GGUF weight size as
proxy, FP16 K and V, a single full-length sequence and all-GPU placement,
768 MiB working allowance, and 512 MiB margin. The latest audit's
7,960 MiB available VRAM is a historical sample, not a new measurement.

| Model | Weights MiB | KV at 5,126 MiB | Required free MiB | Headroom vs 7,960 MiB |
|---|---:|---:|---:|---:|
| Qwen3:8B | 4,983.3 | 720.8 | 6,984.1 | 975.9 |
| Qwen2.5-Coder:7B | 4,466.1 | 280.3 | 6,026.5 | 1,933.5 |

Both models fit the revised **estimate**. This is a pass for offline
planning and a **no-go for inference now**. The proposed amendment is
inactive. Fresh free-memory and installed-identity checks, the exact
effective wire context, and dedicated runner-log readiness remain gates.
Actual allocator padding, residency, placement, and peak usage are
observable only with a loaded runner. Account for any alignment during
memory verification. Do not add a generation probe.

## Artifacts to regenerate after approval

- Add an opt-in approved amendment record and a new context-policy path in
  the controller and experiment entry point. Keep the parent byte policy
  usable for historical reproduction. Pin sources and record both hashes.
- Regenerate deterministic preflight ledgers and runtime fake-transport
  captures for both digests and both output reserves. Update the boundary,
  blocked-context, and 20-slot scripted tests against the new approved
  policy. Keep exact message bytes and source provenance hashes.
- Regenerate readiness clearance, memory snapshot, template/tokenizer
  provenance, and the execution command. Keep old gate and output paths
  intact, use a distinct amendment run ID and new output directory, and
  label results with both contract hashes.
- Grading behavior, evaluator isolation, extraction, and scoring remain
  under the parent contract. No historical regrade or inference is required
  by this proposal. Verify those unchanged components during the later
  deterministic acceptance run.

Machine-readable proposal:
`evals/fixtures/repository_navigation_v1/context_amendment_1.proposal.json`.
Reproducible offline audit:
`local_assistant/evaluation/repository_navigation/amendment_audit.py`.
The result is under the ignored navigation readiness directory and its
SHA-256 is pinned by the proposal.
