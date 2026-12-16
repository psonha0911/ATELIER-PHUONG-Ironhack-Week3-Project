# AGENTS.md — Project 1

## Goal and scope
Integrate offline ATELIER PHUONG handover JSON with one private Notion data source. OpenAI summarizes selected preferences. Python owns facts, validation, IDs, routing and delivery. Synthetic men's lounge suits only. Keep the Ironhack CLI independently reproducible. The optional GUI runs on localhost for one operator and defaults to offline mock. Phase 4 implements guarded live mode and verifies it with injected providers. The operator runs actual GUI live verification during Phase 5. No public hosting, agents, MCP, RAG, extra providers, payments, PDF/image generation, tailoring rules engine or page updates.

## Read only what is needed
- `contracts.md`: authority for integration behavior, limits, errors and acceptance.
- `contracts/HANDOVER.md` documents the export. Use only `contracts/atelier-handover-catalog-339c382.json` at runtime for IDs, English labels, multiplicity and vestCount context. Keep mappings in the generated catalog.
- Use delegated vest fallback only for label validation. Preserve original rows. For a selected vestCount with an unselected closure, project neutral button rows without inferring closure or total buttons.
- `contracts/llm-prompt.txt`: sole runtime instruction text. `README.md`: status and commands.
- `examples/`: inspect the relevant fixture; `evidence/`: consult only relevant checks.
Read the full contract once, then only relevant sections. Do not repeat requirements in prompts or reread unchanged large files. Report conflicts.

## Implementation map
- `src/input_validation.py`: strictly validate JSON from a path or uploaded bytes and project selected rows.
- `src/llm_transform.py`: one OpenAI wrapper and prompt; record usage.
- `src/output_validation.py`: validate LLM result, build/validate Notion payload.
- `src/dossier.py`: deterministic tailor-facing Markdown and lossless technical appendix. Keep source validation and option mappings in the pinned catalog. Display labels may use catalog field IDs and fall back to the original label.
- `src/notion_client.py`: preflight, create and validate receipt.
- `src/registry.py`: persistent duplicate state (SQLite). `src/workflow.py`: inspect, prepare review and deliver. `src/integration.py`: CLI configuration, terminal confirmations and reporting.
- `src/provider_config.py`: shared server-side settings and client factories. `src/gui_controller.py`: server-owned draft and action claims. `src/gui.py`: Streamlit presentation. Install the optional GUI from `requirements-gui.txt`.
- `src/confirmation.py` handles privacy attestation and delivery review. `src/operator_messages.py` provides safe next actions for stable error codes.
- `src/evidence.py` persists sanitized request and outcome records. `tests/` contains offline pytest coverage.
Use small functions, descriptive snake_case, type hints, explicit imports, pure helpers, concise docstrings and comments explaining why. Keep main flow linear; DRY without premature abstraction. No hidden I/O or global mutable state.

## Work method
1. Check Git status and relevant contract; identify one bounded task.
2. Add focused tests, implement minimal code, refactor with tests green. Inject API clients; tests use mocks and temporary paths. No network or credentials in tests.
3. Run targeted tests; run the full suite before milestones. Report files changed, commands/results, blocker and next action. For errors: symptom, smallest confirming check, cause, fix. Close milestones with a four-line learning note only when useful.
4. Keep README status current. No unrelated cleanup or broad rewrites. Do not claim unrun tests passed.

## Commands
Activate the `atelier_week3` Conda environment. `python -m pip check` · `python -m pytest -p no:cacheprovider -q` · `python -m src.integration examples/three-piece.json --mock`. The clean environment uses Python 3.14.6 and the five dependencies pinned in `requirements.txt`. Default mock; no I/O on import. No installs or Git writes without permission.

## Safety
Never read, search, print, copy, modify or access real `.env`, secrets, environment dumps or customer data. Inspect `.env.example` only. The user configures and executes live commands personally. Never request pasted keys or log credentials. Work in this repository only and leave the separate Atelier app untouched.

Validate input and check replay eligibility first. Live runs require operator privacy confirmation before provider calls. Preflight precedes transformation. Validate and show the proposed page for explicit approval. Persist approved request evidence and commit a SQLite reservation before POST. Both writes are mandatory. Invalid input or output must never reach Notion.

For the optional GUI, keep credentials, draft ownership and action claims server-side. Rendering, refresh and reconnect cannot trigger provider calls. Bind attestations to the run, input digest, mode and normalized destination. Bind delivery approval to the exact reviewed payload too. Consume it once before delivery I/O. Invalidate the draft on upload, mode or destination changes, cancellation, expiry or loss of the preflighted client. A prepared review lasts 10 minutes. Reuse the repository-root live registry and local evidence paths across interfaces.

Expose live mode only when the operator starts the process with `ATELIER_GUI_LIVE=1`. Require browser live selection, synthetic-data attestation at generation and separate exact-dossier approval at delivery. An expired review discarded by the operator must record a sanitized cancellation when storage is available.

Keep the registry and evidence intact if a POST outcome is uncertain or finalization is interrupted. Pending evidence alone cannot prove that no POST occurred, even if its last saved attempt flag is false. Use the run ID and reconcile privately by Design ID and Content Hash. Follow contracted retry and token limits. No automatic POST retries or AI repair loops.

## Definition of done
Meet the acceptance table in `contracts.md`: both valid exports, all six mandatory failures, deterministic facts, one confirmed delivery, persistent duplicate handling, sanitized evidence, reproducible README, 5–7 minute demo and submitted repository link. Label mocks and illustrative examples honestly. Aim for live delivery; document blockers if safe mock is necessary.
