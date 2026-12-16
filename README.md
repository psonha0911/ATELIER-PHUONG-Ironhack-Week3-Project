# ATELIER PHUONG — AI Tailor Handover
Ironhack AI Consulting & Integration Bootcamp · Project 1

## Problem and solution
Transfer bespoke suit consultations into a professional, traceable Notion dossier without retyping the garment specification. The existing offline Atelier app exports JSON. Python validates it, OpenAI summarizes explicit preferences, and Python preserves all original decisions and submits a page after operator review. Not a manufacturing authorization.

**Day 3 Phase 6 ready for operator verification.** The explicit live CLI passed 190 focused tests with injected transports and all 385 offline tests. The two real submissions are pending. See the [Phase 6 evidence](evidence/day3-phase6.md).

**Day 3 Phase 5 complete for offline verification.** After the review fixes, 205 focused tests and all 367 offline tests passed. See the [Phase 5 evidence](evidence/day3-phase5.md).

**Day 3 Phase 4 complete.** After the receipt URL sanitation fix, 134 focused tests and all 342 offline tests passed. See the [Phase 4 evidence](evidence/day3-phase4.md).

**Day 3 Phase 3 complete.** The Notion client and SQLite registry passed 131 focused tests, including the Retry-After correction. The full offline suite passed 322 tests at that milestone. See the [Phase 3 evidence](evidence/day3-phase3.md).

**Day 3 Phase 2 complete.** The [Responses wrapper](evidence/day3-phase2.md) passed 33 focused offline tests and the full suite passed 263 tests. It reuses the [Phase 1 validation checks](evidence/day3-phase1.md). The intended `OPENAI_MODEL` default has been `gpt-6-luna` since Day 1. Account access and strict Responses output support remain unverified.

**Day 2 complete — 4 of 4 official requirements met.** The operator reported **202 tests passed in 1.13s** and verified live Notion read access and schema compatibility.

- [x] Validate the three-piece export successfully with all 78 rows.
- [x] Reject the missing-ID input with `INPUT_MISSING_FIELD`.
- [x] Complete the offline three-piece mock delivery with all 78 rows.
- [x] Run the Notion client's live read-only preflight with `outcome=success` and exit code 0.

The CLI defaults to offline mock delivery. The operator can explicitly request a reviewed live submission or a separate read-only Notion check. See the [integration contract](contracts.md).

## Setup and offline tests
Target Python 3.11+. The clean `atelier_week3` Conda environment was created from [requirements.txt](requirements.txt) with Python 3.14.6. Verification on 16 December 2026 passed `pip check` and all 322 offline tests in 2.67s. From the repository root in a Conda-enabled shell, run:

```bash
conda activate atelier_week3
python --version
python -m pip check
python -m pytest -p no:cacheprovider -q
```

For a fresh environment, install the direct dependencies with `python -m pip install -r requirements.txt` before checking and testing. The project uses Pydantic v2, requests, python-dotenv, pytest and the official OpenAI SDK.

## Validate one export offline

From the repository root, run this example without credentials.

```bash
python -m src.integration examples/three-piece.json --validate-only
```

Expected output includes `outcome=success rows=78`. Use `examples/two-piece.json` for the 66-row export. Call `load_handover(path)` for all file, schema, catalog and scope checks. It returns a Pydantic model whose `model_dump()` preserves the parsed input. Rejected inputs raise `InputError` with a stable `code` and a short diagnostic.

The [upstream catalog](contracts/atelier-handover-catalog-339c382.json) supplies all runtime field and option mappings. Each label must match its ordered ID exactly. Three-piece exports require both `vest` and `vestCount`. When closure is delegated, the exporter’s fallback only validates the label. The closure remains undecided.

`handover.neutral_button_rows` exposes the catalog row count separately from the original JSON. It is `None` for an absent or delegated count. `selected_preferences()` uses it only for a selected count with an unselected closure. Suggested or delegated closures cannot establish a customer's chosen closure or total buttons.

## Offline summary validation

`selected_preferences(handover)` projects only selected field IDs, field labels and ordered option labels. It rejects compact JSON over 32 KiB UTF-8. The three-piece example projects 12 of 78 rows and the two-piece example projects 11 of 66. The original rows remain authoritative.

Use `parse_summary_json(text, handover)` for raw JSON or `validate_summary(result, handover)` for a decoded object. Both return a validated `Summary` or raise `SummaryError` with a stable `code`. The mock exercises the raw JSON path. Payload construction rechecks the result and escapes Markdown during rendering. Reference checks cannot prove the accuracy of the prose.

## OpenAI transformation (offline tests)

`src/llm_transform.py` exposes `transform(source, client, *, model=DEFAULT_MODEL)` for a validated handover and a dedicated, injected synchronous OpenAI client. Live execution constructs this client after successful Notion preflight.

The wrapper reads `contracts/llm-prompt.txt` unchanged and sends the compact selected preferences as input. It requests the strict two-field schema generated from `Summary`, then independently validates the returned JSON. Each eligible invocation makes one Responses request with a 32 KiB input data limit, a 600-token output cap, a 30-second SDK timeout and zero retries. It omits temperature pending model-specific support verification. Failures stop the transformation without a fallback or repair call.

The wrapper sets `store=False` and disables HTTP redirects to prevent a second POST. The pinned SDK shares its underlying HTTP client across copies. Disabling redirects through the SDK’s internal `_client` attribute therefore also affects the caller’s client. Recheck this behavior when upgrading the SDK. The timeout applies to individual HTTP operations. Malformed HTTP response JSON or encoding yields `LLM_INVALID_RESPONSE` with elapsed time.

The return value contains a validated summary and metrics. Metrics include the returned model and response ID, reported input/output/total tokens, elapsed seconds and compact source/projected UTF-8 byte counts. Identifiers outside the local format and missing or invalid token counts become null. Valid zero counts are preserved. Usage is null when no valid count is available. `TransformError` exposes a safe code and available metrics even for rejected output. The wrapper writes no run records.

Run the offline SDK tests from the repository root with `python -B -m pytest -p no:cacheprovider -q tests/test_llm_transform.py`.

## Notion destination (offline tests)

Run the focused tests from the repository root. No configuration or credentials are needed.

```bash
python -m pytest -p no:cacheprovider -q tests/test_output_validation.py tests/test_notion_client.py
```

1. `build_payload()` uses a validated handover, a mock summary with selected field references and a destination UUID. It keeps all original rows in their decision groups. The canonical SHA-256 hash excludes the design ID and summary.
2. `NotionClient.preflight()` checks the data source ID, exact four-property schema and review status option via GET. It permits one transient retry with jitter and honors numeric Retry-After delays up to 10 seconds. Authentication and schema failures stop immediately.
3. Live page creation requires explicit write opt-in and a successful preflight on the same client. Both live and mock creation require confirmation and reservation and revalidate the payload immediately before one POST attempt. Requests use API version `2026-12-01`, 5/30-second connect/read timeouts and disabled redirects.
4. Only a matching HTTP 200 page receipt counts as success. Explicit rejection raises `DESTINATION_FAILED` with the HTTP status and any numeric 429 delay. Timeouts, conflicts, 5xx responses and invalid receipts raise `DESTINATION_UNCERTAIN`. Never automatically retry a write. Reconcile an uncertain outcome by Design ID before taking further action.

The submission workflow runs preflight before transformation. It saves approved request evidence and reserves the submission before delivery. Receipt URLs with malformed percent escapes or invalid Unicode produce `DESTINATION_UNCERTAIN`. Standalone Markdown separators are escaped as literal text while ordinary hyphenated words remain unchanged.

## Persistent duplicate protection

`Registry(directory, mode, target)` takes a private storage directory, execution mode and Notion data source UUID. Mock delivery uses `runtime/registry-mock.sqlite3` and live delivery uses `runtime/registry-live.sqlite3`. Keep both local and intact. Tests use temporary directories with synthetic data.

- Call `check(source)` before preflight or generation. It checks the canonical content hash for the mode, destination and design UUID. A successful match raises `DUPLICATE`. Changed content requires `REVISION_REQUIRES_REVIEW`.
- After operator review and evidence preparation, `reserve(source)` checks again under a SQLite write lock. Only a committed pending reservation returns an attempt ID. A registry error must stop delivery.
- Use `succeed(attempt, receipt)` with the validated Notion receipt or `record_error(attempt, error)` with a POST failure. Pending and uncertain deliveries block replay across restarts. Reconcile them manually by Design ID and Content Hash.
- Only an explicit rejection can be retried. The caller must pass a `RetryApproval` for that failed attempt to both checks after reviewing the rejection, verifying no page exists and approving the retry. A missing HTTP 429 Retry-After header imposes no delay. Numeric seconds, including zero and values with leading zeros, are recorded and the deadline survives restart. A supplied value the client cannot safely parse blocks replay and requires manual reconciliation. The registry retains previous attempts and never automatically resubmits.

Run `python -B -m pytest -p no:cacheprovider -q tests/test_registry.py` from the repository root. Protection assumes one operator, a reliable system clock and the same intact local database. It cannot recover lost state or independently verify an operator’s answers.

## Operator confirmation and local evidence

The standalone privacy check displays the full validated export for inspection before any provider call. The operator types `SYNTHETIC` to attest that the export, including option labels, is synthetic and safe to share with OpenAI and Notion. The delivery review displays the validated page with the advisory summary and all original rows, then requires `DELIVER` for the displayed destination. Other responses, end of input and Ctrl+C cancel the respective confirmation.

The evidence helper validates the approved request and atomically saves a pending snapshot. It uses a flushed temporary file in the same directory and then replaces the run file. It records cancellation, sanitized destination failures and validated receipt fields. Stored receipt URLs omit query strings and fragments and retain the page path. On a failed write or replacement it reports `EVIDENCE_FAILED` and preserves any previously saved snapshot. Keep run records under ignored `runtime/`.

The live workflow runs both operator checks in an interactive terminal. The default mock simulates approval for its fake POST. A retryable rejection requires a new `RETRY` attestation after any server delay. An unparseable HTTP 429 Retry-After value yields `DESTINATION_UNCERTAIN` in the CLI and evidence and blocks replay in the registry.

The workflow saves a validated receipt as `destination_outcome=confirmed` with local processing pending. It records overall success only after SQLite commits and the final evidence snapshot is saved. If local persistence fails after POST, the CLI reports failure and requires manual reconciliation by Design ID and Content Hash. An unfinished reservation blocks replay as uncertain. A committed success blocks replay as a duplicate even if the final evidence write fails.

## Offline mock delivery

```bash
python -m src.integration --help
python -m src.integration examples/three-piece.json
python -m src.integration examples/two-piece.json --mock
```

Mock is the default. Both offline modes skip configuration and network access. The mock uses an in-memory Notion transport, the illustrative summary and receipt for the original three-piece export, and a deterministic summary of the required selections for other valid exports. A mock success creates no real page.

Modes are mutually exclusive. Exit codes are 0 for success, 1 for failure or cancellation and 2 for invalid arguments. Each run saves a local record under `runtime/runs/` when storage is available. Successful mocks include the original rows and hash, selected data, mock result, payload and receipt. A write attempt in mock mode means a call to the fake transport. Running the same export again returns `DUPLICATE` before preflight or summary generation. Use the other supplied export for a second distinct delivery.

## Controlled live verification

Use an interactive PowerShell terminal from the repository root. Set `NOTION_TOKEN`, `NOTION_DATA_SOURCE_ID`, and `OPENAI_API_KEY` privately in the process environment or the local configuration file described below. Keep `OPENAI_MODEL=gpt-6-luna` or leave that setting unset. The live wrapper uses the direct OpenAI endpoint and rejects SDK custom headers.

Run the technical acceptance first.

```powershell
conda activate atelier_week3
python -m src.integration examples/three-piece.json --live
$LASTEXITCODE
```

Inspect the full export and type `SYNTHETIC` only if it is synthetic and safe to share with both providers. Review the advisory summary against every original row, including suggestions and delegated items, then type `DELIVER` only if the page and destination are correct. On success, expect exit code 0 and `mode=live stage=complete outcome=success destination=confirmed rows=78 run_id=<uuid>`.

After confirming the first page privately, run the tutor demonstration with the other export from the same repository and against the same target.

```powershell
python -m src.integration examples/two-piece.json --live
$LASTEXITCODE
```

Use the same two confirmations. Expect exit code 0 and the same success fields with `rows=66` and a new run ID. The three-piece and two-piece design IDs are distinct. Keep `runtime/registry-live.sqlite3` intact between runs. Repeating a successful export against the same target yields `DUPLICATE` before either provider is called.

After each run, inspect only its local record. Paste the printed run ID at the prompt.

```powershell
$runId = [guid](Read-Host 'Run ID from the CLI')
$record = Get-Content -LiteralPath "runtime/runs/$runId.json" -Raw | ConvertFrom-Json
$record | Select-Object mode, stage, outcome, destination_outcome, error_code, destination_write_attempted, model, elapsed_seconds
$record.usage
$record.source.specifications.Count
```

For each success, confirm `outcome=success`, `destination_outcome=confirmed`, and the expected row count. The `usage` object shows API-reported token counts when available. Open the receipt URL from the record privately. Compare the summary, all original rows, Design ID, Content Hash, and `Awaiting tailor review` status. Keep private page links, workspace identifiers, full records and credentials out of the tutor recording and public evidence. Use the sanitized CLI result for the recording.

If privacy or delivery approval is declined, expect `OPERATOR_CANCELLED` and exit code 1. If configuration, validation, preflight or transformation fails before POST, inspect the reported stage and error and resolve the issue before another attempt. For `DESTINATION_UNCERTAIN` or any persistence failure after POST, stop and reconcile the destination manually by Design ID and Content Hash. Keep the registry and evidence intact. For an explicit rejection, review the error, wait any recorded Retry-After delay, and verify that no page exists before using the `RETRY` prompt on a new run. POST is never retried automatically.

## Manual read-only Notion verification

The private Notion database `ATELIER PHUONG — Tailor Handover` requires Name (title), Design ID (text), Content Hash (text), Status (select: Awaiting tailor review). Share only this database with an internal connection with read/insert capabilities. Use its **data source ID**. Copy `.env.example` to `.env` manually and enter credentials privately when needed. Never commit or paste secrets. See the destination contract for the pinned API version and schema.

Only the operator should run this check. Set `NOTION_TOKEN` and `NOTION_DATA_SOURCE_ID` privately using single-line values in the repository's local configuration file or process environment. Nonempty environment variables take precedence. No OpenAI key or source file is needed.

From the repository root in a Conda-enabled PowerShell session, run the following commands.

```powershell
conda activate atelier_week3
python -m src.integration --check-destination
$LASTEXITCODE
```

Expect `mode=check-destination stage=preflight outcome=success` and exit code 0. This verifies read access and schema only. For `CONFIG_MISSING` or `CONFIG_INVALID`, check both settings privately. For HTTP 401, check the token. For 403 or 404, check connection access and the data source ID. For HTTP 200 with `DESTINATION_FAILED`, check the four properties and status option.

## File map
- `AGENTS.md`: concise coding-agent instructions; `contracts.md`: canonical integration contract.
- `contracts/` contains the upstream dictionary, generated runtime catalog, historical Day 1 allowlist and compact LLM prompt.
- `examples/`: original synthetic exports, invalid fixtures and clearly marked illustrative/mock API data.
- `src/input_validation.py` and `tests/test_input_validation.py` implement and test offline validation. `evidence/` contains sanitized check results.
- `src/llm_transform.py` handles one Responses call. `tests/test_llm_transform.py` uses both a fake client and the installed SDK with an in-memory HTTP transport.
- `src/output_validation.py` builds and validates page requests. `src/notion_client.py` handles preflight, creation and receipt validation. Their tests use mock summaries and HTTP responses.
- `src/registry.py` stores SQLite delivery attempts. `tests/test_registry.py` exercises restart, concurrency and rollback behavior.
- `src/integration.py` implements the CLI. `tests/test_integration.py` exercises the modes with isolated configuration and fake HTTP.
- `.env.example` and `.gitignore` document configuration names and exclusions. `runtime/runs/` holds ignored local run records.

## Five-day plan
| Day | Result |
|---|---|
| 1 | Contracts, architecture, success criteria and scope review |
| 2 | Complete — input validation and rejection, mock delivery and operator-verified Notion read access and schema |
| 3 | Selected preferences and summary validation, OpenAI transformation, persistent duplicate protection, evidence and confirmed delivery |
| 4 | Failure and replay tests, token and latency review, refactoring |
| 5 | Clean setup, 5–7 minute demo, submission |

## Limitations
Synthetic men's two-/three-piece lounge suits only. Label checks are specific to the pinned English catalog. Full garment applicability belongs to the source app. Operators must still verify that exports are synthetic and free of personal data. Notion write permissions, OpenAI model availability and structured-output support remain unverified. The submission workflow assumes one operator, an intact local registry and a reliable system clock.
