# Day 3 Phase 6 — Controlled live readiness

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
| Tutor demonstration | `24059a31-c7de-46ab-8c11-bfab122d7c68` | 66 |

Run the commands below separately in the same interactive terminal and repository. Inspect the first receipt before starting the second run. Keep the same destination and registry.

```powershell
conda activate atelier_week3
python -m src.integration examples/three-piece.json --live
$LASTEXITCODE
python -m src.integration examples/two-piece.json --live
$LASTEXITCODE
```

Both real runs are pending. The [operator runbook](../README.md#controlled-live-verification) gives the prompts, expected outputs, private evidence checks and reconciliation steps. Provider access, live structured-output compatibility, Notion write permissions and real page content remain unverified.
