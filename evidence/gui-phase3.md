# GUI Phase 3 — Offline handover verification

The starting point was commit `dc298c7` on `feature/tailor-handover-ui`, with 421 baseline tests. Verification used `atelier_week3` on Windows with Python 3.14.6.

## Compatibility and automated checks

Before installation, a wheel-only pip dry run resolved Streamlit 1.68.0 with all five CLI pins. The resolver found Windows CPython 3.14 wheels for native dependencies including NumPy, pandas and PyArrow. Installation used `requirements-gui.txt` and preserved the base pins. The project configuration binds to loopback with CORS and XSRF protections. [Streamlit 1.68.0 release](https://pypi.org/project/streamlit/1.68.0/) · [Streamlit configuration](https://docs.streamlit.io/develop/api-reference/configuration/config.toml)

| Verification | Result |
|---|---|
| Streamlit import and CLI version | 1.68.0 |
| `pip check` after installation | No broken requirements found |
| Focused suite | 90 passed in 5.48 s |
| Default full suite | 442 passed in 7.98 s |
| Collection excluding the two new GUI test files | All 421 baseline tests collected |

```powershell
conda activate atelier_week3
python -B -m pip check
python -B -m pytest -q -p no:cacheprovider --basetemp=.pytest_cache/phase3-focus tests/test_gui_controller.py tests/test_gui_app.py tests/test_workflow.py tests/test_live_cli.py tests/test_orchestration.py
$pytestScratch = New-Item -ItemType Directory -Path (Join-Path '.pytest_cache' ('phase3-full-' + [guid]::NewGuid()))
$env:PYTEST_DEBUG_TEMPROOT = $pytestScratch.FullName
python -B -m pytest -q -p no:cacheprovider
```

The temporary-root setup accommodates the managed Windows shell. The controller tests cover validation and replay eligibility, exact review identity, expiry, concurrent action claims, and storage and receipt failures. Streamlit AppTest exercises the browser-facing controls and callbacks, including disabled live controls, explicit approval, cancellation and upload removal. The CLI entry point and base requirements were unchanged.

## Browser smoke check

The normal Streamlit entry point returned a healthy response on loopback. Headless Chrome 158.0.8127.108 then exercised the same interface with a fresh mock registry and evidence directory. Browser network access was limited to localhost. The check verified drag-and-drop and file selection, invalid-input rejection, replacement, cancellation on takeover, refresh and second-tab isolation, the explicit approval checkbox, duplicate blocking and both completed mock deliveries. The synthetic browser evidence preserved all 78 and 66 specifications. The SQLite registry contained exactly two successful attempts after a repeated delivery click and a replay check.

Desktop captures showed the upload, proposal and delivery stages. The 390 CSS pixel result viewport stacked the cards and passed the page-width overflow check. Browser testing found that replacing a file can emit removal and addition on the same uploader. Keeping the uploader mounted across removal fixed the stale event and a regression test covers the behavior.

## Scope and publication

One localhost process owns one active browser draft. An explicit takeover discards the old draft, and a prepared review expires after 10 minutes. The browser has no live execution path or destination selector in this phase. Model usage and provider latency are unavailable in mock mode. The shared mock registry remains available to both CLI and GUI, so existing mock successes can make the sample exports ineligible.

The publication review covered the Python source, tests, configuration and documentation. Browser artifacts and test run records are local and ignored. No live registry, private runtime records, real credentials or provider requests were used.

## Phase 3.1 refinement

The upload screen distinguishes Streamlit's 1 MB transport ceiling from the enforced 256 KiB export limit. It shows consultation facts from selected rows, four specification counts, and separate validation and replay indicators. Review uses readable, escaped tables for the complete selection, suggestion and delegation groups. The exact proposed Markdown remains in the technical dossier section. Delivery approval applies to the dossier, and suggested defaults remain unapproved by the customer. Technical traceability groups long identifiers in one wrapping, copyable code block.

The delivery result reports completion only when the shared workflow reports success. The result shows the preserved specification count, simulated receipt and tailor-review status, with a visual comparison of measured compact JSON byte sizes. The provider metrics section labels unavailable values. The workflow, registry, approval and CLI code received no Phase 3.1 changes.

| Verification in `atelier_week3` on Windows with Python 3.14.6 and Streamlit 1.68.0 | Result |
|---|---|
| Focused suite | 94 passed in 6.48 s |
| Default full suite | 446 passed in 8.98 s, including the 442 Phase 3 cases |
| `pip check` | No broken requirements found |
| `git diff --check` | Passed |

The focused run selected `test_gui_app.py`, `test_gui_controller.py`, `test_workflow.py`, `test_live_cli.py` and `test_orchestration.py` under `tests/`. Both commands used a workspace-local fixture root as described above. Four new tests cover selected-only consultation facts, full review row counts and exact delivered Markdown, escaped table content, and run-ID and reconciliation guidance on uncertain delivery.

Headless Chrome 158.0.8127.108 exercised the app on localhost with a fresh mock registry. Both uploads completed through approval and simulated delivery. Results showed 78/78 original specifications and 90.75% compact JSON byte reduction for the three-piece export, and 66/66 and 89.93% for the two-piece export. The browser check also covered drag-and-drop, file selection, invalid and duplicate rejection, all three decision groups, scrolling to additional table rows, explicit cancellation, refresh during review, and a repeated click after approval. The isolated registry recorded exactly two successful mock attempts. Desktop and 390 CSS pixel layouts were inspected. The browser verified dark text on the gold primary button and no horizontal overflow when the narrow review displayed long traceability values.

The publication review found no credentials, private destination links or runtime records in the refinement files. Browser checks used the committed synthetic fixtures with isolated storage. Live execution remains disabled.
