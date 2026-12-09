# Repository-navigation version 2 contract

Proposed for owner review. Inference is not authorised.

Run 002 produced zero task successes across four arms. Both Qwen3:8B replies
reached the behavior checks and failed. Both Qwen2.5-Coder:7B replies failed
extraction after copying the `=== name ===` heading shown on source files.
The required answer format uses a bare filename. The run-002 grades and
rejections stand under that run's frozen contract.

## Implementation message

Option (a) changes the presentation of supplied files in the implementation
user message. Append `"\n\n<file path=\"README.md\">\n"` to the exact request,
then append the full README and `"</file>"`. For each selected Python source,
append `"\n<file path=\"{path}\">\n"`, the complete source, and `"</file>"`.
Keep lexicographic path order and require a trailing newline in each
presented file. A missing newline raises `ValueError`. The user message
ends with `"</file>"`.

The parent freeze is
`6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a`.
Context amendment 1 approval is
`454f213539a3e60c8d4e7f565280e36e62ecea59f52d071eed85d62e2acb75c2`.
The task and request, case, manifest, fixture and reference trees, both
system prompts, both model digests, arms A and B, source selection and
provenance, and navigation protocol and prompts are inherited. Both
navigation headings retain their version 1 bytes. Navigation replies are
JSON actions in a separate conversation, and the approved eighth-request
bound depends on those exact bytes. Sections 6–8 of
`repository_navigation_experiment_v1.md` continue to govern extraction,
format compliance, grading, behavior checks, and result reporting. Reports
identify the selected contract and freeze.

Context amendment 1 retains the shared 5,126-token cap, 32-token runtime
parity allowance, and output reserves of 128 for navigation and 1,024
for implementation. The byte-policy vectors are frozen separately for
offline comparison. The approved call budget remains up to 16 navigation
calls and exactly four implementation calls for a complete experiment,
with zero controls, retries, repairs, or fallbacks. A scored run needs
clearance bound to the version 2 freeze and separate owner approval.

## Report and approval binding

Version 2 reports and clearances carry `contract_version: 2`. Version 1
output retains its original fields and omits `contract_version`.

The version 2 freeze names the context amendment approval that governs the
run. The amendment loader verifies the approval file against that hash.
The matrix runner, readiness audit, and experiment entry point refuse an
amendment with a different approval hash. The matrix runner also refuses
version 2 when no amendment is supplied.

## Risks and alternatives

- All four implementation prompts change. Qwen3 results can change as well,
  so keep version 2 results separate from run 002.
- The prior implementation token counts cover version 1 bytes. The planning
  estimate is about 60 additional tokens against roughly 3,000 tokens of
  headroom. This is unmeasured. The cap and the tight eighth-navigation
  bound carry over. Live preflight enforces the cap. The pinned-tokenizer
  recount and exhaustive 64-subset audit are outside this work.
- A model can still copy the tag format and fail extraction.
- Option (b), accepting the demonstrated headings in extraction, would
  change grading eligibility after seeing the rejected replies. With the same
  prompts and temperature zero, a new run could reproduce those replies.
  Option (b) is unimplemented. Presenting source as a complete answer-format
  example was also rejected because it would model unchanged input as the
  expected output and could encourage copying the supplied files.
