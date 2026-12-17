# Day 3 Phase 3 — SQLite duplicate protection

15 December 2026 · Windows · Python 3.14.6 · pytest 9.2.0

## Reproduce offline

From the repository root with the pinned dependencies available, run the following commands. SQLite is part of Python.

```sh
python -B -m pytest -p no:cacheprovider -q tests/test_registry.py
python -B -m pytest -p no:cacheprovider -q tests/test_notion_client.py tests/test_registry.py
python -B -m pytest -p no:cacheprovider -q
```

The recorded runs used fresh temporary directories under ignored `.pytest_cache/` via pytest’s `--basetemp` option and short tracebacks. The portable commands use the platform default.

| Suite | Result |
|---|---|
| Registry | 39 passed in 0.69s |
| Complete project | 302 passed in 2.34s |

## Retry-After correction

| Suite after correction | Result |
|---|---|
| Notion client and registry | 131 passed in 1.16s |
| Complete project | 322 passed in 2.68s |

The original parser could discard a supplied delay with leading zeros. The registry would then see the same value it receives for an absent header. The corrected boundary distinguishes absent, parsed and unparseable delays. Tests pass mocked HTTP 429 responses through the Notion client and reopen SQLite. They cover missing headers, a preserved zero delay, leading zeros, just before and exactly at the deadline, and permanent replay blocking in the registry for malformed, unsupported and oversized values. Each POST test observes one request. Preflight still retries at most once and respects its 10-second limit. Tests also cover a 5,000-digit header and verify that raw untrusted values stay out of error messages.

## What the tests verified

- Reopening the database preserves receipts and blocks duplicate, revised, pending and uncertain submissions. Mock and live state use different files. Different destinations and design IDs remain independent.
- Two independent connections passed the early check and competed for the same reservation. Only one obtained a pending attempt, both for a new design and for an approved retry.
- An explicit rejection requires review, verification that no page exists and approval for that specific attempt. The clock test blocked a retry just before a 60-second deadline and allowed an approved retry at the deadline after reopening. Prior rejection details survived success.
- Missing, stale and terminal attempts cannot be finalized. Mismatched receipts and failed receipt storage leave pending state intact. Forced insertion failure rolled back the change to the previous rejection.
- Tests first reproduced silent SQLite skips for reservation, success and failure updates. Requiring one affected row now stops all three with `REGISTRY_FAILED`. A corrupt test database was rejected without being reset.

## Scope

All databases were temporary. Both mode labels used synthetic inputs and no external services. The registry stores validated delivery facts locally. These checks left existing run evidence intact. This milestone preceded [CLI integration and live verification](day3-phase6.md). The design assumes an intact local registry, a reliable system clock and one operator. Pending and uncertain outcomes require manual reconciliation.
