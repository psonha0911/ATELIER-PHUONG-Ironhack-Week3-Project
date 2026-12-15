# Phase 5 — Day 2 CLI verification

15 December 2026 · Windows · Day_1 · Python 3.14.6

## Operator verification — Day 2 complete

The operator reported **202 passed in 1.13s** for the full suite and
confirmed all four official Day 2 requirements.

| Requirement | Operator-observed result | Status |
| --- | --- | --- |
| Valid three-piece input | Success, 78 rows | Complete |
| Missing-ID input | Rejected with `INPUT_MISSING_FIELD` | Complete |
| Three-piece mock delivery | Success, 78 rows | Complete |
| Live read-only Notion preflight | `outcome=success`, exit code 0 | Complete |

The operator's live check verified read access to the configured Notion
data source and compatibility with the required schema. It created no
page. Write access remains unverified and live page creation stays blocked.
Persistent duplicate protection and real LLM transformation remain pending.

## Earlier offline test runs

The initial test-first run stopped at collection because the CLI module
did not exist. A later regression test found that the mock transport
overwrote a mismatched status on the illustrative receipt. The original
three-piece receipt now goes through validation unchanged. Other valid
exports adapt only the Name, Design ID and Content Hash properties.

The results below are from the original offline runs. These portable PowerShell
examples use the same Day_1 environment from the repository root.

```powershell
conda activate Day_1
$base = ".pytest_cache/phase5-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -q --basetemp $base tests/test_integration.py --tb=short
$base = ".pytest_cache/phase5-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -q --basetemp $base
```

| Scope | Result |
| --- | --- |
| CLI tests | 27 passed in 0.38s |
| Full suite | 202 passed in 1.14s |

## Direct offline CLI checks

To reproduce each recorded check after activating Day_1, append the arguments
shown to `python -B -m src.integration`.

| Arguments | Observed outcome | Exit |
| --- | --- | --- |
| `examples/three-piece.json --validate-only` | Input accepted, 78 rows | 0 |
| `examples/three-piece.json` | Default mock creation, 78 rows | 0 |
| `examples/two-piece.json --mock` | Explicit mock creation, 66 rows | 0 |
| `examples/input_invalid_missing_id.json --mock` | INPUT_MISSING_FIELD at input | 1 |
| `examples/input_invalid_type.json --validate-only` | INPUT_INVALID_TYPE at input | 1 |

## Boundaries verified in tests

Invalid inputs stopped before mock processing or HTTP session creation.
Invalid mode combinations and unknown arguments returned exit code 2.
Live mode returned LIVE_DISABLED. Offline modes ran with configuration
lookups and real session creation replaced by failing test doubles.
The two mock exports produced matching design IDs, content hashes and
selected references. A delegated waistcoat closure stayed out of the
selected projection while the selected count used neutral button rows.

Automated tests used injected HTTP mocks for preflight. Missing or invalid
settings stopped before HTTP. A synthetic settings file and mocked 200
and 401 responses each produced one GET and zero POSTs. Settings and raw
exception text were absent from console output and run records.

The automated tests used no external services or live credentials.
The operator ran the live read-only check separately.
