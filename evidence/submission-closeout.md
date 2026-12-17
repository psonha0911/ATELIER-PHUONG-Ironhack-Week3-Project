# Project verification

The verification review used `main` at `2d3d6dd`, the recorded merge of the refined dossier, and drew on the project contract and milestone evidence. The latest live verification is recorded separately below.

## Verification coverage

| Status | Area | Evidence |
|---|---|---|
| Satisfied | Business problem, target customers and purpose | The [README](../README.md) explains handover errors, decision ownership, the intended tailoring and retail customers and the limits of the measured benefits. |
| Satisfied | Working integration, input/output contracts, limited AI role and human approval | The [integration contract](../contracts.md), [Day 1 framework review](day1-framework-review.md), [initial CLI live results](day3-phase6.md#verified-live-results) and [latest live verification](#latest-live-verification) cover five validated deliveries, exact-payload approval and a lossless appendix. The AI produces the advisory paragraph. The source remains authoritative. |
| Satisfied | Valid and rejected inputs, malformed or missing LLM output, API failure, duplicates and actionable errors | Both synthetic sample sizes are supported. The [Day 2 validation results](day2-input-validation.md) and [Day 4 reliability checks](day4-reliability.md) map the mandatory failures to tests and sanitized evidence. [AGENTS.md](../AGENTS.md#safety) explains the committed reservation and the no-replay rule. |
| Satisfied | Reproduce an accepted and a rejected input | The [quick starts](../README.md#try-it-without-credentials) cover a complete offline handover and two deliberately invalid files. |
| Satisfied | Sanitized Notion and workflow screenshots | Nine operator-approved screenshots are linked from the [README walkthrough](../README.md#from-consultation-to-notion) and [troubleshooting](../README.md#troubleshooting). |
| Partially verified | Clean-environment setup | The offline workflow was reproduced with locally installed packages. A fresh remote clone and dependency installation were outside that verification. |

The committed [refinement evidence](dossier-refinement.md#live-acceptance) records 63/63 specifications, split 21 selected, 41 suggested and one delegated, with 9,642 → 1,919 compact JSON bytes (80.10%), 622 / 299 / 921 API tokens and 3.97 seconds for OpenAI. It also confirms the receipt, registry finalization and pre-provider duplicate rejection. The three earlier successes used the original layout. The operator reviewed the rendered dossier.

## Latest live verification

The fifth live delivery used a synthetic charcoal Prince of Wales three-piece suit and the refined Notion layout. Read-only inspection verified completed evidence, a validated receipt matching the single finalized SQLite attempt and **Awaiting tailor review**. The saved dossier appendix reproduced **78/78** original specifications in order: 26 selected, 51 suggested and one delegated.

| Returned model | OpenAI tokens in / out / total | OpenAI request latency | Compact JSON original → projected | JSON byte reduction |
|---|---:|---:|---:|---:|
| `gpt-6-luna` | 732 / 340 / 1,072 | 4.94 s | 11,908 → 2,415 bytes | 79.72% |

Subsequent evidence recorded `DUPLICATE` at the registry check and `INPUT_MISSING_FIELD` at input validation, both before provider calls or a POST. The operator’s screenshots show the re-upload and the invalid sample. The cumulative live totals are **five confirmed deliveries** (two CLI and three GUI) and **351/351 original specifications preserved**. Across those runs, compact JSON shrank by **79.72–90.75%**. These percentages measure the selected data’s byte size before the prompt and schema overhead. They do not measure token, cost or end-to-end time savings.

## Publication screenshots

The [nine screenshots](screenshots/) are operator-approved. The original Atelier configurator illustrates a separate design. The live GUI and Notion walkthrough shows the charcoal three-piece handover. The appendix screenshot shows the original-records section collapsed and technical traceability expanded. The screenshots retain the operator’s existing blurs and the approved abbreviated synthetic Design ID.

## Reproduction and publication checks

The reproduction check used a source archive of `2d3d6dd`, a separate Python 3.14.6 virtual environment and disposable runtime storage inside the extracted project. Both sets of dependency pins matched the locally installed distributions and `pip check` passed. The CLI accepted the valid export, rejected both invalid fixtures, delivered all 78 rows in mock mode and then blocked a duplicate. Streamlit AppTest rejected the invalid upload, blocked the CLI’s prior mock design through the shared registry and completed the separate 66-row mock after explicit approval. The standard Streamlit launcher answered a local health check.

The virtual environment reused local packages. To verify a fresh remote download and installation, use a fresh folder and the two separate Conda environments in the [README quick starts](../README.md#try-it-without-credentials). Run the CLI commands in the base environment and the browser workflow in the GUI environment. Each checkout starts with a fresh mock registry.

The complete offline suite passed **490 tests in 9.63 seconds** in `atelier_week3`, using `python -B -m pytest -p no:cacheprovider -q` with an isolated `--basetemp`. The offline CLI and GUI smoke checks focused on the documented user journeys. `git diff --check`, local documentation link checks and publication review passed.

The visual documentation update retains that 490-test baseline. The screenshot, Markdown and local link checks were repeated for this update. The full suite was not rerun because application code and tests were unchanged.
