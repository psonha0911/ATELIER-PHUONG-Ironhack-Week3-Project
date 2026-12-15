# Day 3 Phase 1 — offline projection and summary validation

15 December 2026 · Windows · Conda `Day_1` · synthetic fixtures and mocked HTTP

New tests initially failed because the public helpers were missing. Additional CLI tests exposed generic payload errors for invalid mock summaries. The mock now validates raw JSON before payload construction.

| Check | Result |
|---|---|
| Selected preferences | Three-piece 12/78, two-piece 11/66. Original rows and ordering preserved. |
| Waistcoat | Selected counts use neutral rows for suggested or delegated closure. Unselected counts are omitted. |
| Summary | Malformed JSON and duplicate keys yield `LLM_INVALID_JSON`. Missing fields yield `LLM_MISSING_FIELD`. Both stop before a mock write. |
| Other rejections | `LLM_INVALID_TYPE`, `LLM_EXTRA_FIELD`, `LLM_INVALID_SUMMARY`, `LLM_INVALID_SOURCE_REFERENCES` |
| Payload | Original illustrative request still matches. Markdown escaping occurs during rendering. |

## Reproduction

Run in the Day_1 environment from the repository root. The sandbox denied access to pytest’s default temporary directory, so each run used a fresh directory under ignored `.pytest_cache/`.

```powershell
python -B -m pytest -p no:cacheprovider -q --basetemp=".pytest_cache/phase1-$([guid]::NewGuid())" --tb=short tests/test_input_validation.py tests/test_output_validation.py tests/test_integration.py
python -B -m pytest -p no:cacheprovider -q --basetemp=".pytest_cache/phase1-$([guid]::NewGuid())" --tb=short
```

Focused suite passed 158 tests in 0.99s. Full suite passed 230 tests in 1.17s.

No live generation or delivery occurred. Account access and strict structured output support for `gpt-6-luna` remain unverified. Row counts do not measure token usage.
