# GUI Phase 5 — Live acceptance

The operator completed the first real GUI delivery using a fresh synthetic summer two-piece export. The operator reported strict validation and eligibility checks, synthetic-data attestation, review of the generated advisory summary, and separate approval of the Notion dossier.

## Live measurements

| Delivery | Specifications | Returned model | Input / output / total tokens | OpenAI request latency | Compact JSON original → projected | Byte reduction |
|---|---:|---|---:|---:|---:|---:|
| CLI three-piece technical acceptance | 78 | `gpt-6-luna` | 423 / 140 / 563 | 3.46 s | 11,927 → 1,103 | 90.75% |
| CLI two-piece tutor demonstration | 66 | `gpt-6-luna` | 402 / 97 / 499 | 2.31 s | 10,052 → 1,012 | 89.93% |
| GUI summer two-piece acceptance | 66 | `gpt-6-luna` | 613 / 216 / 829 | 4.01 s | 10,041 → 1,923 | 80.85% |

These are live measurements from the two previously documented CLI deliveries and the verified GUI evidence. All three live registry entries are finalized at `Awaiting tailor review`. The reduction compares compact UTF-8 JSON bytes. Token counts are separate API-reported usage. The measurements do not quantify token or cost savings. [Earlier CLI live evidence](day3-phase6.md#verified-live-results)

## Read-only GUI verification

- The saved final record has stage `complete`, outcome `success` and destination outcome `confirmed`. Its receipt matches the current successful reservation in SQLite, including the target, design, content hash, page and status.
- Revalidating the saved destination payload against the original source and validated advisory result confirmed all 66 rows. They comprise 21 selected preferences, 44 suggested defaults and one delegated decision. The selected projection, compact byte counts and API metrics matched the reported values.
- After the operator re-uploaded the identical file, the subsequent run recorded `DUPLICATE` at the registry check, with no model or token metrics, transformation result, destination payload, receipt or attempted POST. This stage precedes Notion preflight and OpenAI transformation. The rejection record intentionally omits the design identity. The operator identified the re-upload, and the registry contained only one delivery attempt for the successful GUI design.
- An immutable, read-only SQLite connection confirmed the two earlier CLI acceptance entries and the new GUI entry. File size and modification time checks confirmed the registry and both inspected evidence records remained unchanged during the review.

## Offline regression verification

The complete suite passed in `atelier_week3` on Windows with Python 3.14.6. Provider tests use injected transports and temporary storage. The offline checks ran separately from the live acceptance.

| Check | Result |
|---|---|
| `python -B -m pytest -q -p no:cacheprovider` | 479 passed in 9.45 s |
| `python -B -m pip --disable-pip-version-check check` | No broken requirements found |
| `git diff --check` | Passed |

Pytest used a workspace-local fixture directory because the managed Windows shell restricts its default temporary location. The publication review covered the two documentation changes. Private Notion URLs, identifiers, full runtime records and credentials remain local. No additional provider requests were made.

## Limits

Live processing is restricted to synthetic exports and the GUI runs on localhost for one operator. Simultaneous CLI and GUI preparation can make separate OpenAI requests before SQLite permits one delivery for the same design and target. The CLI handles explicit retry approval after a definite destination rejection. An uncertain delivery requires private reconciliation with the registry and evidence intact.
