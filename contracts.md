# System contracts — ATELIER PHUONG Tailor Handover
Day 1 reviewed baseline · 14 December 2026 · integration contract v1 (Notion)

## Use case and active scope
Turn exported bespoke suit preferences into a concise professional summary and transfer the validated handover to a Notion commission database for tailor review, without manually retyping the specification.
Source: existing offline ATELIER PHUONG handover JSON. Destination: one private Notion data source. One direct OpenAI language transformation. Synthetic conventional men's two-piece and three-piece lounge suits with trousers, in English. One local operator manually exports the JSON and explicitly confirms delivery. The CLI remains the standalone Ironhack submission. An optional localhost GUI can use the same Python workflow. No manufacturing authorization, public hosting, additional destinations, customer accounts, payments, image/PDF generation, garment rules engine, agents, MCP, RAG, automatic status changes or revision updates.

## System flow and trust boundaries
```mermaid
flowchart TD
  A[Offline Atelier app] -->|TB1: manual JSON export| B[Python: validate input and check registry]
  B -->|Live| V{Operator verifies synthetic, non-confidential data?}
  V -->|No| X
  V -->|Yes| P[Preflight destination]
  P --> C[Select only explicit preferences]
  C -->|TB2: minimized request| D[External OpenAI API]
  D -->|TB2: untrusted JSON| E[Python: validate LLM response]
  B --> F[Preserve original specifications]
  F --> G[Assemble and validate Notion payload]
  E --> G
  G --> H{Operator confirms submission?}
  H -->|No| X[Cancel without write]
  H -->|Yes| Q[Persist approved request evidence]
  Q --> I[Reserve pending in local registry]
  I -->|TB3: authenticated POST| J[External Notion API]
  J -->|TB3: response| K[Validate receipt and persist result]
  K --> L[Local sanitized evidence]
```
Before a live submission makes any external call, the operator must verify that the entire export, including option labels, is synthetic and contains no personal or confidential data. This check covers both OpenAI and Notion. Schema validation alone cannot establish that the data is safe to share.

Every failure records sanitized evidence. Mock mode replaces both APIs and uses isolated registry state.

| Boundary | Risk | Protection |
|---|---|---|
| TB1: Atelier → Python | Invalid or manipulated file, duplicates, personal information | Strict schema, allowlist, supported scope and duplicate checks; reject unexpected fields. Local files are not implicitly trusted. |
| TB2: Python ↔ OpenAI | Sensitive information, malformed or invented content | Selected preferences only, no secrets/IDs, strict JSON validation, source-reference membership, advisory summary reviewed against original facts. |
| TB3: Python ↔ Notion | Wrong destination, credential leakage, rate limits, ambiguous writes | Fixed configured data source, scoped token, validated payload/receipt, explicit confirmation, durable reservation, no blind POST retry. |
| Local browser ↔ Python (optional GUI) | Untrusted upload, stale approval, replayed action or request from another origin | Bind to loopback, retain browser origin and request-forgery protections, enforce the byte limit before decoding, keep credentials and actions server-side, invalidate stale drafts and consume approvals once. |
| Local state/evidence | Accidental disclosure or loss of submission history | Ignore runtime directory, sanitized synthetic evidence only, preserve SQLite registry; no automatic clearing. |

### Shared workflow and approval lifecycle

- **Inspect.** Use the same strict validator for paths and uploaded bytes. Check the registry for the selected mode and normalized configured target before preflight or transformation. Mock stays the default and uses isolated registry state. The live registry and evidence paths resolve from the repository root in both interfaces.
- **Prepare review.** In live mode, record explicit synthetic-data attestation for the inspected run, input digest, mode and normalized destination before any provider call. The upload digest covers the original bytes. The CLI binds the ordered validated snapshot it displays. Claim generation once per run, preflight the destination, then transform and validate the proposal. Hold the same preflighted Notion client for delivery and close the OpenAI transport after transformation.
- **Deliver.** Present the advisory summary, all original specifications and the destination. Bind explicit approval to the inspected context and the exact validated Notion request bytes. A prepared review expires after 10 minutes using a monotonic timer. Consume approval before delivery I/O and verify the binding again. Save approved request evidence and commit the pending reservation before one POST attempt. Once delivery is claimed, complete local receipt and outcome handling even if the presentation disappears.
- Changing the upload, mode or configured destination, cancelling, losing the preflighted client, or expiring the review invalidates the draft and its approvals. Start a fresh run and review. Release the Notion transport on expiry, cancellation, failure or completion. A browser refresh or reconnect cannot resume a run or trigger a provider call. The GUI must retain one server-owned workflow instance per active draft and route duplicate events through its action claims. Keep local settings and runtime records out of Git.
- SQLite is the durable write guard across interfaces and restarts. In-memory claims serialize actions within a run. Two distinct runs can both prepare before either reserves, and only one can reserve for the same design and destination. The existing rejection and reconciliation policy applies in both interfaces.
- GUI live mode requires `ATELIER_GUI_LIVE=1` in the server process and explicit browser selection. Both interfaces share the same server-side settings loader and client factories. The GUI validates the complete upload before reading destination configuration. Show the full source and normalized target before accepting synthetic-data attestation. Recheck the configured destination at generation and delivery, and invalidate a changed target before any further provider call. Real GUI verification is reserved for the operator in Phase 5.
- One browser session owns the server draft. A new session can discard it and start fresh with no inherited approval. Refresh, reconnect and duplicate events never initiate generation or delivery. Record a sanitized cancellation on explicit discard, including discard of an expired review. Show a live Notion link only after durable success. If receipt validation confirmed delivery but local finalization did not complete, report both states and require manual reconciliation. The GUI blocks resubmission after explicit rejection. The CLI retains the contracted operator retry flow.

## 1. Input contract
Source: ATELIER PHUONG, handover export v1, rules baseline 339c382. Method: a local UTF-8 JSON file or a local browser upload, one design per file. `contracts/HANDOVER.md` documents the export. The sole runtime catalog is `contracts/atelier-handover-catalog-339c382.json` (catalog schema 1, upstream exporter 4ac6762). Verify the catalog schema, source, handover version and rules revision before using its fields. The Day 1 allowlist is historical only. Files examples/three-piece.json and examples/two-piece.json are the original synthetic browser exports, unchanged.

Required root keys (no extra keys):
- schema_version: strict integer 1 (not string or Boolean).
- source: literal string atelier_phuong.
- rules_revision: literal string 339c382; other revisions require deliberate contract review.
- design_id: canonical lowercase hyphenated UUID.
- specifications: nonempty array, maximum 84 unique rows.

Each row requires exactly field_id, section, field_label, status, option_ids, option_labels.
- field_id: string in allowlist, unique across rows.
- section and field_label: exact strings from dictionary for that ID.
- status: selected | suggested | delegated.
- option_ids and option_labels: arrays of nonblank strings, same length, matching order. Each label must exactly match the catalog's English label for its field and option ID at that index. No trimming, translation, normalization or reordering. Limit each option label to 160 characters and reject line breaks and control characters. Labels remain data.
- delegated: both arrays empty; never recover a preview fallback.
- selected/suggested: one ID except use/style (one or more distinct IDs); all IDs must be allowed for that field. use=explore stands alone.
- Required explicit selections: cut=men, type=lounge, lower=pants, pieces=two or three.
- Require at least one row in Cloth, Jacket, Lapels, Finishing and Trousers. Three pieces require both vest and vestCount, even when delegated. Two pieces prohibit every Waistcoat row.
- Resolve vestCount labels by vest ID for selected or suggested vest. A missing vest always invalidates vestCount. For delegated vest, use the catalog's delegated_vest_fallback only to check the exported label. Closure remains undecided. Read neutral_button_rows from the catalog for a populated vestCount. An absent or delegated count has no row count. Keep derived information separate from the original specifications, hash and source evidence.
- Simple conditional checks for explicit/effective nondelegated parent values: no db row for single breast, no sb for double; no direction for flat pleats. Do not infer hidden choices from a delegated parent. No recreation of full JavaScript rules.
- Omitted use/style allowed. Other absent rows do not authorize inference. The upstream application remains responsible for full conditional applicability.
- Reject invalid JSON, duplicate JSON object keys, wrong type, unknown fields/options, missing required data and unsupported scope before any API call. Limit files and uploads to 256 KiB before decoding. No automatic coercion.

Invalid examples: examples/input_invalid_missing_id.json and examples/input_invalid_type.json (synthetic mutations).

## 2. LLM contract
Provider: OpenAI direct Responses API using the official Python SDK; `OPENAI_MODEL` defaults to `gpt-6-luna`, subject to account availability and structured-output support. Use one synchronous call per eligible live submission with strict JSON schema (exactly two required properties, no extras). No conversation history, tools, fallback providers, AI judges or repair loops. Reject refusals, incomplete responses, missing text or API errors. Validate the returned JSON independently of provider schema enforcement.

**Input:** compact JSON array of selected rows only, each with `field_id`, `field_label`, `option_labels`. Preserve ordering and English labels with one projection exception. When vestCount is selected and vest is suggested or delegated, use a neutral label such as `5 button rows` from neutral_button_rows. Never infer a closure or total button count. Omit suggested or delegated vestCount entirely. No full export, suggested/delegated decisions, IDs identifying people/designs, notes, measurements, pricing or routing. The sole instruction text is `contracts/llm-prompt.txt`. Treat source strings as data, not instructions. Python retains all original rows for the final page. Reject a projected request over 32 KiB UTF-8 rather than truncate facts.

**Output:** exact JSON object:
- `summary`: nonblank, plain-text English, at most 1200 characters.
- `source_field_ids`: nonempty unique array of selected field IDs actually used; includes cut, type, lower, pieces. No unknown or nonselected IDs.

No invented construction, measurements, materials, prices, approvals or missing facts. Omit unknowns. No commands or routing. Check shape, types, lengths, source-reference membership and required IDs. These checks do **not** prove prose accuracy or that cited facts are faithfully expressed. The operator reviews all original rows, including suggestions and delegated items, alongside the summary before any write. The original source remains authoritative.

**Efficiency:** 600 maximum output tokens per request; 30-second explicit SDK timeout and `max_retries=0`. One attempted call per run; no automatic LLM retry. Use low temperature (0) if supported; this is not a guarantee of determinism. Record actual model, response ID, input/output/total tokens and LLM elapsed time from API usage and a monotonic timer; unavailable usage is null, never invented. Report input data reduction separately from actual tokens. If model/limit fails, stop and review rather than silently changing the contract. Keep costs optional: only calculate with documented current rates. Reject invalid/duplicate inputs and preflight failures before paying for the LLM.

Valid authored example: `examples/llm_response_illustrative.json`. Rejected examples: plain prose; {"summary":"A suit."}; references to delegated canvas or unknown IDs. Mock responses are not real model evidence. Day 3/4: test both source examples in mock mode and at least one with the real model; a second live sample is optional. Compare clarity and API-reported token usage where available; adjust prompt only if a measured problem warrants it.

## 3. Destination contract — Notion
### Destination setup (manual, Day 2)
Create one private database named `ATELIER PHUONG — Tailor Handover`, with one data source and no automations. Use exactly these four properties (case-sensitive):

| Property | Notion type | Source / allowed value |
|---|---|---|
| Name | Title | Python-generated `AP — Two-piece suit — <first 8 UUID characters>` or `AP — Three-piece suit — <first 8 UUID characters>` |
| Design ID | Text (API rich_text) | Full canonical source UUID |
| Content Hash | Text (API rich_text) | 64 lowercase hexadecimal SHA-256 characters |
| Status | Select | Exactly `Awaiting tailor review` on creation; pre-create this option |

A table view is sufficient. A manually configured board view is optional; no API view creation. Use a private internal connection with read and insert content capabilities, shared with only the demo database. Workspace owner permission may be needed. No OAuth, public sharing, MCP, automated database creation or page updates. Configure `NOTION_TOKEN` and `NOTION_DATA_SOURCE_ID` manually; data source ID is not the database container ID. Pin the documented API version `2026-12-01` (`Notion-Version` header; review if unavailable). Preflight GET `https://api.notion.com/v1/data_sources/{data_source_id}` verifies configured ID and required property names/types/status option; fail closed on mismatch. Day 2: user runs explicit read-only preflight; test the write path using a mock receipt without the LLM. Do not create a live page for either main fixture on Day 2; reserve the first actual write for the full integration. Run preflight once before the live LLM call.

### Write request
`POST https://api.notion.com/v1/pages` using HTTPS, `Authorization: Bearer <NOTION_TOKEN>`, `Notion-Version: 2026-12-01`, `Content-Type: application/json`. Use requests with connect/read timeouts of 5/30 seconds; no redirects for credentialed calls. Python creates the following JSON body:

| Field | Type / validation |
|---|---|
| parent | Object with type `data_source_id` and data_source_id equal to configured valid UUID |
| properties | Object containing exactly Name (title), Design ID (rich_text), Content Hash (rich_text), Status (select) using schema above |
| markdown | Nonempty string with deterministic headings, tables, a separately labeled advisory AI summary and a lossless technical appendix |
| markdown_version | Literal `v2` |
| allow_async | Boolean false; synchronous create only |

Use a single page creation call with the content included. Do not separately append content or apply a template. Python owns routing, title, hash, status and Markdown formatting. Escape Markdown/control syntax so values remain plain text. The complete payload remains limited to 128 KiB of encoded UTF-8 JSON. The renderer budgets 2,000 UTF-16 units per rich-text value or code body, up to 100 children per level and 1,000 blocks total. It emits only headings, paragraphs, pipe tables, fenced code and Markdown v2 toggles. Reject over-limit requests before POST.

Page body, in this order: selected-only consultation overview; advisory AI-generated summary for review; selected customer preferences; suggested defaults not approved by the customer; delegated decisions for the tailor; original technical specification records; technical traceability and `Not a manufacturing authorization. Physical measurements and fitting require professional confirmation.`

In the three decision groups, present each source row once in a table for its original tailoring section. Omit empty sections and state the count for each decision group. Use deterministic display names keyed by the catalog field ID, falling back to the original label. Show the exact ordered option labels and leave delegated choices for the tailor. When waistcoat closure is unselected, use the catalog's neutral button-row count for the populated waistcoat count in the primary view. Keep the original label in the appendix. The overview includes configuration, tailoring category, occasion, fabric, colour and shade only when explicitly selected. The renderer uses the tailoring category supplied in the source. The existing synthetic men's two- and three-piece lounge-suit input scope still applies.

The appendix keeps every original record in source order inside a collapsible Markdown v2 toggle. Each bounded code block contains a valid JSON array. Concatenating the arrays reproduces the source specifications with the original section, field label, field ID, status and ordered option IDs and labels. Technical traceability retains the Design ID, schema version, rules revision and Content Hash. The original source JSON also remains in local evidence. The CLI displays the exact Markdown during review. The GUI renders that same proposal with the technical records and raw Markdown accessible. Both approve the exact request bytes that are revalidated before delivery.

Valid illustrative request: `examples/notion_request_illustrative.json` (full three-piece example, reserved mock target ID `00000000-0000-4000-8000-000000000001`, no auth, no execution). Rejected example: `examples/notion_request_invalid.json` (missing Design ID property). Reject mismatched parent, missing or wrong-type properties, wrong status, missing source traceability, missing rows, empty/oversize Markdown, invalid reference or malformed payload before POST. Mock target ID must never be accepted in live mode.

### Response and evidence
Expect HTTP 200 and a JSON page object: `object=page`, valid UUID `id`, `parent.type=data_source_id`, parent data_source_id matches configured target, valid HTTPS Notion page URL (`url`, notion.so or notion.site and their subdomains, or notion.com and its subdomains), and returned Name, Design ID, Content Hash, Status matching the requested values. Allow unrelated API metadata; normalize UUIDs before comparison. Reject missing/malformed/mismatched receipt as uncertain rather than success. Keep sanitized receipt with page ID/URL, source ID/hash, status and target ID. `examples/notion_response_mock.json` is a synthetic illustration, not API evidence. Automated tests mock API calls. Live demo target: open the created page and check summary, all rows and traceability; optionally retrieve page Markdown read-only for evidence (not required in MVP). If readback fails, retain created receipt and do not recreate. Never expose private page links in public submission evidence without authorization; redact workspace identifiers if needed.

Official API references (reviewed for this Day 1 contract, live access untested):
- https://developers.notion.com/reference/post-page
- https://developers.notion.com/reference/retrieve-a-data-source
- https://developers.notion.com/guides/authorization/overview
- https://developers.notion.com/reference/request-limits
- https://developers.notion.com/reference/retrieve-page-markdown

OpenAI API: https://platform.openai.com/docs/guides/structured-outputs. Day 3 live verification remains pending. The operator must verify that the configured model is available at runtime for the operator’s account and supports the required strict Responses output schema.

## Duplicate and error policy
One page per source UUID per configured destination/mode. Hash canonical JSON containing schema_version, source, rules_revision and specifications (sort object keys and rows by field_id; preserve option array order; UTF-8, ensure_ascii=False, compact separators). Persist UUID + hash + target + state + page ID/URL in SQLite under runtime/, with unique UUID per destination/mode. Use separate mock and live state; test databases are temporary.

- Check registry before the LLM; same UUID/same hash after success = DUPLICATE; changed hash = REVISION_REQUIRES_REVIEW. No automatic update/create for either. Pending or uncertain attempts block replay.
- After review, atomically reserve pending before POST; if reservation or required evidence preparation fails, do not POST. After success validate and store receipt. If write may have happened but receipt/state cannot be recorded, retain pending and stop for manual reconciliation using Design ID and Content Hash. Never clear state automatically.
- Explicit rejection (e.g. 400/401/403/404/429) = DESTINATION_FAILED. An explicit failed state permits a new run only after the operator reviews the rejection, verifies no page was created and confirms retry; keep prior run evidence. Record 429 Retry-After and do not retry before the advised delay. No automatic write retry. A timeout, 5xx, conflict or malformed/mismatched receipt = DESTINATION_UNCERTAIN; block replay and reconcile manually. Treat other ambiguous failures conservatively. No blind write retries.
- Read-only preflight may retry transient connection/429/5xx failures once with bounded exponential delay + jitter, honoring Retry-After if <= 10 seconds; otherwise stop. Never retry auth/schema failures. No retry loop or circuit breaker. LLM policy above.

Retry-After handling supports ASCII decimal seconds through 9,999,999,999. Leading zeros are allowed. A missing header imposes no delay. A supplied header that cannot be interpreted safely, including an HTTP-date or an oversized value, stops preflight without a retry. For HTTP 429 on POST, it blocks replay in the registry as uncertain until manual reconciliation. Record the safe outcome without storing the raw header.

Scope is one local operator with intact registry, not distributed exactly-once delivery. Registry failure must stop writes. No automatic reconciliation workflow in MVP.

## Evidence and run modes
CLI modes are mutually exclusive: default/`--mock` (both APIs mocked, isolated registry), `--validate-only` (local checks only), `--check-destination` (user-run read-only preflight; needs only Notion configuration, not an OpenAI key), `--live` (actual APIs, explicit confirmation before POST). No network on import or in automated tests. No real credentials loaded for mock/validate. Mock results must be deterministic and valid for each supplied fixture; never reuse unrelated source references. Nonzero exit for rejected/failed runs; clear stage and error code, no raw secret-bearing exceptions.

Use a local run ID, timestamp, mode, stage, outcome, error code and destination-write attempted flag. After input validation save synthetic source ID/hash, original rows and minimized LLM request; record actual result/usage and destination body without auth. Save sanitized receipt/status and page ID/URL after successful delivery. Persist pending state and request evidence before POST. Sanitize/redact or omit unsafe raw values and exceptions; never log auth headers, environment values or unvalidated input contents. Ignore runtime/ in Git; manually copy approved sanitized synthetic evidence into evidence/. Keep private URLs/workspace identifiers out of public evidence. Distinguish authored examples, mocks and live results.

## Acceptance and failure tests
Cover all six cases below with test-first fixture mutations and injected mocks. Assert that invalid source input triggers zero external API calls, including preflight. Invalid LLM output or an invalid destination payload must trigger zero Notion write requests. Read-only preflight may already have occurred in those cases.

| Required case | Expected error | Destination POST |
|---|---|---|
| Missing input field | INPUT_MISSING_FIELD | No |
| Invalid input type | INPUT_INVALID_TYPE | No |
| Malformed LLM JSON | LLM_INVALID_JSON | No |
| Missing LLM output field | LLM_MISSING_FIELD | No |
| Destination API failure | DESTINATION_FAILED / DESTINATION_UNCERTAIN | At most one attempted POST; no blind retry |
| Duplicate successful source | DUPLICATE | No; also no LLM call |

- Both supplied valid files pass validation. For the three-piece example preserve 78 rows, including 1 delegated canvas; two-piece preserves 66 rows and no waistcoat. All original rows remain unchanged in the deterministic output; no omitted or invented authoritative values.
- Successful path creates one Notion page after confirmation; source ID/hash and all source rows are present; destination response validated. At least one real end-to-end live run with synthetic input after user configures credentials; record page receipt and inspect page content. If access unavailable, document blocker and demonstrate safe mock per assignment, not as live success.
- All six cases above covered by automated tests; zero invalid records sent in tests; at least two recorded error examples. Test LLM refusal/incomplete/API error and preflight failure, and verify no LLM call for invalid/duplicate input. Record one actual generated LLM result and one destination receipt or explicitly labeled safe mock.
- Extra tests: unknown option, duplicate row, incorrect status, invalid UUID, unsupported revision, two-piece with waistcoat, changed content for same UUID, cancelled confirmation, wrong response parent/property, pending reservation after restart, preflight mismatch, rate limit. Mock calls in automated tests; no secrets or external traffic during test suite.
- One defined LLM transformation; at most one LLM call per eligible run; output cap 600 tokens; actual usage recorded when available. No other destinations, zero credential exposure, another student can reproduce the project from README and examples. No claims of passing tests until executed. No manufacturing or full semantic validation claims. Day 5 demo (5–7 min): problem, systems, input contract, happy path, destination page, failure, AGENTS.md decision; submit repository link with evidence and tested dependency versions.
- The final submission uses a short presentation and live demonstration on Friday, 18 December 2026. A separate final video is no longer required.
