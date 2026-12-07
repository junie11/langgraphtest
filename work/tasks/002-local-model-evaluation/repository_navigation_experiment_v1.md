The eight-file Task Tracker fixture and the reference implementation remain unchanged.

### 1. Objective and limits

Question: Can each incumbent local model select useful repository context and then implement a small feature?

Compare:

- A — Curated context: relevant source supplied.
- B — Model-selected context: the model uses bounded navigation operations to select source.

Use Qwen3:8B and Qwen2.5-Coder:7B, producing four implementation responses, with no repair attempts.

This is a feasibility pilot. Differences are paired observations on one fixture, not proof of causation, general model rankings, or laptop requirements.

### 2. Clarified feature contract

Keep the previous feature request, adding these explicit definitions:

> The public service parameter sort accepts str | None. Supported values are None and "priority"; other strings, including "", must raise ValueError. Non-string inputs are outside this task’s contract.
>
> Stored records and their order must be unchanged when a service call returns or raises. This experiment checks observable before/after non-mutation, not temporary writes during a call.
>
> Unsupported CLI sort choices must be rejected by argparse before the service is called. A crash in the service does not satisfy that requirement.

Retain all previous requirements: stable high/medium/low ordering, unchanged defaults and line format, optional service argument, sorting in the service, no dependencies or new files, and complete changed-file output.

The supplied reference solution satisfies these clarified requirements.

### 3. Exactly what enters final context

Every implementation prompt contains, once:

1. The same implementation instructions.
2. The same feature request.
3. The same README.
4. Source files in lexicographic path order, using identical formatting.

Condition A includes:

cli.py
formatting.py
service.py
store.py

Condition B includes only complete Python files returned by successful read_file operations.

Search hits, listings, errors, navigation instructions, and navigation reasoning remain in the navigation transcript. They do not enter the implementation prompt. Repeated reads include the file only once.

The controller must not promote search hits into full files or add files it thinks the model needs. If no files were read, the implementation receives only the shared instructions, request, and README.

Use a fresh implementation conversation in both conditions. Record the exact final prompt and its source provenance.

### 4. Navigation protocol

Condition B starts with the request, README, and these four operations:

{"action":"list_files"}
{"action":"search_code","query":"list_tasks"}
{"action":"read_file","path":"service.py"}
{"action":"finish"}

Require one JSON object, exact permitted fields, and no surrounding commentary.

| Operation | Defined behavior |
|---|---|
| list_files | Return all eight manifest-listed paths in lexicographic order |
| search_code | Literal, case-sensitive search across fixture .py files; order matches by path, then line number |
| read_file | Return one complete manifest-listed .py file |
| finish | End navigation successfully |

Search queries must contain 1–80 characters and be nonblank. Return at most 20 matching lines and 4 KiB of serialized results. Omit whole matches when limiting output and explicitly report that results were limited.

File reads are limited to 8 KiB. The proposed files fit; oversized files produce an explicit error rather than truncated source.

Access boundary: exact manifest paths only, with no traversal, absolute paths, symlinks, shell commands, network access, or access to controller/grader files.

### 5. Budgets and termination

Proposed settings:

- Maximum eight navigation generation attempts.
- Maximum 128 output tokens per navigation attempt.
- Existing 4,096 context / 1,024 implementation-output settings.
- No inference retries or repairs.

Each attempted navigation generation consumes a decision, including malformed output, truncation, and finish.

- A valid finish, including on decision eight, yields finished.
- Otherwise, process the eighth valid action normally, then yield budget_exhausted.
- Invalid requests return bounded errors; no controller correction.
- If the next conversation cannot fit, stop with context_limit.
- Unexpected transport, fixture, or controller failures yield an infrastructure-incomplete run.

For budget_exhausted or context_limit, the final implementation may proceed with successfully read files so far, provided its own prompt fits. Preserve the navigation termination status.

Preflight is a prerequisite: establish a trustworthy method for checking serialized context size and reserved generation capacity. If exact accounting is unavailable, document a conservative method and its limits before inference. Do not silently truncate history or source.

### 6. Extraction and formatting

Freeze the response grammar and extraction implementation before capture.

Format compliance requires each changed filename immediately before its Python fence, with no additional commentary or sample output.

Functional grading may still proceed after a format violation, but only under explicitly predefined recovery rules:

- Accept an allowed filename immediately before its block.
- Also accept the previously encountered filename-inside-fence layout, optionally followed by one nested Python opener.
- Permit prose outside otherwise unambiguous blocks, recording a formatting failure.
- Never alter Python semantics or infer missing code.
- Reject duplicate mappings, unknown paths, incomplete blocks, nested-fence ambiguity, or absence of any recoverable file.

Apply extracted files to a fresh fixture copy. Files not returned remain unchanged; omission alone is not an extraction failure.

If extraction is rejected, report functional correctness as ungraded, not as a demonstrated code failure.

### 7. Grading and evidence boundaries

Retain the earlier behavioral checks, with these refinements:

- Grade observable behavior rather than a particular sorting algorithm.
- Exercise service calls by keyword.
- Verify CLI argument rejection before service invocation.
- Test tied priorities, varied input orders, empty input, single records, and unsupported strings.
- Check before/after non-mutation across repeated calls.
- Validate with the reference, a structurally different valid implementation, and the deliberately incorrect variants.

Use the right isolation claim:

- Reference code and answer artifacts remain outside candidate-visible mounts.
- Graders remain outside candidate write access.
- If grader source is readable inside the execution container, explicitly record that limitation. Do not describe those tests as inaccessible to candidate code.
- Keep grading source and hidden answers out of model prompts, navigation results, and any later feedback.

For this bounded synthetic pilot, read-only grader protection can be accepted without claiming resistance to an adversarial candidate that inspects its grading environment. Stronger hidden-test isolation is a separate engineering requirement.

Execute a verified immutable image identity, bound stdout/stderr, and enforce cleanup and resource limits. Candidate timeouts are distinct from failures to start the evaluation environment.

### 8. Results to record

Keep these separate:

| Stage | Examples |
|---|---|
| Navigation | Finished, exhausted budget, context limit, not applicable |
| Implementation generation | Completed, truncated, transport failure |
| Formatting | Compliant or specific violations |
| Extraction | Accepted, rejected with reason |
| Application | Applied successfully or controller failure |
| Grading | Behavioral/interface outcomes, runtime errors, candidate timeout |
| Infrastructure | Healthy or explicit failure |
| Cost | Navigation, implementation, grading, and total elapsed time |

Also record model digest, quantization, runtime/settings, warm/cold state, token counts, exact context, and memory measurement method.

Do not equate missing a particular file with navigation failure: the model may solve the task using less information. Describe observed context and outcomes first; label failure explanations as hypotheses where appropriate.

### 9. Implementation handoff

Pro’s next assignment, after task 2, should be deterministic implementation only:

1. Create and freeze the synthetic fixture and task contract.
2. Implement the bounded navigation adapter and context assembler.
3. Adapt extraction and isolated grading without changing historical experiments.
4. Validate using scripted synthetic navigation responses and known candidate implementations.
5. Exercise malformed actions, duplicate files, decision-eight behavior, budget exhaustion, context overflow, output limits, and timeouts.
6. Produce the exact planned run matrix and estimated maximum call count.

Stop before model inference. Review the deterministic implementation first, then authorize the four implementation responses plus bounded navigation calls.

This keeps the next milestone focused on whether the experiment works correctly before spending model calls or drawing conclusions about hardware.
