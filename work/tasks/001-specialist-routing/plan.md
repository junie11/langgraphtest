# Plan

## Foundation
- [x] Shared instructions, product/design/privacy docs, model roles, and handoff format.
- [x] Local synthetic evaluation and workflow validation commands.
- [x] Record actual checks and evaluation outcomes in review.md.

## Automated runtime, next milestone
- [x] Validated local model factory: reject hosted endpoints and missing models; no downloads.
- [x] Typed classifier and specialist nodes in a separate module; preserve receipt behavior.
- [x] Stub-model tests for routing, malformed output, and permission boundaries.
- [ ] Isolated worktree and restricted execution before running generated code.
- [ ] Persistent checkpoints, exclusive ownership, side-effect records, resume validation.
- [ ] Bounded verification/review/repair transitions and interruption tests.
- [ ] Broader synthetic implementation evaluations; propose model changes from evidence.

Baseline: 38 tests passed; test_receipt_organizer.py::test_apply_refuses_name_collision failed because FileExistsError was not raised. Investigate separately; do not hide the failure or modify personal data.

At handoff verify branch, HEAD, and dirty paths. Check results apply only to the tested state. This plan does not authorize commits, uploads, private-data access, or model removal.
