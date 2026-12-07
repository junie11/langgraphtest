# Frozen repository-navigation v1 context contract

The additive freeze record is `evals/fixtures/repository_navigation_v1/freeze.json`. Its
shared cap overrides the 4,096-token value in the preserved proposal. The
fixture, reference, task text, and historical evidence retain their original bytes.
This milestone freezes the contract only.

## Message construction

Serialize the entire role/content message list as compact sorted-key JSON with
unescaped Unicode, no terminal newline, and UTF-8 encoding. Use the D3 system
message verbatim. Define the shared user-text separator before the README as
`"\n\n=== README.md ===\n"`, followed by the complete README. Navigation
starts with the feature request, the shared README, and
`"\n=== Navigation operation examples ===\n"` followed by the four canonical
operation examples from the case, separated by newlines. The operations are
text instructions and no native tools are bound.

Each continued navigation exchange adds an assistant message containing the
canonical JSON action and a user message containing the canonical JSON
result. Use the D6 serialization for both. Record raw generations in the
controller ledger only. Use a fixed `{"action":"invalid"}` assistant marker for
malformed, truncated, or parameter-rejected output. A valid action is
serialized after shape and parameter validation. There is no free-form
reasoning, provider reasoning metadata, or raw invalid text in later
requests. The fixed error messages are at most 23 ASCII bytes with codes at
most 19 ASCII bytes. Unexpected fixture or transport failures stop before
the next request. Successful read envelopes have keys `ok`, `action`, `path`,
and `content`. List envelopes have keys `ok`, `action`, and `paths`.

Both final arms use the accepted coding implementation system message,
followed by one fresh user message. It contains the exact full request,
the shared README, and zero or more complete Python files. Prefix each file
with `"\n=== <path> ===\n"` and preserve the file contents. The A list is the
four curated paths. The maximum B list is all six Python files. Preserve
lexicographic order and include each file once.

## Bound

Preflight requires one unit per serialized UTF-8 byte, 32 units per message
for chat-template framing, 256 fixed units for template overhead and safety,
and the full output reserve. Native tool-schema overhead is zero. Operation
examples and exchanges are already included in the serialized bytes.
This is a conservative experiment policy and is distinct from measured
token counts. The same integer cap applies to both models and all arms.

| Request | Message bytes | Framing and safety | Output reserve | Required cap |
|---|---:|---:|---:|---:|
| Initial navigation | 3,027 | 320 | 128 | 3,475 |
| Eighth navigation, largest transcript | 21,934 | 768 | 128 | **22,830** |
| A implementation | 4,433 | 320 | 1,024 | 5,777 |
| B implementation, all Python sources | 4,837 | 320 | 1,024 | 6,181 |

To reproduce the navigation maximum, enumerate the nonblank substrings of
length 1 through 80 of every fixture Python line and collect each query's
path- and line-ordered matches. Every matching query is in that finite set.
For the no-hit case, use 80 NUL characters, each six bytes when escaped in
the inner action JSON. Compare canonical action/result pairs for those
searches, all complete Python reads, listing, and bounded error envelopes.
The largest serialized two-message array is 2,702 bytes for a search for
one double quote. A model can repeat that operation seven times before its
eighth generation. The eighth request is therefore
`3027 + 7 × (2702 − 1) = 21934` bytes, counting the message-list delimiters
once. A finish ends the stage and never contributes a subsequent request.

The exact shared cap is **22,830** under this policy. Saved digest-specific
metadata gives model context limits of 40,960 for Qwen3:8B and 32,768 for
Qwen2.5-Coder:7B. The cap fits both recorded limits. Actual template overhead
and local memory residency at the cap have not been measured. Before scored
calls, verify the installed identities and that the selected native templates
and runtime settings fit the frozen framing allowance, with no added tool
schemas or reasoning history. A mismatch stops the experiment before scoring.

## Experiment gate

A complete scored experiment has exactly four implementation calls, one per
model per condition. Prerequisite failure prevents completion and is recorded
without retries, repairs, fallbacks, or replacement calls. Condition B has
up to eight navigation calls per model. The proposed maximum remains 20
scored calls and zero optional controls. Inference remains unauthorized.
