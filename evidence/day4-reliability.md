# Day 4 — Reliability verification

The checks used `atelier_week3`, synthetic fixtures, injected transports and temporary storage. The starting baseline was 385 tests. Two successful live deliveries, one operator cancellation and one duplicate rejection were verified on Day 3. No new live runs were performed for these checks. See [Phase 6 live evidence](day3-phase6.md#verified-live-results).

| Reliability criterion | Implementation and verification |
|---|---|
| Test missing fields, invalid types, malformed LLM output, API failure and duplicate input | `test_invalid_input_stops_before_mock` covers the two input fixtures. `test_invalid_mock_summary_stops_before_write` covers malformed JSON and the contract's missing summary field. `test_live_cli_stops_at_failed_boundary` covers preflight and POST failures. `test_two_live_cli_deliveries_share_registry` checks duplicate rejection before provider calls. |
| Add clear logs and user-facing errors | `src/integration.py` retains safe codes, stage, run ID and HTTP status where available. `src/operator_messages.py` provides reusable next actions. `test_cli_explains_safe_next_action`, `test_cli_keeps_run_id_when_evidence_cannot_be_saved`, and `test_rate_limit_blocks_before_retry_prompt` verify guidance, run ID retention and display of a valid delay. |
| Record evidence for successful and failed runs | `src/evidence.py` atomically stores approved requests and sanitized outcomes. `test_confirmed_receipt_and_local_finalization` now injects Ctrl+C during receipt replacement, registry finalization and completion replacement. Each failure produces a safe nonzero result and blocks replay after SQLite is reopened. The prior sanitized examples include [input rejections](day2-input-validation.md), [invalid summaries](day3-phase1.md), and [API and persistence failures](day3-phase5.md). |
| Update AGENTS.md when implementation exposes unclear instructions | `AGENTS.md` names the confirmation and guidance modules, requires durable evidence and a committed reservation before POST, and distinguishes pending evidence from proof that no POST occurred. |

| Suite | Result |
|---|---:|
| CLI, orchestration, evidence and injected live CLI | 104 passed in 2.51s |
| Complete offline project | 398 passed in 4.30s |

```sh
conda activate atelier_week3
python -B -m pytest -p no:cacheprovider -q tests/test_integration.py tests/test_orchestration.py tests/test_evidence.py tests/test_live_cli.py
python -B -m pytest -p no:cacheprovider -q
```

The recorded runs used fresh directories under ignored `.pytest_cache/` via `--basetemp`. Persistence tests use simulated failures and interruptions. After a post-POST interruption, reconcile by Design ID and Content Hash. A pending snapshot may show a false attempt flag because the next snapshot could not be saved.

The review regressions verified both SQLite interruption cases after a confirmed POST. With storage available, evidence records `outcome=failed` and `DESTINATION_UNCERTAIN`. If replacing the evidence also fails, the previous atomic snapshot remains intact and the CLI reports `EVIDENCE_FAILED`. Both cases retain the run ID and reconciliation instructions, return a nonzero exit, and block replay after reopening SQLite.
