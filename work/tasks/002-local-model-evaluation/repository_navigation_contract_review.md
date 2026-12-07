# Repository navigation v1 contract review

Date: 2026-12-07

The reviewed fixture, reference, manifest, and task request are a new v1
benchmark with provenance `new-v1-proposal`. The historical fixture and
request were not recovered. The new fixture is suitable for the recorded
feature contract. Contract freeze is pending D4 because the existing context
cap and byte bound cannot both serve the curated condition.

## Reviewed inputs

| Input | SHA-256 |
|---|---|
| Case JSON | `def7e173646f0066a97d3ec5067be3ac0aa187fc47f8803efc6674e79a3fc173` |
| Manifest JSON | `d9291de5a710c5d50728c38787a5b53390fa12f1e3737ba60d1b65c3ae4b40ba` |
| Exact UTF-8 request | `6b48429ba5a4b91fbe96bdca67894c8bffd9ca4d90a66126232a8ba57951f024` |
| Fixture tree | `0bbcd1fb3bed3d0f41055f71d80577c5f9b23fdf0dc79523a8852896ebd2d3cb` |
| Reference tree | `f77eafaab4710f75f57c0a46b454e8e4c1af1bce56af71195615f7314f6a7245` |
| Proposal JSON | `a3b20527daac1ba5017344344c598153aea2b3153be3afbaad856affda986e6a` |
| Proposal validation JSON | `5b2c4c28c3de5039cf962447f5007d425cbc67d2bba9169ff63eb08efcdb7afa` |

See the case and manifest for the exact request and all 16 file digests.
The reference changes only `cli.py` and `service.py` and preserves defaults,
delegates sorting to the service, and rejects unsupported CLI choices before
service invocation. The proposal bundle records 40/40 checks and successful
compilation of both trees. This review checked the saved evidence and hashes.

## D3 Navigation instruction text

Use the following exact system message, excluding the fence and its closing
newline. The initial human message carries the feature request, shared README,
and the four exact operation examples from the case. Implementation output
rules apply to the separate implementation conversation.
The 718 UTF-8 bytes have SHA-256
`a66ef3a82ac02f161c1a98be6434a68d70b4f33701a931338acf267626a9e9aa`.

```text
You are selecting source files for a synthetic Python Task Tracker task. Use only the fixture and the instructions in this conversation. For each of up to eight decisions, return exactly one JSON object with the fields shown in one operation example. Do not include prose, Markdown, or reasoning. list_files lists fixture paths. search_code finds literal, case-sensitive matches in fixture Python files. read_file returns a complete fixture Python file by exact path. finish ends navigation. Only successful complete read_file results can supply source to the separate implementation prompt. Listings, search results, errors, and reasoning stay in navigation. You have no shell, network, or access outside the fixture.
```

## D4 Context accounting decision required

Condition A has 1,516 bytes of shared request, 828 bytes of README, and
1,459 bytes of curated source. The one-token-per-byte policy plus the 1,024
output reservation already totals 4,827 before headers, message serialization,
the coding system message, template overhead, or safety margin. At 4,096 it
rejects every A arm. This is arithmetic about the specified preflight policy,
not a measured tokenizer count. The proposal bundles no verified offline
tokenizer and chat-template accounting for either evaluated model.

Keep 4,096 only with verified offline tokenizer/template accounting against
both unchanged model identities, or approve a larger equal context cap for
both models and both conditions with the conservative byte preflight. Choose
the accounting method and cap before freeze. Preflight must count the complete
intended message sequence, the appropriate output reserve, and explicit
overhead, with no prompt truncation and no call when preflight rejects.

## D6 Search and error envelope

Success is `{"ok":true,"action":"search_code","matches":[{"path":"cli.py","line":1,"text":"..."}],"limited":false,"limit_reason":null}`.
Serialize the entire result with sorted keys, compact separators, UTF-8, and
unescaped Unicode. Match fixed strings case-sensitively, once per matching
line, with 1-based line numbers and no line terminators in text. Order by
manifest path then line. Return the longest prefix of complete matches that
fits both 20 entries and 4,096 encoded bytes, accounting for the final
envelope. If matches are omitted, set `limited=true` and use
`match_cap`, `byte_cap`, or `both` based on the binding limits. If the
first match cannot fit, the prefix is empty. No-hit results are successful
with an empty list and no limit reason.

Errors use `{"ok":false,"action":null,"error":{"code":"invalid_action","message":"Invalid navigation request."}}`.
For a recognized operation put its action name in the envelope and use a
fixed error code and message for invalid query, disallowed path, oversized
file, or unavailable fixture. Never reflect raw input, absolute paths,
tracebacks, or hidden artifacts. Unexpected fixture/controller errors end
navigation as infrastructure-incomplete.

## D7 File roles and isolation

`models.py` is a record-type support file, `sample_data.py` is a display-label
support file, and `notes.md` is a fixture note. None is a grader or test.
List all eight paths. Search and read only manifest Python files. The shared
README is injected once per condition and Markdown is outside read/search.
A uses the four curated sources; B uses only deduplicated, successful complete
reads in path order. Agents see operation replies and approved instructions,
with no host filesystem, shell, network, controller, grader, reference, or
answer access. Keep the grader's isolated execution separate from these
messages and mount only the disposable candidate workspace and required
read-only grading code. Reference implementations and answer artifacts stay
outside candidate mounts. Read-only grading code remains readable to candidate
code if mounted.

## Outcome accounting

- Navigation preflight rejection consumes zero decisions for the rejected call.
  Keep the successfully read files so far and allow final implementation only
  if its own preflight fits. Final preflight rejection is no generation and
  ungraded behavior.
- A malformed or truncated navigation response consumes one decision and
  yields a bounded error without changing selected files. Continue within the
  budget. A valid eighth-decision finish is finished; other eighth decisions
  terminate as budget exhausted after processing the result where applicable.
- Navigation or generation transport timeout is infrastructure-incomplete.
  A timed-out candidate process is a candidate timeout. An evaluator launch
  failure or lost grader result is an infrastructure outcome. Dependent
  checks remain unverified and cannot contribute a pass.
- An incomplete or truncated implementation generation stays ungraded.
  A normally completed response with recoverable file blocks is applied to a
  fresh fixture even if it omits a file. Missing behavior then fails its actual
  checks. Rejected extraction stays ungraded, and recoverable formatting
  violations receive a separate format fail.

## Test baseline and later proposal

The repository's canonical command is `.venv/bin/python -m pytest -q`.
The latest handoff records a pre-existing root collection collision between
historical `smoke_test.py` artifacts. The scoped baseline command
`.venv/bin/python -m pytest tests -q` recorded 147 passes and one known
failure in `tests/receipts/test_organizer.py::test_apply_refuses_name_collision`.
These are historical baseline results, separate from navigation validation.
The Docker client is present; the default sandbox denied access to its socket
during the read-only image inspection. The pinned image must be verified
before isolated execution.

The later proposal uses one fresh A and one fresh B implementation attempt for
each of `qwen3:8b` and `qwen2.5-coder:7b`, with explicit implementation mode
for the four final calls and at most eight navigation attempts per B arm.
Navigation reserves 128 output tokens and implementation reserves 1,024. The
context cap and accounting are pending D4. There are at most 20 scored calls,
with no optional controls, retries, repairs, or fallback. The model-call
budget is unauthorized. Task 2's original repair remains unsuccessful and
its 13 blocked checks remain unverified.
