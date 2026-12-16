# Day 3 Phase 4 — Operator confirmation and local evidence

The offline checks ran in `atelier_week3` with Python 3.14.6. All exports and receipts in the tests were synthetic. Tests used temporary directories and existing mocked transports.

| Suite | Result |
|---|---:|
| Evidence and CLI | 45 passed in 0.94s |
| Complete project | 338 passed in 2.91s |

```sh
conda activate atelier_week3
python -B -m pytest -p no:cacheprovider -q tests/test_evidence.py tests/test_integration.py
python -B -m pytest -p no:cacheprovider -q
```

The recorded runs used fresh directories under ignored `.pytest_cache/` via `--basetemp`.

- The privacy check displays the entire validated export. The delivery check validates and displays the full page before accepting approval. Both checks cancel on refusal, end of input or interruption.
- Pending evidence contains original rows, source hash, minimized input, validated result, metrics when supplied and the validated request body. Invalid payloads cannot produce pending evidence.
- The outcome tests cover cancellation without source contents, sanitized destination rejection, receipt binding and omission of unrelated receipt fields. Flush and replacement failures preserve the previous record and remove the temporary file when cleanup succeeds.

The atomic writer flushes file contents and replaces the snapshot on the same filesystem. The tests cover injected filesystem errors. Sudden power loss was outside verification. Phase 5 will wire confirmation and evidence preparation to the SQLite reservation and delivery flow. The Phase 4 CLI still runs its existing mock or read-only paths.

## Receipt URL sanitation

Four offline regressions reproduced query and fragment persistence before the fix. The atomic writer now strips both from validated receipt URLs. The tests confirm the page path, including percent-encoded characters, survives and the in-memory receipt remains unchanged.

| Suite after correction | Result |
|---|---:|
| Evidence, CLI and Notion client | 134 passed in 1.38s |
| Complete project | 342 passed in 3.13s |

```sh
python -B -m pytest -p no:cacheprovider -q tests/test_evidence.py tests/test_integration.py tests/test_notion_client.py
python -B -m pytest -p no:cacheprovider -q
```
