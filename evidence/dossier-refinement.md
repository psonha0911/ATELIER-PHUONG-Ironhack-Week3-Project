# Tailor-facing dossier refinement

The earlier dossier asked the tailor to read export questions and internal identifiers alongside the choices. For example, `Jacket / How should the jacket close? (breast): Single-breasted [single]` now reads **Jacket closure** | Single-breasted. The full original record is available in the technical appendix.

The new sequence is a selected-only consultation overview, the AI-generated advisory summary for review, selected preferences, suggested defaults awaiting customer approval, delegated decisions, original technical specifications, technical traceability, and the manufacturing disclaimer. Specifications are counted and grouped by tailoring section within each decision class. A two-piece dossier omits the waistcoat section when there are no waistcoat rows. For the synthetic summer fixture, the overview displays Linen, Camel and Lighter as separate source selections and retains both selected occasion labels.

Python maps all **84 of 84** field IDs in the pinned catalog to concise English labels. The original field label is the fallback. Option meanings and order come from the validated source, including multiple selections. For a selected waistcoat button arrangement with no selected closure, the primary view displays neutral button rows and the appendix preserves the original option. Only the advisory summary comes from the model. The same Markdown feeds the CLI review, the GUI preview and the approved Notion request. The GUI makes the raw proposal available before approval.

The appendix groups records into bounded JSON arrays in fenced code blocks under a toggle. Every row retains its original section, field label, field ID, status, option IDs and option labels in source order. The traceability toggle carries the Design ID, Content Hash, schema version and rules revision. Database properties, canonical hashes, duplicate identity and single-POST delivery retain their existing contract.

## Synthetic request checks

| Case | Records recovered in order | Encoded POST body (bytes) | Top-level blocks | All blocks including children | Largest table (rows incl. header) | Appendix code blocks | Longest summary or appendix text (UTF-16 units) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Two-piece | 66 | 16,080 | 37 | 130 | 15 | 6 | 1,995 |
| Three-piece | 78 | 18,897 | 41 | 150 | 16 | 7 | 1,995 |
| Summer two-piece | 66 | 16,191 | 39 | 136 | 15 | 6 | 2,000 |
| Full catalog, mixed decisions | 84 | 26,285 | 56 | 178 | 8 | 7 | 2,000 |
| Full catalog, dense selections | 84 | 26,279 | 44 | 161 | 9 | 7 | 2,000 |

The two 84-row cases include a 1,200-code-point supplementary Unicode summary to exercise splitting. The validated bodies are within the 128 KiB integration limit, 100 children per container, 1,000 modeled blocks and 2,000 UTF-16 units per checked text item. Tables and toggles have at most one level of children. These measurements come from locally generated request bodies. The Markdown uses pipe tables, headings, fenced code blocks and heading toggles supported by the Markdown format. [Notion Markdown format reference](https://markdownformatting.com/notion)

## Verification

- Dossier, output validation and Notion client suite in `atelier_week3`: **140 passed in 0.60 seconds**.
- Focused workflow, CLI, GUI, registry and evidence suite: **231 passed in 9.36 seconds**.
- Complete offline suite: **490 passed in 11.01 seconds**, including all 479 baseline cases and 11 new cases. Assertions tied to the previous layout now check the new section structure, exact approved request and original record equality. Pytest used `-p no:cacheprovider -q` with an isolated `--basetemp` path to accommodate Windows temporary-directory permissions.
- `python -m pip check`: **No broken requirements found**.
- `git diff --check`: passed.
- Offline Chrome 158: the launcher responded on loopback. Three-piece, two-piece and summer mock previews showed the expected decision counts and original records in source order. The summer layout fit a 390 px viewport. Repeated approval submission produced one simulated POST, re-uploading that design returned `DUPLICATE`, and cancelling a separate review recorded cancellation. The browser check used an isolated mock registry and evidence directory.

After the pre-commit corrections to **Button type** and **Waistband fastening**, the focused dossier, output validation, Notion client, GUI and evidence tests passed **169 tests in 4.47 seconds**. The full offline suite passed **490 tests in 10.20 seconds** in `atelier_week3`. Both runs used isolated pytest temporary directories. The illustrative request changed only at those two labels, with identical properties, original records and traceability. The table above reflects the corrected request sizes. `pip check` and `git diff --check` passed.

## Limitations and operator live check

The three historical live deliveries used the earlier dossier. Live Notion rendering of the revised tables and collapsible appendices remains an operator check. The supported intake remains synthetic men's lounge suits. The renderer takes the tailoring label from the validated record and a renderer-only women's example exercises that behavior. Women's exports remain outside the pinned catalog and input contract. Deployment remains single-operator on localhost.

After the pre-commit safety review, follow the guarded live launch instructions in the [README](../README.md). Use a fresh synthetic two- or three-piece export with an unused design ID. Select Live, attest to synthetic data, review the advisory summary and the exact proposed dossier, then approve delivery separately. Follow the validated receipt privately. Check the property values and **Awaiting tailor review** status, the selected-only overview, decision counts, native tables, both toggles, all original rows in order and the manufacturing disclaimer. Compare the receipt and finalized outcome through the existing private reconciliation procedure if any step is uncertain. Keep destination identifiers and receipts private, and leave historical pages and registry entries intact.
