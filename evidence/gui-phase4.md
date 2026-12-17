# GUI Phase 4 — Guarded live workflow verification

The starting point was `8ddf167` on `feature/tailor-handover-ui`, with 446 tests. Verification used `atelier_week3` on Windows with Python 3.14.6 and Streamlit 1.68.0.

## Guards and audit outcomes

- The GUI defaults to offline mock. A server launched with `ATELIER_GUI_LIVE=1` offers a separate **Live** selection. The GUI validates the uploaded bytes before resolving the configured Notion destination and checking the shared live registry. Upload, render, refresh and countdown do not call either provider.
- Live generation requires the user's synthetic-data attestation on the inspected export. The workflow binds it to the run, mode, upload digest and destination. Notion preflight precedes the request for a validated advisory summary. Delivery requires a separate approval of the exact proposal, durable request evidence and the SQLite reservation before POST.
- GUI and CLI use the same live registry, canonical hash and client settings. An expired review discarded by the operator now records a sanitized cancellation when storage is available. Mock duplicate guidance points to the local simulated delivery evidence.
- The result displays the validated link and live metrics after durable success. If Notion confirms delivery and local finalization fails, the GUI shows both states and reconciliation guidance. Tests distinguish a pending reservation after receipt-evidence failure from a committed duplicate after final-evidence failure.

## Automated and browser verification

| Check | Result |
|---|---|
| Focused GUI, CLI, workflow, provider and persistence suite | 350 passed in 10.30 s |
| Default complete offline suite | 479 passed in 10.92 s |
| Collection excluding the Phase 4 test file | 446 baseline cases collected |
| Dependency and whitespace checks | `pip check` and `git diff --check` passed |

The 33 added cases use the pinned Requests and OpenAI clients with injected transports, synthetic settings and temporary storage. The checks cover privacy refusal, destination changes, stale and expired approval, provider failure, client cleanup, evidence and registry failure, and safe result display. The CLI and GUI each blocked the other's duplicate, changed content was rejected as a revision, and concurrent preparation made two simulated summary requests while the delivery race produced one injected POST. A completed mock did not block a live-mode submission.

```powershell
conda activate atelier_week3
python -B -m pip check
python -B -m pytest -q -p no:cacheprovider --basetemp=.pytest_cache/phase4-focused tests/test_gui_live.py tests/test_gui_app.py tests/test_gui_controller.py tests/test_workflow.py tests/test_live_cli.py tests/test_integration.py tests/test_orchestration.py tests/test_registry.py tests/test_evidence.py tests/test_llm_transform.py tests/test_notion_client.py
$pytestScratch = New-Item -ItemType Directory -Path (Join-Path '.pytest_cache' ('phase4-full-' + [guid]::NewGuid()))
$env:PYTEST_DEBUG_TEMPROOT = $pytestScratch.FullName
python -B -m pytest -q -p no:cacheprovider
```

The standard Streamlit entry point returned a healthy response on loopback. Headless Chrome 158.0.8127.108 exercised the live UI against injected providers and a fresh registry. The browser check covered default mock selection, invalid upload, privacy confirmation, an overlapping tab, refresh during review, exact-dossier approval, a repeated click, validated result metrics and link rendering, and duplicate rejection. The injected result preserved 78/78 specifications and reported 90.75% compact JSON byte reduction. The isolated registry recorded one successful live-mode attempt. The browser did not open the receipt link.

## Scope and publication

The GUI assumes one local operator. Concurrent preparations can consume additional OpenAI requests before SQLite arbitrates the delivery reservation. The GUI blocks resubmission after a definite rejection. The CLI retains the contracted explicit retry workflow. This milestone used injected providers. See the [subsequent live acceptance](gui-phase5.md) and [operator procedure](../README.md#gui-live-verification).

The publication review covered source, tests and documentation. No real credentials, private Notion addresses, private runtime records or browser artifacts are included. Phase 4 made no external provider requests and used no production registry.
