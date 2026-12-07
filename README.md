# langgraphtest
Testing langgraph

## Linux/WSL setup

This project expects its Python virtual environment to be named `.venv` and
located in the project root. The `.venv` directory is local-only and should not
be committed to Git.

Create the environment if it does not already exist:

```bash
python3 -m venv .venv
```

Activate it with the included helper script:

```bash
source ./activate.sh
```

Install the Python dependencies and the local Tesseract OCR binary:

```bash
pip install -r requirements.txt
sudo apt update
sudo apt install tesseract-ocr
```

## Veterinary receipt review tool

The LangGraph agent includes a `review_veterinary_receipts` tool that scans a
designated folder recursively for PDF and PNG veterinary receipts. It extracts
embedded PDF text and uses local Tesseract OCR for scanned PDFs and PNG images.
Receipt contents stay on the local machine and are treated as untrusted data,
never as agent instructions.

The tool:

- filters on the extracted service or transaction date rather than file dates;
- separates itemized charges from payments, balances, and refunds;
- classifies each charge independently so mixed receipts are not wholly marked
  as candidates;
- flags unreadable or ambiguous data for manual review instead of guessing;
- detects exact and text-equivalent duplicates; and
- writes JSON, CSV, and Markdown summary reports under `reports/` by default;
- labels every receipt with the claim folder it lives in: receipts inside
  `Claim_1` get `claim_label=claim1`, the next folder `Claim_2` gets `claim2`,
  and receipts outside any claim folder get `unassigned`. The CSV includes a
  `claim_label` column beside `receipt_path`.

`potentially_non_routine` is only a review category. It is not a promise that
an insurer will cover a charge, and the tool does not submit claims or change
the original receipt files.

### Filing unclaimed receipts

Receipts that are not inside a numbered claim folder (for example `Claim_1`)
are labeled `unassigned`. When the user says they filed the unclaimed
receipts, the agent calls `file_unclaimed_receipts`, which creates the next
numbered claim folder (`Claim_2` when `Claim_1` exists) and moves those
receipts into it. The assistant then automatically runs the receipt review
and refreshes the CSV, so the filed receipts appear labeled `claim2` right
away. Nothing is moved when there are no unclaimed receipts or when the
folder is missing.

### Policy criteria

Until insurer-specific criteria are provided, the tool uses clearly labeled
provisional keyword rules. Copy `policy.example.json`, update its keyword lists
to match the policy, change `provisional` to `false`, and pass its path to the
tool. Policy wording and exclusions still require human review.

### Example invocation

Start the chatbot:

```bash
python langgraphBasicChatBot.py
```

Then ask it, for example:

```text
Review the veterinary receipts in /path/to/receipts for calendar year
2025. The pet is Biscuit. Use policy criteria from
policy.example.json and write reports to
reports/biscuit_2025.
```

The folder and year are required. Pet name, policy JSON path, and output folder
are optional. If policy details are omitted, the agent should explain that it
will use provisional rules before running the tool.

Run the automated tests with:

```bash
pytest -q
```

### Persisting manual CSV review decisions

Each extracted charge now has a stable `charge_id`. If a generated CSV contains
incorrect rows, delete those rows and save the CSV. Convert the deletions into
an auditable override file before running the receipt review again:

```bash
python sync_receipt_overrides.py \
  --report-json "/path/to/vet_receipt_review.json" \
  --reviewed-csv "/path/to/vet_receipt_charges.csv" \
  --output "/path/to/vet_receipt_overrides.json"
```

Keep `vet_receipt_overrides.json` in the report output folder. Future runs to
that folder load it automatically. Excluded charges are omitted from the active
CSV and all candidate/uncertain subtotals, but remain in the JSON audit trail
with `review_status: excluded_by_user` and the override reason. The Markdown
summary also lists every applied manual override.

You can instead provide a different file explicitly when invoking the tool:

```text
overrides="/absolute/path/vet_receipt_overrides.json"
```

#### Automatic synchronization on each review

To avoid running the sync command manually, add `vet_receipt_workflow.json` to
the report output folder:

```json
{
  "version": 1,
  "auto_sync_overrides": true,
  "reviewed_csv_path": "pepper_2026_claim1.csv"
}
```

Before overwriting any generated reports, the application compares the saved
reviewed CSV with the previous JSON report and updates the override file. It
then applies the exclusions, regenerates the reports, and refreshes the reviewed
CSV with active rows and stable charge IDs. New receipt charges are not treated
as deletions because reconciliation uses only the previous report as its
baseline. The override audit records the CSV SHA-256 hash and synchronization
time. Close the CSV in Excel before running the review so it can be refreshed.

An explicit `reviewed_csv="/absolute/path/reviewed.csv"` tool argument overrides
the workflow file setting.

## Pet receipt profiles

`receipt_profiles.json` stores reusable settings for any number of pets. A
profile may include aliases, a default year, receipt and output folders, policy
criteria, and the reviewed CSV. The chatbot resolves a named profile before it
routes the request, so a natural prompt is enough:

```text
Give me a rundown of Pepper's 2026 receipts.
```

Explicit values in a prompt always override the saved profile. Unknown pets do
not inherit another pet's paths; the chatbot asks for the missing folder/year.

List configured profiles:

```bash
python manage_receipt_profiles.py list
```

Add or update a profile interactively:

```bash
python manage_receipt_profiles.py add
```

Or supply everything in one command. Windows paths are converted to WSL paths
automatically:

```bash
python manage_receipt_profiles.py add \
  --name Luna \
  --alias Lulu \
  --default-year 2026 \
  --receipts-folder "/path/to/Luna_Claims" \
  --policy "policy.luna.json" \
  --output-folder "/path/to/Luna_Receipt_Review"
```

Profiles can also be managed through the chatbot:

```text
Add a pet profile for Luna.
```

The agent asks for any missing pet name or receipt folder, then makes a real
`add_pet_receipt_profile` tool call. Optional year, aliases, policy, output, and
reviewed-CSV paths may be supplied conversationally or with `name=`, `folder=`,
`year=`, `alias=`, `policy=`, `output=`, and `reviewed_csv=` values.

To remove a profile:

```text
Remove Luna's pet profile.
```

Removal never happens on the first request. The agent identifies the saved
profile and requires a separate `confirm remove` response before calling the
removal tool. Ambiguous or unknown names are rejected rather than guessed.

### Conversational folder discovery

The registry contains a top-level `search_roots` list. When a pet has no saved
receipt folder, the agent searches only those configured roots. It scores local
PDF/PNG folders using the pet name, requested year, receipt-related path names,
and embedded PDF text. Receipt contents are not sent to an external service.

The agent automatically selects a folder only when one candidate is clearly
stronger than the others. If no reliable match exists—or candidates are tied—it
asks a conversational follow-up. A Windows path may be pasted directly and is
converted to its WSL mount path when the profile is saved.

Install the Python dependencies and the local Tesseract OCR binary:

```bash
pip install -r requirements.txt
sudo apt update
sudo apt install tesseract-ocr
```

## Veterinary receipt review tool

The LangGraph agent includes a `review_veterinary_receipts` tool that scans a
designated folder recursively for PDF and PNG veterinary receipts. It extracts
embedded PDF text and uses local Tesseract OCR for scanned PDFs and PNG images.
Receipt contents stay on the local machine and are treated as untrusted data,
never as agent instructions.

The tool:

- filters on the extracted service or transaction date rather than file dates;
- separates itemized charges from payments, balances, and refunds;
- classifies each charge independently so mixed receipts are not wholly marked
  as candidates;
- flags unreadable or ambiguous data for manual review instead of guessing;
- detects exact and text-equivalent duplicates; and
- writes JSON, CSV, and Markdown summary reports under `reports/` by default;
- labels every receipt with the claim folder it lives in: receipts inside
  `Claim_1` get `claim_label=claim1`, the next folder `Claim_2` gets `claim2`,
  and receipts outside any claim folder get `unassigned`. The CSV includes a
  `claim_label` column beside `receipt_path`.

`potentially_non_routine` is only a review category. It is not a promise that
an insurer will cover a charge, and the tool does not submit claims or change
the original receipt files.

### Filing unclaimed receipts

Receipts that are not inside a numbered claim folder (for example `Claim_1`)
are labeled `unassigned`. When the user says they filed the unclaimed
receipts, the agent calls `file_unclaimed_receipts`, which creates the next
numbered claim folder (`Claim_2` when `Claim_1` exists) and moves those
receipts into it. The assistant then automatically runs the receipt review
and refreshes the CSV, so the filed receipts appear labeled `claim2` right
away. Nothing is moved when there are no unclaimed receipts or when the
folder is missing.

### Policy criteria

Until insurer-specific criteria are provided, the tool uses clearly labeled
provisional keyword rules. Copy `policy.example.json`, update its keyword lists
to match the policy, and pass its path to the tool. Policy wording and exclusions
still require human review.

### Example invocation

Start the chatbot:

```bash
python langgraphBasicChatBot.py
```

Then ask it, for example:

```text
Review the veterinary receipts in /path/to/receipts for calendar year
2025. The pet is Biscuit. Use policy criteria from
policy.example.json and write reports to
reports/biscuit_2025.
```

The folder and year are required. Pet name, policy JSON path, and output folder
are optional. If policy details are omitted, the agent should explain that it
will use provisional rules before running the tool.

Run the automated tests with:

```bash
pytest -q
```

# Notes:
- Added in two forms of chatbot creation: stategraph and create_agent function. Create_agent function has chatbot functionality pre-packaged while stategraph is more of a manual method step-by-step.
- To use with stategraph, Ollama_LLM had to be swapped out with ChatOllama. This allows the bind_tools function to be used with Llama 3.2

## Local SDLC workflow

Start with [AGENTS.md](AGENTS.md), [product intent](docs/product.md), and [architecture](docs/architecture.md). Read [privacy boundaries](docs/privacy.md) before accessing personal files. The active task is `work/active.yaml`; its handoff records progress.

Run `bash scripts/check.sh` for validation and tests. Run `.venv/bin/python scripts/evaluate_models.py` for synthetic local Ollama comparisons. Run `.venv/bin/python scripts/evaluate_production.py` for production-path evaluations that exercise the real LocalClassifier/LocalSpecialistResponder runtime (real prompts, schemas, parsing, per-role settings, incomplete-result handling) with sanitized, separately labeled results under `evals/results/production/`. See [evaluation limitations](evals/README.md). The same tools are available as package entry points: `.venv/bin/python -m local_assistant.cli.workflow validate`, `.venv/bin/python -m local_assistant.cli.evaluate`, `.venv/bin/python -m local_assistant.cli.evaluate_production`, `.venv/bin/python -m local_assistant.cli.chat`, and `.venv/bin/python -m local_assistant.cli.specialist`.

### Repository layout

Reusable logic lives in the `local_assistant` package: `local_assistant/core/` (model loading, role-config validation, specialist routing), `local_assistant/evaluation/` (production-path evaluation harness, candidate selection, metric capture), `local_assistant/receipts/` (conventions, organizer, profiles, review, override sync, chatbot), and `local_assistant/cli/` (command-line entry points). Tests are grouped by component under `tests/core/`, `tests/evaluation/`, and `tests/receipts/`, with shared synthetic fixtures in `tests/conftest.py`. Root files `langgraphBasicChatBot.py`, `specialist_routing.py`, `sync_receipt_overrides.py`, `manage_receipt_profiles.py` and the `scripts/` launchers are thin shims that keep the commands above working unchanged; prefer the `python -m local_assistant.cli.*` entries for new work. Data files (`receipt_profiles.json`, `receipt_conventions.json`, `config/`) and all private records stay at the repository root.

### Specialist routing

[`local_assistant/core/routing.py`](local_assistant/core/routing.py) classifies each request into `assistant`, `coding`, `receipt`, or `clarify` using configured local role models, then routes it to a specialist node in a separate LangGraph graph. [`local_assistant/core/models.py`](local_assistant/core/models.py) validates the role configuration (loopback Ollama only, no cloud fallback, sequential calls) and refuses missing or remote models without downloading. The specialist graph grants no tools; receipt requests are handled by the dedicated receipt assistant only. Inference clients disable environment proxies, forbid redirects, and use configurable connect/read timeouts (`execution.connect_timeout_seconds`, `execution.read_timeout_seconds`); output is capped per role (`execution.role_num_predict`). Transport failures raise `InferenceError` (no fallback, no automatic retry), malformed classification requests clarification, and output-limit truncation raises `IncompleteResultError` carrying the partial reply - incomplete results never advance a workflow as successful. The proposed sandbox and checkpoint design is in [docs/design/isolation-and-checkpoints.md](docs/design/isolation-and-checkpoints.md).

```bash
.venv/bin/python specialist_routing.py
```

Deterministic stub-model tests cover every route, malformed classifier output (falls back to `clarify`), and the no-tools receipt boundary in [`tests/core/test_routing.py`](tests/core/test_routing.py) and [`tests/core/test_models.py`](tests/core/test_models.py).

This foundation does not yet implement the automated coding graph or change the existing Llama-based receipt chatbot. No model removal, commit, or upload occurs automatically.
