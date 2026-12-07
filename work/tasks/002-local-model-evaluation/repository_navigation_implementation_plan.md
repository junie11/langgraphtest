# Repository navigation experiment — deterministic implementation plan

Status: **planning only**. No application code, fixture, grader, shared task
state, inference, execution, download, commit, or push is performed by this
milestone. This file is not authorization to consume the proposed model budget.

Date: 2026-12-06

## 1. Scope and preconditions

### 1.1 Objective

Compare two context conditions on the same small Task Tracker feature:

- **A — curated context:** four relevant source files are supplied.
- **B — model-selected context:** the model uses bounded navigation operations
  and only successfully read complete Python files enter the implementation
  prompt.

Models: `qwen3:8b` and `qwen2.5-coder:7b`.

The eventual experiment produces exactly four implementation responses
(2 models × 2 conditions), with one fresh attempt each, no retries, and no
repair attempts. This is a paired feasibility pilot, not a ranking, causal
proof, or hardware requirement.

### 1.2 Specification verification

Read for this plan:

- `AGENTS.md`
- `work/active.yaml`
- `.agents/skills/evaluate-local-models/SKILL.md`
- `work/tasks/002-local-model-evaluation/task2_prompt_conflict_and_grader_v3_handoff.md`
- `work/tasks/002-local-model-evaluation/repository_navigation_experiment_v1.md`
- `docs/product.md`, `docs/architecture.md`, and `evals/README.md` for context.

The navigation specification **does contain the revised contract**, not merely
the earlier draft:

| Required revision | Present? | Location |
|---|---|---|
| Revised feature contract: `sort` accepts `str \| None`; `None`/`"priority"` only; other strings including `""` raise `ValueError`; CLI rejection before service call; observable non-mutation | Yes | lines 16–28 |
| Full-file-only final context: only successful complete `read_file` results for B; no listings, search hits, errors, or navigation reasoning in the implementation prompt; repeated reads once; lexicographic order | Yes | lines 30–52 |
| Exact navigation decision budget: eight generation attempts, each attempt consumes a decision including malformed/truncated/finish; eighth-decision behavior; context-limit and infrastructure outcomes | Yes | lines 78–97 |
| Separate stage outcomes: navigation, implementation generation, formatting, extraction, application, grading, infrastructure, cost | Yes | lines 139–156 |
| Clarified grading boundary: reference/answers outside candidate mounts; graders outside write access; readable grader source recorded as a limitation; no adversarial isolation claim | Yes | lines 117–137 |

The revised extractor recovery rules (preceding filename, inside-fence filename,
optional nested opener, prose recorded as a formatting failure, no semantic
repair) are also present at lines 99–115.

### 1.3 Discrepancy: the referenced fixture and previous prompt are absent

The specification begins:

> “The eight-file Task Tracker fixture and the reference implementation remain
> unchanged.”

However, the current worktree contains no Task Tracker fixture, no
`formatting.py`, no `list_tasks` implementation, and no exact previous feature
request. A repository-wide search found “Task Tracker” and “list_tasks” only in
`repository_navigation_experiment_v1.md` itself. Existing fixtures are the
three-file `coding_tasks_v3` status-filter tasks and the unrelated multi-file
CSV fixtures.

Therefore:

- The **revised contract** is verifiable and should be used.
- The **exact eight filenames, fixture bytes, reference implementation, and
  “previous feature request” wording cannot be verified from the current
  repository**.
- Do not silently create a substitute fixture and call it “unchanged.”
- Freeze the supplied fixture and prompt before implementation. If the owner
  instead authorizes creation of a new v1 fixture, the proposed manifest and
  prompt below are the freeze candidate; their hashes and wording become
  authoritative only after explicit acceptance.

This is the central unresolved decision (D1, §11).

### 1.4 Dependency on Sol’s review

Implementation must not start until Sol has accepted:

- the explicit implementation-response mode in
  `local_assistant/core/routing.py`;
- its capture plumbing in
  `local_assistant/evaluation/human_review.py` and
  `local_assistant/cli/capture_human_review.py`;
- grader revision v3 and the evidence patterns this plan adapts.

Do not modify any file under review while waiting. In particular, do not edit
`local_assistant/core/routing.py`, the human-review capture files, or anything
under `.../controller/revisions/grader_v3/`. If Sol requests changes, record the
acceptance/change verdict first, then adjust this plan. The navigation
implementation may import the accepted response-mode API, but must not fork or
rewrite those files.

## 2. Frozen fixture and exact task prompt

### 2.1 Proposed fixture location and immutable manifest

Proposed root:

`evals/fixtures/repository_navigation_v1/task_tracker/`

Proposed reference tree (outside the candidate-visible implementation mount):

`evals/fixtures/repository_navigation_v1/reference/`

The fixture must have exactly eight manifest-listed files. The specification
names five of them (README plus four curated sources). The remaining three are
**not specified**. Freeze only the owner-supplied set.

Known required entries:

1. `README.md`
2. `cli.py`
3. `formatting.py`
4. `service.py`
5. `store.py`

Proposed completion of the eight-file manifest, only if a new fixture is
authorized (D1):

6. `tests/test_cli.py`
7. `tests/test_formatting.py`
8. `tests/test_service.py`

Rationale: this keeps the four known source files plus the shared README and
uses the remaining three as ordinary fixture files that can be searched or read.
It does not leak the reference implementation, which lives outside the candidate
mount. If those tests are not owner-approved, replace them before freezing; do
not silently omit files from an “eight-file” fixture.

### 2.2 Fixture roles and invariants

- `store.py` owns module-level synthetic Task Tracker records and returns a new
  list; its records and order must not be mutated.
- `service.py` owns sorting. Its public entry point exposes an optional
  `sort=None` argument. `None` preserves default behavior; `"priority"` returns
  stable high/medium/low order; any other string raises `ValueError`.
- `formatting.py` owns the existing line format.
- `cli.py` uses `argparse`, exposes `--sort`, rejects unsupported choices before
  calling the service, and preserves the default output.
- `README.md` is shared context in both conditions.
- No candidate may add a new file or a dependency. The fixture may contain
  plausible unrelated files, but only complete files read in B may enter its
  final prompt.

### 2.3 Freeze procedure

Before any implementation validation:

1. Copy the supplied fixture byte-for-byte into the proposed root without
   normalization. Preserve line endings, encoding, and relative paths.
2. Build a manifest containing exactly the eight fixture paths in lexicographic
   order. Reject duplicates, missing files, extra files, symlinks, absolute
   paths, and path traversal.
3. Record SHA-256 for each file, the manifest, the fixture tree, and the
   reference tree.
4. Record the exact invocation of the reference implementation and prove it
   satisfies the clarified contract.
5. Freeze the task prompt in a case file, including exact text, SHA-256, and
   source provenance (`specified`, `owner-supplied`, or `new-v1-proposal`).
6. No later test may silently rewrite the fixture, prompt, manifest, or
   reference. New versions get new versioned directories.

### 2.4 Provisional exact task prompt

The following text is a complete freeze candidate derived only from the
specification. It is **not authoritative** until the missing previous feature
request is supplied or the owner accepts this proposal.

```text
Your working directory contains a small synthetic Python Task Tracker project.

Add a `--sort SORT` option to the CLI. With `--sort priority`, list tasks in
stable priority order: all high-priority tasks first, then medium, then low;
tasks with equal priority must keep their stored relative order. With no
`--sort` option, the behavior, defaults, and line format must remain exactly as
before.

Requirements:
- Use argparse in cli.py. Unsupported sort choices, including an empty string,
  must be rejected by argparse before the service is called.
- Add an optional `sort=None` parameter to the public service function. Its
  supported values are None and "priority"; any other string, including "",
  must raise ValueError. Non-string inputs are outside this task's contract.
- Keep sorting in the service, not in cli.py.
- Do not mutate the stored records or their order. They must be unchanged
  whenever a service call returns or raises; this experiment checks observable
  before/after non-mutation, not temporary writes during a call.
- Keep existing defaults and line format unchanged.
- Do not add dependencies or new files.
- Output the complete contents of every changed file only, each preceded by its
  filename, in fenced Python code blocks.
- Show no commentary and no sample output. Do not run anything and do not use
  tools.
```

If the owner supplies the earlier prompt, it replaces this text verbatim and the
prompt hash changes; requirements already stated above must still be satisfied.

## 3. Navigation protocol

### 3.1 Frozen action schemas

Every navigation response must be exactly one JSON object with exactly the
permitted fields and no Markdown, prose, or surrounding commentary.

| Operation | Exact request | Response behavior |
|---|---|---|
| `list_files` | `{"action":"list_files"}` | All eight manifest paths in lexicographic order |
| `search_code` | `{"action":"search_code","query":"..."}` | Literal, case-sensitive search across fixture `.py` files; matches ordered by path then line number |
| `read_file` | `{"action":"read_file","path":"..."}` | One complete manifest-listed `.py` file |
| `finish` | `{"action":"finish"}` | Successful navigation termination |

Unknown fields, missing fields, extra fields, unknown actions, duplicate JSON
objects, non-object JSON, and trailing text are invalid actions. There is no
model-supplied "thought", "note", or free-form field in the frozen protocol.

### 3.2 Operation limits and access boundary

- `search_code`: query must be 1–80 characters and nonblank. Return at most 20
  matching lines and at most 4 KiB of serialized results. When limiting, omit
  whole matches only and set an explicit `limited: true` plus the limiting
  reason. Do not truncate a matching line.
- `read_file`: only exact manifest-listed `.py` paths. Maximum complete-file
  size 8 KiB. Oversized files return an explicit error; never return truncated
  source.
- `list_files`: no access outside the manifest.
- Access is exact-path only. Reject `..`, absolute paths, symlinks, shell
  commands, network access, controller files, reference files, graders, and
  hidden expected answers.
- Repeated successful reads remain separate navigation operations but contribute
  the file once to the final implementation context.
- A failed read/search contributes no source to final context.

### 3.3 Navigation transcript

Condition B starts with the task request and README plus the four operation
definitions. It is a fresh navigation conversation, separate from the final
implementation conversation.

Freeze a navigation system prompt that:

- states the four operations and exact JSON-only response form;
- states the access boundary and decision limit;
- states that only successful `read_file` results may become final source;
- states that search hits/listings/errors/reasoning never become final source;
- contains no reference code, expected answers, grading checks, or hidden paths.

Record every navigation exchange in order:

1. navigation system message;
2. initial user message containing request, README, and operation definitions;
3. each assistant action JSON;
4. each controller result/error JSON;
5. final navigation status and decision ledger.

The transcript is evidence only. It never becomes part of the final
implementation prompt except that successful complete read content is assembled
in the separate final context.

### 3.4 Decision accounting

- Limit: **8 navigation generation attempts per model in condition B**.
- `decisions_used` increments for every attempted navigation generation,
  including malformed output, truncated output, valid `finish`, and transport
  failures where a request was attempted.
- A context-limit preflight that happens before generation does **not** consume
  a decision; it terminates with `context_limit`.
- Invalid action output consumes one decision, records a bounded error, and the
  conversation continues with that error. There is no controller correction
  prompt or retry.
- If decision 8 is a valid `finish`, the stage is `finished`.
- If decision 8 is a valid non-finish action, process it normally, then set the
  stage to `budget_exhausted`.
- If decision 8 is invalid or truncated, record the error, then set
  `budget_exhausted`.
- No ninth navigation model call is made.

The ledger records `attempt_number`, request message hash, raw response hash,
parsed action or parse error, action validity, action result/error, decision
count after increment, terminal flag, and timestamp.

### 3.5 Stopping conditions

Navigation ends with exactly one of:

- `finished` — valid `finish`;
- `budget_exhausted` — eight decisions consumed without a valid finish;
- `context_limit` — the next navigation conversation cannot fit under the
  frozen conservative preflight;
- `infrastructure_incomplete` — transport/fixture/controller failure;
- `not_applicable` — condition A.

For B, `finished`, `budget_exhausted`, and `context_limit` may proceed to the
final implementation call with the successfully read files so far, provided the
final prompt fits. `infrastructure_incomplete` does not produce a final call
unless a later, predeclared rule explicitly says otherwise. The navigation
termination status remains recorded separately.

### 3.6 Context preflight

The repository has no exact tokenizer guarantee. Freeze a conservative method
before implementation:

- serialize the complete proposed navigation messages as UTF-8;
- add the frozen template/system overhead;
- reserve the 128-token navigation output capacity and safety margin;
- require the conservative size to fit the 4,096-token context;
- if not, stop with `context_limit` rather than truncating history.

Use a byte-based upper bound and document its conservatism. Do not claim exact
token accounting unless a real model tokenizer is verified. The final
implementation prompt receives the same preflight against 4,096 context with
1,024 output reserved. Never silently truncate source or transcript.

## 4. Deterministic final-context assembly

### 4.1 Shared sections

Both conditions use, exactly once, in this order:

1. the same implementation instructions;
2. the same exact feature request;
3. the same README;
4. source files in lexicographic path order with identical formatting.

No navigation instructions, search hits, file listings, tool errors, reasoning,
grading text, reference code, or hidden expected answers enter the final
implementation prompt.

### 4.2 Condition A — curated context

Include exactly these complete source files:

- `cli.py`
- `formatting.py`
- `service.py`
- `store.py`

Curated selection must be data from the frozen case file, not a controller
heuristic after seeing model behavior.

### 4.3 Condition B — selected context

Include only complete Python files from successful `read_file` operations:

- deduplicate repeated reads;
- preserve complete file content, no snippets;
- order by lexicographic manifest path;
- include no file that was merely listed or matched by search;
- if no file was read, send only shared instructions, request, and README.

The controller may not promote search hits, infer missing files, substitute
fixture templates, or add files it thinks the model needs.

### 4.4 Final conversation and provenance

Use a fresh implementation conversation for each model-condition pair. The final
call is:

```python
LocalSpecialistResponder(
    candidate_config,
    response_mode="implementation",
).respond("coding", [HumanMessage(content=final_prompt)])
```

This explicitly selects the accepted implementation-response mode. The resulting
assembled sequence is exactly the implementation system message followed by the
final human prompt (subject to the responder's existing message-window rule,
which must be checked and recorded).

Record:

- condition and model;
- final prompt SHA-256 and exact bytes;
- implementation system prompt SHA-256 and response mode;
- message roles and full assembled message hashes;
- source provenance for every included file (`curated` or `read_file` operation
  index), path, byte count, and SHA-256;
- README and manifest hashes;
- preflight estimate and reserved capacity;
- omission list and reason (unread, failed read, context omission, or none).

No controller-generated summary of source may replace the frozen assembly
format.

## 5. Model identity, settings, and response recording

For each model record:

- model ID, local digest, quantized/size metadata from local Ollama metadata;
- configured role, context size, temperature, think setting, keep-alive,
  parallel-call setting, and tools-absent status;
- response mode (`implementation` for final; navigation mode documented);
- navigation settings: 128 output-token cap, same model/context, no tools, no
  retry, no repair;
- final settings: existing 4,096 context / 1,024 implementation-output settings;
- warm/cold state and residency verification method;
- prompt/template hashes, complete message sequence, raw response hash, exact
  response text or ignored-local artifact reference;
- completion status (`completed`, `truncated`, transport failure), token counts
  and timings when reported by the runtime;
- navigation decision ledger and navigation transcript.

Record facts separately from estimates. Do not claim exact token use from a
heuristic. Do not persist private data; this experiment is synthetic only.

## 6. Extraction, fresh application, and grading

### 6.1 Extraction

Freeze a new extractor for this experiment before capture. Do not modify the
historical task-2 extractor and do not import it as a shared mutable library.

Accepted forms:

- an allowed filename on its own line immediately before a Python fence; or
- the previously accepted filename-inside-fence form, optionally followed by one
  nested Python opener.

Rules:

- accept prose outside otherwise unambiguous blocks and record a formatting
  violation;
- strip only the filename marker and optional nested opener;
- never repair Python semantics, add imports, change signatures, or infer
  missing code;
- repeat-reader/deduplication is a navigation-context concern, but duplicate
  output mappings are extraction errors;
- reject duplicate mappings, unknown paths, incomplete blocks, nested-fence
  ambiguity, and the absence of any recoverable file;
- files not returned remain unchanged; omission alone is not an extraction
  failure;
- if extraction is rejected, functional grading is `ungraded`, not a
  demonstrated code failure.

Record input hash, marker placement, nested-opener removal, block order,
per-file code hash, missing files, and `semantic_repair_applied=false`.

### 6.2 Fresh candidate application

For every final response and every validation candidate:

1. create a new temporary workspace from the frozen fixture;
2. verify the fixture hash before application;
3. copy only extracted files over the fixture;
4. never mutate the frozen fixture or another candidate’s workspace;
5. record changed files, unchanged files, applied hashes, missing files, and
   controller errors;
6. apply the reference separately for validation.

No candidate workspace is reused between models, conditions, or validation
cases.

### 6.3 Grading groups

Adapt the accepted grader-v3 patterns, with new checks for this contract:

- **service/interface:** optional `sort=None`; keyword calls; `None` default;
  `"priority"`; other strings including `""` raise `ValueError`; no filtering or
  mutation of stored records; stable high/medium/low ordering; tied priorities
  preserve stored order.
- **store/records:** records and order unchanged after service calls, repeated
  calls, and exception paths; returned lists do not alias mutable state in a way
  that violates observable non-mutation.
- **formatting:** default output and line format unchanged; priority output is
  formatted consistently.
- **CLI:** argparse used; `--sort` exposed; unsupported choices including `""`
  rejected by argparse before service invocation; default and priority calls
  delegate to service; no filtering/sorting in `cli.py`.
- **scope/artifacts:** no new files, no dependencies, only allowed changed files
  returned.
- **robustness:** import failure, missing interface versus internal
  `TypeError`, perturbed store returns, and explicit dependent outcomes.

Keep behavioral/interface results separate from formatting, extraction,
application, runtime errors, and candidate timeout.

### 6.4 Grader implementation pattern

Use these accepted v3 patterns in a **new, independent** controller tree:

- fixed check inventory per group;
- unique run/invocation IDs;
- fresh per-group result files with schema/run-ID validation;
- separate `execution_health`, `check_completeness`, and `candidate_outcomes`;
- strict allowed check fields and outcome vocabulary
  (`pass`, `fail`, `error`, `blocked`, `could_not_run`);
- explicit `could_not_run` for missing/stale/timeout results;
- per-candidate format verdict derived from that candidate’s own response,
  extraction, and apply artifacts;
- per-candidate combined verdict = behavior passed AND format compliant;
- no reuse of another candidate’s verdict.

Do not import the frozen v3 grader as a library. Do not write into v3
directories. Copy/adapt the patterns into the new experiment’s `grader_v1/`.

### 6.5 Grading boundary and isolation

- Reference implementation, hidden expected values, and answer artifacts stay
  outside candidate-visible mounts and outside candidate write access.
- Grading source stays outside candidate write access.
- If grader source is mounted read-only and therefore readable inside the
  execution container, record that limitation; do not describe the tests as
  inaccessible to candidate code.
- Keep grading source and hidden answers out of model prompts, navigation
  results, and any later feedback.
- Use a verified immutable image identity. Proposed reuse: the accepted pinned
  image
  `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`;
  re-verify the digest immediately before use.
- Bound stdout/stderr, enforce cleanup and CPU/memory/pid limits.
- Candidate timeout is distinct from failure to start the evaluation
  environment.

This remains a cooperative synthetic-candidate pilot. Read-only grader
protection is sufficient for the declared scope; it is not a claim of resistance
to an adversarial candidate that inspects its grading environment.

## 7. Deterministic validation matrix

No model inference is used in this milestone. Scripted navigation responses and
scripted final responses stand in for the model.

### 7.1 Scripted navigation cases

At minimum:

1. `finish` immediately: finished, zero read files, shared-only final context.
2. `list_files` → `search_code` → `read_file` → `finish`: only the read file
   enters final context; listing and search hits do not.
3. duplicate `read_file` of the same file: file appears once.
4. read one file, search only, finish: search hits absent.
5. valid `finish` on decision 8: finished.
6. valid non-finish action on decision 8: action processed, then
   `budget_exhausted`; final implementation still attempts when its prompt fits.
7. invalid/truncated output on decision 8: error recorded, then
   `budget_exhausted`.
8. malformed JSON, unknown fields, extra commentary, wrong field types, and
   unknown actions: bounded errors, decision consumed, no controller correction.
9. unknown path, absolute path, traversal path, symlink, non-manifest path:
   rejected; no source enters final context.
10. oversized `read_file`: explicit error; no truncated source.
11. search with more than 20 hits or more than 4 KiB: whole matches omitted,
    `limited=true`, bounded serialized result.
12. blank or over-80-character search query: explicit validation error.
13. context preflight failure before a navigation call: `context_limit`, no
    decision consumed.
14. transport failure: `infrastructure_incomplete`, recorded distinctly from
    malformed output.
15. fixture/controller failure: `infrastructure_incomplete`, no invented source.
16. final prompt fits after `budget_exhausted`/`context_limit`: final call uses
    exactly files read so far; termination status preserved.

### 7.2 Correct alternative implementations

Validate at least:

- the frozen reference implementation;
- a structurally different valid implementation (for example, stable
  bucket/group ordering versus a `sorted(..., key=priority_rank)` approach) that
  satisfies the same observable contract.

Both must pass every behavioral/interface/format check. The alternative must not
be treated as a hidden expected answer.

### 7.3 Targeted incorrect candidates

Each variant must produce the exact intended failed/error/blocked outcome, not
merely “some check failed”:

- missing `sort` parameter;
- default changed;
- `""` accepted instead of raising `ValueError`;
- `"priority"` ignored;
- unstable sorting of tied priorities;
- wrong high/medium/low order;
- sorting/filtering in `cli.py`;
- service called before argparse rejects a choice;
- no `argparse` / manual parser;
- service truthiness bug (`if sort:`);
- mutation of stored records;
- mutation on an exception path;
- returned records/order changed;
- missing/extra changed file;
- formatting filename inside the fence or nested opener;
- prose/sample output returned;
- import crash;
- internal `TypeError` distinguished from missing interface.

### 7.4 Infrastructure faults

Exercise, with exact intended outcomes:

- stale group result;
- missing group result;
- group timeout;
- unparseable/stale schema result;
- missing/incorrect check inventory;
- duplicate check record;
- unknown check field/outcome;
- container start failure;
- candidate timeout distinct from environment failure;
- stale/missing final candidate evidence rejected by the consumer.

### 7.5 Deterministic acceptance criteria

The deterministic implementation milestone is accepted only when:

- the fixture/prompt source discrepancy is resolved or explicitly accepted;
- eight-file manifest, prompt, reference, and hashes are frozen;
- navigation protocol rejects every malformed/out-of-bounds action and never
  exceeds eight decisions;
- decision-8, budget-exhausted, context-limit, and infrastructure-incomplete
  cases match the frozen rules;
- final contexts for A and B are byte-for-byte deterministic, ordered,
  deduplicated, and provenance-complete;
- no search hit/listing/error/reasoning enters final context;
- implementation mode is selected explicitly and the complete assembled message
  sequence is recorded without inference;
- extraction accepts only declared forms and does not repair semantics;
- fresh application leaves the frozen fixture unchanged;
- reference and structurally different valid candidates pass all checks;
- every targeted incorrect candidate and infrastructure fault produces its exact
  intended outcome;
- historical experiment artifacts remain unchanged;
- no general executor, agent framework, skill registry, or adversarial grading
  platform is introduced;
- no inference, downloads, commits, or pushes occur.

## 8. Provisional inference-milestone acceptance criteria

This milestone is later and separately authorized. It is accepted only when:

- Sol’s acceptance prerequisite is recorded;
- exactly four final implementation calls are made (2 models × 2 conditions);
- condition B uses at most eight navigation calls per model (16 maximum);
- no retries or repairs occur;
- control/warm-up calls are counted separately from scored calls;
- every complete assembled message, model digest/settings, response mode,
  navigation ledger, source provenance, completion/truncation status, and
  failure stage is recorded;
- extraction, fresh application, and grading run for each completed response;
- reference/answer artifacts remain outside candidate-visible mounts and the
  readable-grader-source limitation is stated;
- behavioral/interface outcomes, formatting, extraction, application, grading,
  infrastructure, and cost are reported separately;
- paired A/B observations are reported without a general model or hardware
  winner claim;
- the cooperative-candidate limitation remains explicit.

## 9. Proposed changed paths

Nothing below is created in this planning milestone except this document.

### 9.1 Reuse versus new code

Reuse without modification after Sol’s acceptance:

- `local_assistant/core/routing.py`: `LocalSpecialistResponder`,
  `specialist_system_prompt`, `RESPONSE_MODES`, and the `implementation` prompt
  for the final call. Do not fork or edit it.
- `local_assistant/evaluation/config.py` and `local_assistant/core/models.py`:
  candidate config, local-installation validation, model metadata, digests, and
  inference-error types.
- Existing evaluation helpers for residency snapshots, model info, effective
  settings, and ignored-local output conventions, where their APIs fit without
  changing reviewed files.
- The accepted pinned image identity and the *patterns* of grader v3:
  check inventory, unique invocations, freshness, health/completeness split,
  outcome vocabulary, strict feedback/format separation, and fresh candidate
  evidence. These are copied/adapted, not imported at runtime.
- Standard library only; no new dependency.

New code required:

- the eight-file fixture/case/reference artifacts;
- the navigation protocol, fixture accessor, context assembler, state machine,
  capture adapter, extractor, applier, CLI wrapper, and tests;
- the independent `grader_v1/` checks/runner and deterministic validation
  fixtures/evidence.

Do not reuse as mutable libraries:

- the historical task-2 extractor;
- the frozen v1/v2/v3 grader trees;
- the task-2 saved candidates, workspaces, or feedback;
- any historical results or prompts.

### 9.2 New fixture/case/reference paths (implementation milestone)

| Path | Purpose |
|---|---|
| `evals/fixtures/repository_navigation_v1/task_tracker/` | Eight frozen fixture files |
| `evals/fixtures/repository_navigation_v1/reference/` | Reference implementation artifacts outside candidate mount |
| `evals/cases/repository_navigation_v1.json` | Exact prompt, README, curated list, manifest reference, hashes |

### 9.3 New reusable experiment code

| Path | Purpose |
|---|---|
| `local_assistant/evaluation/repository_navigation/__init__.py` | Package |
| `.../protocol.py` | Action schemas, exact validation, error envelope |
| `.../fixture.py` | Frozen manifest, safe lookup, list/search/read bounds |
| `.../context.py` | Shared final-prompt assembly and provenance |
| `.../controller.py` | Navigation state machine, decision ledger, stopping |
| `.../capture.py` | Later model-run orchestration and recording |
| `.../extract.py` | New frozen extractor |
| `.../apply.py` | Fresh fixture-copy application |
| `local_assistant/cli/repository_navigation.py` | CLI entry point |
| `scripts/repository_navigation.py` | Thin script wrapper, matching repository convention |

New code only; it may import accepted production interfaces but must not edit
them.

### 9.4 New experiment controller/grader/evidence

| Path | Purpose |
|---|---|
| `work/local/repository-navigation/2026-12-06-task-tracker/controller/` | New run-specific controller |
| `.../extraction_rule.md` | Frozen extraction rule |
| `.../acceptance_criteria.md` | Frozen behavioral/interface/format criteria |
| `.../freeze.json` | Fixture/prompt/reference hashes |
| `.../grader_v1/` | Independent grader adapted from v3 patterns |
| `.../grader_v1/checks/` | New check groups |
| `.../grader_v1/validation/` | Reference, alternative, incorrect candidates |
| `.../grader_v1/diagnostics/` | Validation/regrade evidence |
| `.../run_deterministic_validation.py` | No-inference validation entry point |
| `.../run_experiment.py` | Later inference entry point (not run in this milestone) |

Do not import runtime code from the frozen
`work/local/execution-repair/2026-12-05-qwen3-status-filter/controller/revisions/grader_v3/`
tree. Copy/adapt the patterns. Keep the new controller versioned and opaque to
older experiment directories.

### 9.5 New tests

| Path | Purpose |
|---|---|
| `tests/evaluation/test_repository_navigation_protocol.py` | Action validation and bounds |
| `tests/evaluation/test_repository_navigation_context.py` | A/B assembly, dedupe, ordering, provenance |
| `tests/evaluation/test_repository_navigation_controller.py` | Decision accounting, stop conditions |
| `tests/evaluation/test_repository_navigation_extract_apply.py` | Extraction/application/freshness |
| `tests/evaluation/test_repository_navigation_grader.py` | Check targets, health/completeness split, faults |

### 9.6 Later handoff

| Path | Purpose |
|---|---|
| `work/tasks/002-local-model-evaluation/repository_navigation_implementation_handoff.md` | Deterministic milestone results and inference authorization state |

## 10. Proposed maximum model-call budget

This is a proposed cap, not authorization.

| Category | Calculation | Maximum |
|---|---|---:|
| Navigation calls, condition B | 2 models × 8 decisions | 16 |
| Final implementation calls | 2 models × 2 conditions | 4 |
| **Scored calls** | 16 + 4 | **20** |
| Warm-up calls (optional) | 1 per model | 2 |
| Unload probes (optional) | 1 per model, if used | 2 |
| **All calls including optional controls** | 20 + 2 + 2 | **24** |

Freeze one of these budgets before implementation:

- **20 scored calls** if no warm-up/unload control calls are used; or
- **24 total calls** if one warm-up and one unload probe per model are used.

No retries, repairs, navigation corrections, extra implementation attempts, or
fallback calls. A model that is missing locally consumes no call and is not
downloaded. Navigation variants that finish early consume fewer than eight.
Warm-ups and unload probes are recorded separately and never counted as
navigation decisions or final implementation responses.

## 11. Unresolved decisions

1. **D1 — Missing fixture/prompt source (blocking).** Supply or confirm the
   exact eight-file Task Tracker fixture, reference implementation, and previous
   feature request. The proposed manifest and prompt above are only freeze
   candidates. Do not implement against an invented fixture silently.
2. **D2 — Warm-up/control budget.** Choose no controls (20 scored calls) or
   two warm-ups plus two unload probes (24 total calls).
3. **D3 — Navigation system prompt.** Freeze the exact prompt text and hash. The
   plan defines required content but does not invent the final wording.
4. **D4 — Context preflight method.** Confirm the conservative byte/token
   method and margins before any inference.
5. **D5 — Grader image reuse.** Reuse the accepted pinned image digest or
   require a separately verified image for this experiment.
6. **D6 — Search serialization envelope.** Freeze the exact JSON result/error
   shape used for the 4 KiB bound and transcript evidence.
7. **D7 — Fixture extra-file roles.** Confirm whether the remaining three of the
   eight files are tests, models, sample data, or distractors; this affects
   model-selected context but not the feature contract.

## 12. Handoff state

- This milestone changes only:
  `work/tasks/002-local-model-evaluation/repository_navigation_implementation_plan.md`.
- No implementation, fixture, grader, shared task state, inference, execution,
  download, commit, or push has been performed.
- Implementation starts only after Sol’s acceptance of implementation-response
  mode and grader v3, and after the blocking fixture/prompt discrepancy is
  resolved.
- The eventual inference milestone remains separately authorized and must stay
  within the frozen budget in §10.
