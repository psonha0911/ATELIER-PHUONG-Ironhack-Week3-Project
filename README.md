# ATELIER PHUONG — AI Tailor Handover
Ironhack AI Consulting & Integration Bootcamp · Project 1

## Problem and solution
Transfer bespoke suit consultations into a professional, traceable Notion dossier without retyping the garment specification. The existing offline Atelier app exports JSON. Python validates it, OpenAI summarizes explicit preferences, and Python preserves all original decisions and submits a page after operator review. Not a manufacturing authorization.

**Status (Day 1):** contracts and synthetic fixtures prepared; documentation review only. No Python implementation, API connection or dependency installation yet. See [contracts.md](contracts.md) for the architecture diagram, trust boundaries, rules and acceptance tests. The original source app is a separate project and is not modified here.

## Setup (planned for Day 2)
Use Python 3.11+ with compatible dependencies. Reuse the existing `Day_1` Conda environment if compatible; verify with `python --version` and `python -m pip --version`. If dependency support is missing, use a separate Python 3.12 environment instead of altering existing labs. After dependencies are verified, record tested versions in requirements.txt; do not invent pins.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

Dependencies: Pydantic v2, requests, official OpenAI SDK, python-dotenv, pytest; standard library for JSON, hashing and SQLite. No server, vector DB or agent framework.

## Run (planned, not implemented today)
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
- `contracts/`: original dictionary, derived catalog and compact LLM prompt.
- `examples/`: original synthetic exports, invalid fixtures and clearly marked illustrative/mock API data.
- `src/`, `tests/`: implementation to follow; `evidence/`: source tests and sanitized evidence.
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
Synthetic men's two-/three-piece lounge suits only; one operator and intact local registry. Source app owns garment rules and full option-label semantics. AI summary needs human review. Live API permissions, model availability and dependency compatibility remain untested. No automatic revision updates or exactly-once guarantee across machines.
