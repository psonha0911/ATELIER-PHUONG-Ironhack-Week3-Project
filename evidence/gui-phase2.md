# GUI Phase 2 — Shared workflow verification

The checks used the `atelier_week3` interpreter on Windows with Python 3.14.6. Provider calls used fake transports, and tests used fresh directories under the ignored `.pytest_cache/` path. The baseline was `bebe615` on `feature/tailor-handover-ui` with 398 tests.

| Check | Result |
|---|---|
| Dependency consistency | `pip check` reported no broken requirements |
| Focused suite | 274 passed in 3.65 s |
| Complete offline suite | 416 passed in 4.99 s, including all 398 baseline cases |
| Isolated CLI mock smoke | The explicit mock and default mode preserved 78 and 66 rows. Repeating the first export returned `DUPLICATE` with exit code 1. |

```powershell
conda activate atelier_week3
python -B -m pip --disable-pip-version-check check
python -B -m pytest -p no:cacheprovider --basetemp=.pytest_cache/gui-phase2-focused -q tests/test_workflow.py tests/test_input_validation.py tests/test_orchestration.py tests/test_integration.py tests/test_live_cli.py tests/test_notion_client.py
python -B -m pytest -p no:cacheprovider --basetemp=.pytest_cache/gui-phase2-full -q
```

The new tests first failed to collect because the bytes entry point did not exist. During extraction, fault injection caught a missing `RegistryError` import in finalization. After fixing the import, the existing assertions verified that a failed SQLite finalization still blocks replay. Using an explicit workspace-local pytest base directory resolved temporary-directory setup failures in the managed shell.

- Path and bytes validation preserve the original values and order for both exports. The limit accepts valid input at exactly 256 KiB and rejects oversized input before UTF-8 decoding.
- The staged workflow verifies preflight, transformation and one POST in sequence. The POST double checks that approved evidence is already saved and that the reservation blocks replay.
- Tests cover stale approvals, changed run context, review expiry, loss of preflight, concurrent generation and delivery claims, cancellation and transport cleanup. The CLI and staged mock reject each other's completed designs in the same registry. Live-mode tests use injected transports and temporary registries.
- The publication review checked source, documentation and tests for credentials, private Notion addresses and runtime artifacts. Test data uses committed synthetic fixtures and illustrative receipts. Local settings, evidence records and SQLite files remain ignored.

Phase 3 must supply browser-level draft ownership and verify upload, refresh and reconnect behavior. Separate runs can both reach transformation before SQLite arbitrates the final write. No browser framework, provider traffic, live delivery or private runtime records were involved in these checks.

## Pre-commit review

`pytest.ini` sets `testpaths = tests`. The default command now collects 416 tests from `tests/` without traversing `runtime/`. Runtime directories and their permissions were left intact. The operator independently reported 416 passing tests in 4.61 seconds using the explicit `tests/` command.

| Check in `atelier_week3` on Python 3.14.6 | Result |
|---|---|
| Default collection without a test path | 416 collected |
| Collection excluding the Phase 2 test file | 398 collected. Existing test and assertion changes were limited to redirecting test setup and mocks to the extracted workflow. |
| Focused suite including registry and evidence | 340 passed in 5.29 s |
| Default full suite without a test path | 416 passed in 5.32 s with a workspace-local fixture temp root |

The managed shell denied pytest access to its system temporary directory during `tmp_path` fixture setup. Default collection had already succeeded. The two temporary-root lines below are only needed when the default fixture location is inaccessible.

```powershell
conda activate atelier_week3
$pytestScratch = New-Item -ItemType Directory -Path (Join-Path '.pytest_cache' ('gui-phase2-precommit-' + [guid]::NewGuid()))
$env:PYTEST_DEBUG_TEMPROOT = $pytestScratch.FullName
python -m pytest -q -p no:cacheprovider
```

The focused command selected `test_workflow.py`, `test_input_validation.py`, `test_orchestration.py`, `test_integration.py`, `test_live_cli.py`, `test_notion_client.py`, `test_registry.py` and `test_evidence.py` under `tests/` and used a workspace-local `--basetemp`. The review confirmed path and bytes parity, provider call order, exact-payload approval and expiry, single-use action claims, client cleanup, persistent replay protection, and both durable writes before POST. The publication review found only public API references and synthetic URLs among the changed files.

**Finding resolved in the follow-up below.** At `bebe615`, the CLI called `_report()` without passing the saved flag from `_execute()`. An injected reporting-only write failure after mock delivery returned exit code 1 and `EVIDENCE_FAILED` while the durable run record still showed confirmed success.

## Evidence reporting follow-up

The CLI now forwards the saved flag. Reporting uses the shared workflow outcome for completed delivery attempts and cancellations. The CLI still persists standalone results and failures raised before the workflow handles the outcome. A failed mandatory post-delivery write retains the last durable snapshot and reports `EVIDENCE_FAILED` with the run ID and reconciliation guidance.

The five new fault-injection cases failed before the fix and passed afterward. They cover successful, rejected and cancelled outcomes and failures writing the confirmed receipt or the final success snapshot. Both post-delivery evidence failures leave a pending evidence snapshot. Replay is blocked as `DESTINATION_UNCERTAIN` when the reservation is pending and as `DUPLICATE` when SQLite already committed. Each original delivery makes one POST through an injected transport.

| Check in `atelier_week3` on Python 3.14.6 | Result |
|---|---|
| Focused CLI, workflow, registry and evidence suite | 173 passed in 3.94 s |
| Default full suite using the workspace-local temporary root above | 421 passed in 5.22 s |

The focused command selected `test_live_cli.py`, `test_integration.py`, `test_orchestration.py`, `test_workflow.py`, `test_evidence.py` and `test_registry.py` under `tests/` and used a workspace-local `--basetemp`. The publication review found only public API references and synthetic URLs among the changed files.
