# ATELIER PHUONG — AI Tailor Handover
Ironhack AI Consulting & Integration Bootcamp · Project 1

## Problem and solution
Transfer bespoke suit consultations into a professional, traceable Notion dossier without retyping the garment specification. The existing offline Atelier app exports JSON. Python validates it, OpenAI summarizes explicit preferences, and Python preserves all original decisions and submits a page after operator review. Not a manufacturing authorization.

**Status (Day 2, Phase 2)** — Offline input validation now checks exact English option labels. Both original exports pass unchanged. See [initial validation](evidence/day2-input-validation.md), [catalog verification](evidence/day2-option-labels.md) and [contracts.md](contracts.md). The CLI, API clients and submission registry are still planned.

## Setup and offline tests
Target Python 3.11+. The existing `Day_1` Conda environment has Python 3.14.6 and all five packages pinned in [requirements.txt](requirements.txt). From the repository root in a Conda-enabled shell, run the following commands.

```bash
conda activate Day_1
python --version
python -m pip check
python -m pytest -q
```

For a fresh environment, install the direct dependencies with `python -m pip install -r requirements.txt` before checking and testing. Phase 2 uses Pydantic v2 and pytest. Requests, the official OpenAI SDK and python-dotenv are pinned for later phases.

## Validate one export offline

From the repository root, run this example without credentials.

```bash
python -c "from pathlib import Path; from src.input_validation import load_handover; print(len(load_handover(Path('examples/three-piece.json')).specifications))"
```

Expected output is `78`. Use `examples/two-piece.json` for the 66-row export. Call `load_handover(path)` for all file, schema, catalog and scope checks. It returns a Pydantic model whose `model_dump()` preserves the parsed input. Rejected inputs raise `InputError` with a stable `code` and a short diagnostic.

The [upstream catalog](contracts/atelier-handover-catalog-339c382.json) supplies all runtime field and option mappings. Each label must match its ordered ID exactly. Three-piece exports require both `vest` and `vestCount`. When closure is delegated, the exporter’s fallback only validates the label. The closure remains undecided.

`handover.neutral_button_rows` exposes the catalog row count separately from the original JSON. It is `None` for an absent or delegated count. A future summary may use it only for a selected count. Suggested or delegated closures cannot establish a customer's chosen closure or total buttons.

## Planned CLI (not implemented yet)
```bash
python -m src.integration examples/three-piece.json --validate-only
python -m src.integration --check-destination
python -m src.integration examples/three-piece.json --mock
python -m src.integration examples/three-piece.json --live
```
Default is mock. `--validate-only` has no network; `--check-destination` is an explicit read-only Notion check, without LLM or writes. Mock uses no real credentials. Before running `--live`, verify that the entire export is synthetic and free of personal or confidential data. Review the summary against the original rows before confirming the Notion write. Never execute live commands through the coding agent. All commands are targets until implemented and tested.

## Configuration
On Day 2, manually create a private Notion database `ATELIER PHUONG — Tailor Handover` with Name (title), Design ID (text), Content Hash (text), Status (select: Awaiting tailor review). Share only this database with an internal connection with read/insert capabilities. Obtain its **data source ID**, not the database ID. Copy `.env.example` to `.env` manually and enter credentials privately when needed. Never commit or paste secrets. See destination contract for the pinned API version and schema.

## File map
- `AGENTS.md`: concise coding-agent instructions; `contracts.md`: canonical integration contract.
- `contracts/` contains the upstream dictionary, generated runtime catalog, historical Day 1 allowlist and compact LLM prompt.
- `examples/`: original synthetic exports, invalid fixtures and clearly marked illustrative/mock API data.
- `src/input_validation.py` and `tests/test_input_validation.py` implement and test offline validation. `evidence/` contains sanitized check results.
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
