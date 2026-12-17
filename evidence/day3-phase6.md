# Day 3 Phase 6 — Controlled live verification

## Offline verification

The CLI was verified offline in `atelier_week3` with Python 3.14.6. Requests used an injected adapter and OpenAI used an in-memory HTTP transport. Both providers returned synthetic responses and all run records and SQLite files were isolated in test storage.

| Suite | Result |
|---|---:|
| Live CLI, integration, orchestration, Notion and OpenAI | 190 passed in 2.67s |
| Complete project | 385 passed in 4.26s |

```sh
conda activate atelier_week3
python -B -m pytest -p no:cacheprovider -q tests/test_live_cli.py tests/test_notion_client.py tests/test_integration.py tests/test_orchestration.py tests/test_llm_transform.py
python -B -m pytest -p no:cacheprovider -q
```

The recorded runs used fresh directories under ignored `.pytest_cache/` via `--basetemp`.

- Both exports completed through the actual `--live` argument path with injected approvals and one shared live registry. Replaying a successful source stopped before provider calls. Both preflight and approval were required, and the adapter checked pending evidence and SQLite state at POST.
- Invalid input, privacy denial, preflight failure, invalid model output, denied approval and failed evidence or reservation stopped before POST. Simulated timeout, redirects, 429 and 500 responses each produced one POST attempt and blocked replay across CLI invocations.
- The intercepted OpenAI request used `gpt-6-luna`, strict structured output, selected-only JSON, the 600-token cap and a 30-second SDK timeout. The wrapper retains zero SDK retries. Evidence held synthetic usage, and stored receipt URLs omitted query strings and fragments.

| Operator run | Synthetic design ID | Expected rows |
|---|---|---:|
| Technical acceptance | `a2e0b03c-d8d2-41e8-963f-65c242fdd21f` | 78 |
| Two-piece live verification | `24059a31-c7de-46ab-8c11-bfab122d7c68` | 66 |

The operator ran these commands separately against the same destination and registry, inspecting the first receipt before starting the second run. For current setup and duplicate handling, see the [operator runbook](../README.md#controlled-live-verification).

```powershell
conda activate atelier_week3
python -m src.integration examples/three-piece.json --live
$LASTEXITCODE
python -m src.integration examples/two-piece.json --live
$LASTEXITCODE
```

## Verified live results

The operator reported two successful live deliveries with exit code 0. A read-only check matched each validated receipt and its content hash to a finalized SQLite entry. Both entries were successful and both receipts showed `Awaiting tailor review`. These results come from the live run records and registry. The offline counts above use injected transports.

| Execution | Specifications | Returned model | Input / output / total tokens | OpenAI request latency | Compact JSON original → projected | Reduction | Outcome |
|---|---:|---|---:|---:|---:|---:|---|
| Three-piece technical acceptance | 78 | `gpt-6-luna` | 423 / 140 / 563 | 3.46 s | 11,927 → 1,103 bytes | 90.75% | `success`, destination confirmed, registry finalized |
| Two-piece live verification | 66 | `gpt-6-luna` | 402 / 97 / 499 | 2.31 s | 10,052 → 1,012 bytes | 89.93% | `success`, destination confirmed, registry finalized |
| Earlier three-piece attempt | 78 | `gpt-6-luna` | 423 / 141 / 564 | 3.23 s | 11,927 → 1,103 bytes | 90.75% | `OPERATOR_CANCELLED` at delivery review, no POST |

The cancelled attempt reached OpenAI and incurred the reported token usage. A separate live run was rejected with `DUPLICATE` at the registry check before preflight, transformation or POST. Its evidence omits the fixture identity, specification count and API metrics. The successful records both make an identical submission to the same destination ineligible.

Latency covers the OpenAI request, and the reduction is the difference between compact UTF-8 source and projected JSON sizes. The byte counts exclude prompt and schema overhead. The token figures are provider-reported.

For private inspection and reconciliation steps, see the [operator runbook](../README.md#controlled-live-verification).
