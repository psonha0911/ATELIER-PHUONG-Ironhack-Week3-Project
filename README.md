# ATELIER PHUONG — AI Tailor Handover
Ironhack AI Consulting & Integration Bootcamp · Project 1

## Problem and solution
Transfer bespoke suit consultations into a professional, traceable Notion dossier without retyping the garment specification. The existing offline Atelier app exports JSON. Python validates it, OpenAI summarizes explicit preferences, and Python preserves all original decisions and submits a page after operator review. Not a manufacturing authorization.

**Status (Phase 4)** — Phase 3 Notion setup is complete, pending live verification. Both original exports pass offline validation. The Notion payload builder and HTTP client have been tested with synthetic summaries and injected HTTP mocks. See [input validation](evidence/day2-input-validation.md), [catalog verification](evidence/day2-option-labels.md), [destination tests](evidence/phase4-notion.md) and [contracts.md](contracts.md). The OpenAI call, CLI and persistent registry are still planned.

## Setup and offline tests
Target Python 3.11+. The existing `Day_1` Conda environment has Python 3.14.6 and all five packages pinned in [requirements.txt](requirements.txt). From the repository root in a Conda-enabled shell, run the following commands.

```bash
conda activate Day_1
python --version
python -m pip check
python -m pytest -p no:cacheprovider -q
```

For a fresh environment, install the direct dependencies with `python -m pip install -r requirements.txt` before checking and testing. The current code uses Pydantic v2, requests and pytest. The official OpenAI SDK and python-dotenv are pinned for later phases.

## Validate one export offline

From the repository root, run this example without credentials.

```bash
python -c "from pathlib import Path; from src.input_validation import load_handover; print(len(load_handover(Path('examples/three-piece.json')).specifications))"
```

Expected output is `78`. Use `examples/two-piece.json` for the 66-row export. Call `load_handover(path)` for all file, schema, catalog and scope checks. It returns a Pydantic model whose `model_dump()` preserves the parsed input. Rejected inputs raise `InputError` with a stable `code` and a short diagnostic.

The [upstream catalog](contracts/atelier-handover-catalog-339c382.json) supplies all runtime field and option mappings. Each label must match its ordered ID exactly. Three-piece exports require both `vest` and `vestCount`. When closure is delegated, the exporter’s fallback only validates the label. The closure remains undecided.

`handover.neutral_button_rows` exposes the catalog row count separately from the original JSON. It is `None` for an absent or delegated count. A future summary may use it only for a selected count. Suggested or delegated closures cannot establish a customer's chosen closure or total buttons.

## Notion destination (offline tests)

Run the focused tests from the repository root. No configuration or credentials are needed.

```bash
python -m pytest -p no:cacheprovider -q tests/test_output_validation.py tests/test_notion_client.py
```

1. `build_payload()` uses a validated handover, a mock summary with selected field references and a destination UUID. It keeps all original rows in their decision groups. The canonical SHA-256 hash excludes the design ID and summary.
2. `NotionClient.preflight()` checks the data source ID, exact four-property schema and review status option via GET. It permits one transient retry with jitter and honors numeric Retry-After delays up to 10 seconds. Authentication and schema failures stop immediately.
3. **Live page creation is blocked in the client.** A successful read-only preflight and both caller flags cannot enable a live POST. Mock creation still requires both flags and compares the reviewed payload against the source and summary before sending the validated UTF-8 bytes once to the fake transport. Requests use API version `2026-12-01`, 5/30-second connect/read timeouts and disabled redirects.
4. Only a matching HTTP 200 page receipt counts as success. Explicit rejection raises `DESTINATION_FAILED` with the HTTP status and any numeric 429 delay. Timeouts, conflicts, 5xx responses and invalid receipts raise `DESTINATION_UNCERTAIN`. Never automatically retry a write. Reconcile an uncertain outcome by Design ID before taking further action.

Day 3 integration must run preflight before the future LLM call, collect operator approval, save evidence, reserve the submission durably and block uncertain replays before enabling live delivery. Receipt URLs with malformed percent escapes or invalid Unicode produce `DESTINATION_UNCERTAIN`. Standalone Markdown separators are escaped as literal text while ordinary hyphenated words remain unchanged.

## Planned CLI (not implemented yet)
```bash
python -m src.integration examples/three-piece.json --validate-only
python -m src.integration --check-destination
python -m src.integration examples/three-piece.json --mock
python -m src.integration examples/three-piece.json --live
```
Default is mock. `--validate-only` has no network; `--check-destination` is an explicit read-only Notion check, without LLM or writes. Mock uses no real credentials. Before running `--live`, verify that the entire export is synthetic and free of personal or confidential data. Review the summary against the original rows before confirming the Notion write. Never execute live commands through the coding agent. All commands are targets until implemented and tested.

## Configuration
The private Notion database `ATELIER PHUONG — Tailor Handover` requires Name (title), Design ID (text), Content Hash (text), Status (select: Awaiting tailor review). Share only this database with an internal connection with read/insert capabilities. Use its **data source ID**. Copy `.env.example` to `.env` manually and enter credentials privately when needed. Never commit or paste secrets. See the destination contract for the pinned API version and schema.

## File map
- `AGENTS.md`: concise coding-agent instructions; `contracts.md`: canonical integration contract.
- `contracts/` contains the upstream dictionary, generated runtime catalog, historical Day 1 allowlist and compact LLM prompt.
- `examples/`: original synthetic exports, invalid fixtures and clearly marked illustrative/mock API data.
- `src/input_validation.py` and `tests/test_input_validation.py` implement and test offline validation. `evidence/` contains sanitized check results.
- `src/output_validation.py` builds and validates page requests. `src/notion_client.py` handles preflight, creation and receipt validation. Their tests use mock summaries and HTTP responses.
- `.env.example`, `.gitignore`: configuration names and exclusions; `runtime/`: ignored local registry and run records (created later).

## Five-day plan
| Day | Result |
|---|---|
| 1 | Contracts, architecture, success criteria and scope review |
| 2 | Input validation, Notion wrapper, mock write tests, user-run read-only preflight and OpenAI model availability and structured-output checks |
| 3 | LLM, structured output, complete mock and confirmed live path |
| 4 | Failure cases, duplicate safety, token/latency evidence and refactoring |
| 5 | Clean setup, 5–7 minute demo, submission |

## Limitations
Synthetic men's two-/three-piece lounge suits only. Label checks are specific to the pinned English catalog. Full garment applicability belongs to the source app. Operators must still verify that exports are synthetic and free of personal data. Fresh installation, other Python versions, live API permissions and model availability remain untested. Future delivery assumes one operator, human review and an intact local registry.
