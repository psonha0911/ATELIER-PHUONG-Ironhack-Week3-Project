# Day 2 — offline input validation

15 December 2026 · Windows · Conda `Day_1` · Python 3.14.6 · Pydantic 2.14.4 · pytest 9.2.0

## Test results

The first test-first run stopped during collection with `ModuleNotFoundError` for
`src.input_validation`. After implementation, four fixture tests passed and
62 tests encountered setup errors. A rerun with `-x --tb=short` confirmed
`WinError 5` in pytest's default temporary directory. Each subsequent run
used a fresh directory under the repository's ignored `.pytest_cache`.

These portable PowerShell examples reproduce the checks from the repository root.
The results below are from the original runs using the Day_1 interpreter.

```powershell
conda activate Day_1
$base = ".pytest_cache/phase2-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -q --basetemp $base tests/test_input_validation.py --tb=short
$base = ".pytest_cache/phase2-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -q --basetemp $base
```

| Run | Result |
| --- | --- |
| Focused input validation | 70 passed in 0.50s |
| Full suite, currently the same tests | 70 passed in 0.47s |
| README offline example using Day_1 | Printed 78 |

## Fixture checks

| Original file in examples/ | Observed result |
| --- | --- |
| three-piece.json | Accepted, 78 rows, only canvas delegated |
| two-piece.json | Accepted, 66 rows, no Waistcoat rows |
| input_invalid_missing_id.json | INPUT_MISSING_FIELD for design_id |
| input_invalid_type.json | INPUT_INVALID_TYPE for schema_version |

Both accepted models matched the original parsed JSON via `model_dump()`,
including all ordered rows, option arrays and labels. Additional tests used
temporary files for malformed JSON, duplicate keys, byte and row limits,
strict types, UUIDs, catalog mismatches, label constraints, delegation,
required selections and sections, waistcoat scope and conditional conflicts.

The catalog supplies allowed IDs and field metadata. Full option-label meaning
and garment applicability remain upstream responsibilities. This run tested
offline validation only. No packages were installed and no API calls were made.
