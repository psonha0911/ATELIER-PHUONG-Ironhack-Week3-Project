# Day 1 framework audit — 14 December 2026
Static review only; no Python application, external calls, dependency installation or runtime tests. Original examples, catalog, upstream documentation and previous evidence unchanged byte-for-byte.

## Course concepts applied
- Week 1: Python functions/data structures, Git checkpoints, structured output with Pydantic (`m1_08_generative-ai.ipynb`).
- Week 2: small helpers, DRY, API wrappers and test-first refactoring (`m2_02_automation-with-python.ipynb`); compact prompts and empirical refinement (`m2_02_advanced-prompt-techniques.ipynb`); actual API usage (`m2_02_integration-patterns.ipynb`); bounded safe retries and jitter (`m2_01_api-fundamentals.ipynb`). Reflection lab: root-cause checks and concise retros. No additional runtime agents/skills, parallel calls, RAG, provider fallback or circuit breaker.

## Static checks
- All JSON fixtures parse; 84 catalog field IDs; both exports pass shape, scope, ID, option membership and status/array checks. Full option-label semantics and conditional rules not independently proven.
- Illustrative Notion request hash recomputed and matches; all 78 field ID markers occur once; Markdown v2 and synchronous create flags present.
- Official Notion create-page and retrieve-data-source documentation checked; API 2026-12-01 supports the proposed fields. No live permissions/model access tested.
- Day 2 uses mock writes and user-run read-only preflight; avoids contaminating Day 3 duplicate state.

## Measured input projection (compact UTF-8 JSON bytes, not tokens)
| Fixture | All rows | Selected rows | Full export bytes | LLM data bytes | Reduction |
|---|---:|---:|---:|---:|---:|
| three-piece.json | 78 | 12 | 11,927 | 1,103 | 90.8% |
| two-piece.json | 66 | 11 | 10,052 | 1,012 | 89.9% |

Prompt and output schema overhead are excluded from this comparison. Actual API input/output tokens and elapsed time must be measured during live execution.

## Day 1 review and approved corrections
All six Ironhack Day 1 documentation requirements were met. The review reproduced both projection measurements and the illustrative request hash, verified all 78 grouped rows and found no obsolete destination references.

- Corrected the acceptance checks to distinguish zero external calls for invalid source input from zero Notion writes for invalid LLM output or payloads after possible read-only preflight.
- Added operator verification of synthetic, non-confidential source data before live transmission to either OpenAI or Notion.

## Remaining checks
Day 2 checks are pending for Python dependency compatibility, Notion authentication and schema, and runtime availability of the configured OpenAI model with the required strict structured output. Runtime tests, live generation and delivery verification remain outstanding.

**Day 3 documentation correction.** The intended default has been `gpt-6-luna` since Day 1. The earlier model name was a documentation error. This correction leaves recorded results unchanged and does not establish live compatibility.
