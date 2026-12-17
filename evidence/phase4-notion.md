# Phase 4 — offline Notion destination verification

15 December 2026 · Windows · Day_1 · Python 3.14.6 · pytest 9.2.0

All HTTP responses and summaries were synthetic. Phase 3 setup was reported
complete by the operator. Live permissions, schema, API behavior and page
rendering remain unverified. No network calls or live writes were made.

## Reproduce the checks

The table records the original test runs. These portable PowerShell examples
use the same Day_1 environment from the repository root. Each run
uses a unique temporary directory for fixture files. The pytest cache
provider and Python bytecode writes are disabled.

```powershell
conda activate Day_1
$base = ".pytest_cache/phase4-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -q --basetemp $base tests/test_output_validation.py tests/test_notion_client.py --tb=short
$base = ".pytest_cache/phase4-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -q --basetemp $base
```

| Run | Observed outcome |
| --- | --- |
| Initial test-first collection | Two missing-module errors before implementation |
| Additional formatting cases | Four failures exposed blank control-only text and escaping gaps |
| Final focused run | 83 passed in 0.39s |
| Full suite including input validation | 163 passed in 0.85s |
| Review regressions before corrections | 8 failed, 87 passed |
| Focused suite after corrections | 95 passed in 0.41s |
| Full suite after corrections | 175 passed in 0.89s |

## Verified behavior

- The three-piece request matched the full illustrative JSON, including
  the SHA-256 hash, all 78 rows and the delegated canvas decision. The
  two-piece request used its own mock references, retained all 66 rows
  and had no waistcoat rows. Reordering rows preserved the hash.
  Reordering options changed it.
- Invalid references, altered properties, a wrong parent, missing rows,
  missing traceability, excessive UTF-8 size, numeric zero instead of false,
  absent confirmation and absent reservation produced zero POST calls.
- Read-only preflight verified the configured ID and schema. Mock 401 and
  403 responses stopped after one GET. Transient errors allowed at most
  two GETs. A three-second Retry-After was honored via injected sleep.
  An eleven-second or malformed delay stopped the read.
- The mock page fixture produced one POST and a receipt containing only
  page ID/URL, design ID, content hash, status and target ID. Extra response
  metadata was discarded and UUID formatting was normalized.
- An explicit mock 429 produced DESTINATION_FAILED with a 15-second delay.
  A timeout, conflict, server failure or malformed receipt produced
  DESTINATION_UNCERTAIN. Each attempted write made exactly one POST.

## Review corrections

- Malformed or incomplete percent escapes, a lone Unicode surrogate and
  percent-encoded invalid UTF-8 each produced DESTINATION_UNCERTAIN after
  one simulated POST. A valid percent-encoded page URL was accepted.
- Standalone Markdown separators, including mixed groups of hyphens and
  spaces, were escaped. Ordinary hyphenated words remained unchanged.
- With a synthetic token and injected fake transport, live-mode preflight
  completed one GET. Page creation raised a local error with zero POSTs
  even when both confirmation and reservation flags were true. Mock page
  creation continued to pass.

Live writes were blocked at this milestone, before operator confirmation,
durable reservation, evidence storage and replay protection were integrated.
This suite provides no live delivery evidence. See the [later live
verification](day3-phase6.md#verified-live-results).
