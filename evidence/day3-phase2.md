# Day 3 Phase 2 — OpenAI Responses wrapper

15 December 2026 · Windows · Python 3.14.6 · openai 3.63.0 · pytest 9.2.0

All checks used synthetic exports. The original tests use a mocked client and SDK response objects. The 14 review regressions use the installed OpenAI SDK with an in-memory HTTP transport. No network calls or live credentials were used. The first test run failed on the missing wrapper. A later failure test exposed a null output list, which now yields `LLM_INVALID_RESPONSE`.

## Reproduce offline

With the pinned dependencies installed, run these commands from the repository root.

```sh
python -B -m pytest -p no:cacheprovider -q tests/test_llm_transform.py -k "sdk_ and not sdk_timeout"
python -B -m pytest -p no:cacheprovider -q tests/test_llm_transform.py
python -B -m pytest -p no:cacheprovider -q
```

The recorded runs used fresh temporary directories under ignored `.pytest_cache/` via pytest’s `--basetemp` option and short tracebacks. The commands above use the platform’s default temporary directory.

| Suite | Result |
|---|---|
| SDK transport regressions | 14 passed in 0.66s |
| Transformation, including the original 19 | 33 passed in 0.78s |
| Full project | 263 passed in 1.81s |

## Review corrections

The initial Phase 2 run recorded 19 focused and 249 total passes. Before correction, new tests reproduced two POSTs for each redirect, raw decoding exceptions and unvalidated response metadata.

- HTTP 307, 308, 429 and 500 now each produce one POST and `LLM_API_ERROR`. The captured request retained the default model, selected-only input, strict schema, `store=False`, 600-token cap and 30-second connect, read, write and pool timeouts.
- Truncated JSON and invalid UTF-8 in the HTTP envelope yield `LLM_INVALID_RESPONSE` with elapsed time and no raw response in the error message. Invalid JSON in generated text remains `LLM_INVALID_JSON`.
- Missing or malformed identifiers and negative, Boolean, string or fractional counts are discarded. Legitimate zeros survive. When all counts are unavailable or invalid, usage is null. The same checks apply when summary validation fails.

The redirect setting affects the dedicated client’s shared HTTP transport. It depends on the pinned SDK’s internal client attribute. Rerun the transport tests after SDK upgrades. The timeout is per HTTP operation, with no overall wall-clock deadline.

## Request and validation checks

| Fixture | Compact export bytes | Selected input bytes |
|---|---:|---:|
| Three-piece | 11,927 | 1,103 |
| Two-piece | 10,052 | 1,012 |

Counts cover compact UTF-8 JSON data only. Prompt and schema overhead are excluded. All usage values are synthetic. The mocked success test uses a simulated clock. The transport tests measure local elapsed time only.

- Verified selected-only input, unchanged source data, prompt reuse, strict two-field schema, `store=False`, 600 maximum output tokens, 30-second timeout and zero SDK retries.
- Oversized input and unavailable or blank instructions stopped before generation. API errors, timeout, refusal, incomplete responses, missing text and invalid summaries stopped after one attempt.
- Verified returned model and response ID, elapsed time, preservation of reported usage on invalid output, and null handling for absent or partial usage.

This wrapper milestone did not verify live access to `gpt-6-luna`, strict schema compatibility or real usage. At that stage the wrapper was separate from the CLI and did not add registry or live delivery behavior. See the [subsequent live results](day3-phase6.md#verified-live-results).
