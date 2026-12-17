# Day 3 Phase 5 — Offline CLI orchestration

The checks ran in `atelier_week3` with Python 3.14.6. Tests used synthetic handovers, injected provider clients and temporary storage. The starting baseline was 342 passing tests.

| Suite | Result |
|---|---:|
| Orchestration, CLI, evidence, registry and Notion client | 199 passed in 2.50s |
| Complete project | 361 passed in 3.55s |

```sh
conda activate atelier_week3
python -B -m pytest -p no:cacheprovider -q tests/test_orchestration.py tests/test_integration.py tests/test_evidence.py tests/test_registry.py tests/test_notion_client.py
python -B -m pytest -p no:cacheprovider -q
```

The recorded runs used fresh directories under ignored `.pytest_cache/` via `--basetemp`.

- The injected workflow checks the registry before privacy approval, then runs preflight, one transformation and delivery review. At the fake POST, tests verified that the exact request was on disk and that a separate SQLite connection saw a pending reservation.
- Tests covered invalid inputs and blocked duplicates before provider work, preflight failure before transformation, invalid output and cancellation before POST, and failed evidence preparation or reservation before POST.
- The malformed receipt test first found that the evidence stayed pending even when it could still be written. The workflow now records the sanitized uncertain outcome and blocks replay. A timeout also blocks replay. If an outcome or registry update cannot be saved after POST, the reservation stays pending.
- A confirmed rejection requires a fresh operator attestation. The 429 test checks that the delay blocks retry before a prompt. Receipt URL queries and fragments are stripped before persistence in both evidence and SQLite.

Default CLI mock delivery uses simulated approval and a persistent mock registry. Tests exercise genuine approval checks with injected clients. At this offline milestone, the real `--live` entry point returned `LIVE_DISABLED`, and the Notion client blocked real writes. Model access, schema acceptance and delivery were verified in the [subsequent live milestone](day3-phase6.md#verified-live-results).

## Review corrections

| Suite after corrections | Result |
|---|---:|
| Orchestration, CLI, evidence, registry and Notion client | 205 passed in 2.81s |
| Complete project | 367 passed in 3.79s |

Use the same commands above. Six regressions covered successful finalization, SQLite finalization failure, each evidence replacement boundary, a combined SQLite and evidence failure, and an unparseable Retry-After value.

- A confirmed receipt is saved with local processing pending before SQLite finalization. Overall success is published only after the registry commits and the final evidence replacement succeeds. The test reopens SQLite and confirms that unfinished attempts block replay as uncertain and committed attempts block replay as duplicates.
- A malformed 429 Retry-After value produces `DESTINATION_UNCERTAIN` in the CLI and evidence. The registry blocks replay after reopening. The CLI requires manual reconciliation by Design ID and Content Hash. Tests confirm that no raw header content is persisted and each scenario makes only one POST attempt.
