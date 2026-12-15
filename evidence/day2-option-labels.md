# Day 2 — English option-label verification

15 December 2026 · Windows · Day_1 · Python 3.14.6

## Compatibility

Compared the supplied upstream catalog (schema 1, exporter 4ac6762,
rules 339c382) with the Day 1 allowlist using Python's JSON decoder.
The field ID sets matched. All 84 sections and field labels matched by
field ID, as did all 276 field-specific option IDs. Only use and style
allow multiple values. The old allowlist has no runtime role.

Checked each original export by pairing option IDs and labels by index,
using the vest ID for vestCount. Both parsed exports also matched the full
validated model dump, including row and option order.

| Export | Rows | Exact ID/label matches |
| --- | ---: | ---: |
| two-piece.json | 66 | 67 |
| three-piece.json | 78 | 78 |

## Context check

An additional in-memory check used a synthetic three-piece copy with
selected vestCount. For each of the five catalog count IDs, it tried both
label variants with each of five vest states (selected single or double,
suggested single or double, delegated). All 25 compatible cases preserved
the input and returned the catalog's neutral row count. All 25 incompatible
cases raised an input error for vestCount. These checks are separate from
the pytest totals.

Delegated closure stayed empty. The validation fallback did not establish
customer intent. A delegated count returned no neutral value. Missing vest
was rejected even with delegated vestCount. Future projection must check
selection status before using a neutral count.

## Automated tests

The initial focused run against the old validator produced 10 failures
and 70 passes. After implementation the focused suite passed all 80 tests.
The result below is from the original full run. This portable PowerShell
example uses the same Day_1 environment, a fresh temporary directory
and the same pytest options.

```powershell
conda activate Day_1
$base = ".pytest_cache/phase2-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -q --basetemp $base
```

**80 passed in 0.59s.** All checks were offline. The upstream exporter,
full garment applicability and future LLM projection were outside this check.
