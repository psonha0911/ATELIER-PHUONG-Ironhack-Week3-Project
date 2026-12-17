# Ironhack submission closeout

The review starts from `main` at `2d3d6dd`, the recorded merge of the refined dossier. It uses the project contract, the documented milestone reviews and the tutor requests supplied for closeout. The complete original rubric and submission portal were unavailable for independent review.

## Requirements audit

| Status | Requirement | Evidence or action |
|---|---|---|
| Satisfied | Business problem, target customers and purpose | The [README](../README.md) explains handover errors, decision ownership, the intended tailoring and retail customers and the limits of the measured benefits. |
| Satisfied | Working integration, input/output contracts, limited AI role and human approval | The [integration contract](../contracts.md), [Day 1 framework review](day1-framework-review.md), [initial CLI live results](day3-phase6.md#verified-live-results) and [latest live verification](#latest-live-verification) cover five validated deliveries, exact-payload approval and a lossless appendix. The AI produces the advisory paragraph. The source remains authoritative. |
| Satisfied | Valid and rejected inputs, malformed or missing LLM output, API failure, duplicates and actionable errors | Both synthetic sample sizes are supported. The [Day 2 validation results](day2-input-validation.md) and [Day 4 reliability checks](day4-reliability.md) map the mandatory failures to tests and sanitized evidence. [AGENTS.md](../AGENTS.md#safety) explains the committed reservation and the no-replay rule. |
| Satisfied | Explain the input contract, show a rejection and identify the AI-generated portion | The [quick starts](../README.md#try-it-without-credentials) cover the happy path and show two deliberately invalid files. The demonstration checklist below identifies the summary, original records and one engineering decision. |
| Satisfied | Sanitized Notion and workflow screenshots | Nine operator-approved screenshots are linked from the [README walkthrough](../README.md#from-consultation-to-notion) and [troubleshooting](../README.md#troubleshooting). |
| Partially satisfied | Beginner reproducibility | The offline paths, measurements and package requirements are documented. The closeout smoke reused locally installed packages. A fresh remote clone and dependency installation remain unverified. |
| Outstanding | Final demonstration and submission | Rehearse and deliver the 18 December presentation, then submit the GitHub repository link. The final submission requires no video. |

The committed [refinement evidence](dossier-refinement.md#live-acceptance) records 63/63 specifications, split 21 selected, 41 suggested and one delegated, with 9,642 → 1,919 compact JSON bytes (80.10%), 622 / 299 / 921 API tokens and 3.97 seconds for OpenAI. It also confirms the receipt, registry finalization and pre-provider duplicate rejection. The three historical successes used the original layout. Visual acceptance was performed by the operator. Closeout reused the sanitized evidence for those claims.

## Latest live verification

The fifth live delivery used a synthetic charcoal Prince of Wales three-piece suit and the refined Notion layout. Read-only inspection verified completed evidence, a validated receipt matching the single finalized SQLite attempt and **Awaiting tailor review**. The saved dossier appendix reproduced **78/78** original specifications in order: 26 selected, 51 suggested and one delegated.

| Returned model | OpenAI tokens in / out / total | OpenAI request latency | Compact JSON original → projected | JSON byte reduction |
|---|---:|---:|---:|---:|
| `gpt-6-luna` | 732 / 340 / 1,072 | 4.94 s | 11,908 → 2,415 bytes | 79.72% |

Subsequent evidence recorded `DUPLICATE` at the registry check and `INPUT_MISSING_FIELD` at input validation, both before provider calls or a POST. The operator’s screenshots show the re-upload and the invalid sample. The cumulative live totals are **five confirmed deliveries** (two CLI and three GUI) and **351/351 original specifications preserved**. Across those runs, compact JSON shrank by **79.72–90.75%**. These percentages measure the selected data’s byte size before the prompt and schema overhead. They do not measure token, cost or end-to-end time savings.

## Publication screenshots

The [nine screenshots](screenshots/) are operator-approved. The original Atelier configurator illustrates a separate design. The live GUI and Notion walkthrough shows the charcoal three-piece handover. The appendix screenshot shows the original-records section collapsed and technical traceability expanded. The screenshots retain the operator’s existing blurs and the approved abbreviated synthetic Design ID.

## Presentation checklist

**Friday, 18 December 2026.** Short slide presentation and live demonstration, around 5–7 minutes in total.

1. Explain the business problem, who would use the handover and how the dossier separates confirmed preferences, suggestions and delegated decisions.
2. Show that one synthetic JSON export contains required metadata and catalog-backed specification rows. Reject `examples/input_invalid_missing_id.json` and explain the error.
3. Generate and review one valid dossier. Point to the advisory paragraph as the only AI-generated content. Open the original-record appendix and compare the preserved count and decisions.
4. Explain the engineering decision to save the approved request and commit a unique SQLite reservation before POST. Deliver, show the validated result, then re-upload the same file to demonstrate `DUPLICATE`. Present the verified live measures separately from mock results.
5. Rehearse offline with the supplied fixtures. For real delivery, the operator alone enables Live, supplies a fresh eligible synthetic export, confirms privacy, then explicitly approves the exact proposal. Have the offline mock and approved sanitized Notion screenshots ready if connectivity or a provider fails. A simulated result should be introduced as such.

## Reproduction and publication checks

The closeout reproduction used a source archive of `2d3d6dd`, a separate Python 3.14.6 virtual environment and disposable runtime storage inside the extracted project. Both sets of dependency pins matched the locally installed distributions and `pip check` passed. The CLI accepted the valid export, rejected both invalid fixtures, delivered all 78 rows in mock mode and then blocked a duplicate. Streamlit AppTest rejected the invalid upload, blocked the CLI’s prior mock design through the shared registry and completed the separate 66-row mock after explicit approval. The standard Streamlit launcher answered a local health check.

The virtual environment reused local packages. To verify a fresh remote download and installation, use a fresh folder and the two separate Conda environments in the [README quick starts](../README.md#try-it-without-credentials). Run the CLI commands in the base environment and the browser workflow in the GUI environment. Each checkout starts with a fresh mock registry.

The complete offline suite passed **490 tests in 9.63 seconds** in `atelier_week3`, using `python -B -m pytest -p no:cacheprovider -q` with an isolated `--basetemp`. The offline CLI and GUI smoke checks focused on the documented user journeys. `git diff --check` and local documentation link checks passed. The two closeout files were reviewed for publication safety.

The visual documentation update retains that 490-test baseline. The screenshot, Markdown and local link checks were repeated for this update. The full suite was not rerun because application code and tests were unchanged.
