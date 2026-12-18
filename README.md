# ATELIER PHUONG

*The Anatomy of Elegance.*

## AI-assisted handover for bespoke tailoring

A digital suit consultation can record dozens of choices, from the cloth to the shape of the lapels. Copying these details into a tailor’s work brief takes repetitive effort and can drop a detail or make a suggested default look like a confirmed choice.

ATELIER PHUONG turns a consultation export into a **Notion tailor dossier**. The page starts with a consultation overview and a short advisory summary. It separates confirmed preferences, suggested defaults and decisions left to the tailor. The collapsible appendix keeps every original specification in export order, so the tailor can trace each choice back to the source.

This workflow is intended for bespoke tailoring businesses, made-to-measure brands, luxury retailers offering personalized garments and teams building digital garment configurators. The project demonstrates that a validated export can reach Notion with all specifications intact and that repeat submissions are blocked. Reduced retyping and clearer handovers are potential business benefits. Time saved, adoption and financial impact have yet to be measured.

[See the live walkthrough](#from-consultation-to-notion) · [See the verified results](#verified-results) · [Try the offline demo](#1-get-the-project) · [Read the technical documentation](#want-to-go-deeper-technical-documentation)

![Original Atelier configurator comparing twin vents, a centre vent and no vent on the back of a jacket](evidence/screenshots/atelier-suit-configuration.png)

*The original Atelier configurator, shown with a different example design from the charcoal Prince of Wales handover below.*

## From consultation to Notion

~~~mermaid
flowchart TD
    A["Atelier configurator exports JSON"] --> B["Python validates the export and checks for duplicates"]
    B --> C["Operator confirms synthetic data is safe to share"]
    C --> D["Python checks the private Notion destination"]
    D --> E["Python selects only confirmed preferences"]
    E --> F["OpenAI generates the advisory summary"]
    F --> G["Python validates the summary and builds the dossier"]
    B -->|"Original specifications"| G
    G --> H["Operator reviews and approves the exact proposal"]
    H --> I["Python saves evidence and reserves the delivery in SQLite"]
    I --> J["Notion creates one page"]
    J --> K["Python validates the receipt and records the outcome"]
~~~

**In this handover, only the advisory summary uses AI.** Python checks the input, keeps the original decisions and builds the same dossier from the same data and summary. The operator checks the advisory wording against the source before delivery. The dossier supports tailor review. Physical measurements and fitting still require professional confirmation.

| Before | In the refined dossier |
|---|---|
| Jacket / How should the jacket close? (breast) → Single-breasted [single] | **Jacket closure** → Single-breasted. The full record is in the technical appendix. |

### The delivered dossier

![Live Notion dossier showing Awaiting tailor review, the consultation overview and the labeled AI advisory summary](evidence/screenshots/notion-refined-overview.png)

*The charcoal Prince of Wales three-piece dossier in Notion. The consultation table comes from the export. OpenAI wrote the advisory paragraph beneath it.*

<details>
<summary>See the live upload, review and delivery</summary>

**Upload and inspect.** The GUI validates the export and checks for duplicates. The operator confirms the data is synthetic before generation.

![Live upload inspection showing 78 specifications, 26 selected, 51 suggested and one delegated, with the synthetic-data confirmation checked](evidence/screenshots/gui-live-upload-inspection.png)

**Review and approve.** The operator compares the AI advisory summary with the original specifications and separately approves the exact Notion proposal.

![Live dossier preview showing the advisory summary, selected specification tables and separate delivery approval](evidence/screenshots/gui-live-dossier-review.png)

[Open the full-size review screenshot](evidence/screenshots/gui-live-dossier-review.png)

**Confirm delivery.** The GUI shows a validated live receipt, 78/78 preserved specifications and **Awaiting tailor review**.

![Successful live delivery with a validated Notion receipt, 78 of 78 specifications preserved and the recorded OpenAI metrics](evidence/screenshots/gui-live-delivery-success.png)

</details>

<details>
<summary>See the Notion specification tables and technical traceability</summary>

![Notion tables grouping the 26 selected preferences by consultation, cloth, jacket, lapels and finishing](evidence/screenshots/notion-refined-specifications.png)

*The selected preferences use native Notion tables and concise tailoring labels.*

![Notion delegated jacket construction decision, collapsed original-records section for 78 specifications and expanded technical traceability with identifiers blurred](evidence/screenshots/notion-refined-technical-appendix.png)

*The original-records section is collapsed. Technical traceability is expanded, with private values blurred.*

</details>

## Verified results

**490 offline tests passed.** The pinned catalog has 84 supported field definitions. The credential-free mock uses simulated responses and a simulated receipt. **Five live deliveries** used real OpenAI and Notion calls: two CLI and three GUI, with **351/351 original specifications preserved**. Each receipt matched a finalized SQLite entry at **Awaiting tailor review**.

| Live delivery | Layout | Specifications | OpenAI tokens in / out / total | OpenAI request | Compact JSON original → projected | Byte reduction |
|---|---|---:|---:|---:|---:|---:|
| CLI three-piece technical acceptance | Original | 78 | 423 / 140 / 563 | 3.46 s | 11,927 → 1,103 bytes | 90.75% |
| CLI two-piece live verification | Original | 66 | 402 / 97 / 499 | 2.31 s | 10,052 → 1,012 bytes | 89.93% |
| GUI summer two-piece acceptance | Original | 66 | 613 / 216 / 829 | 4.01 s | 10,041 → 1,923 bytes | 80.85% |
| GUI black double-breasted evening suit | Refined | 63 | 622 / 299 / 921 | 3.97 s | 9,642 → 1,919 bytes | 80.10% |
| GUI charcoal Prince of Wales three-piece suit | Refined | 78 | 732 / 340 / 1,072 | 4.94 s | 11,908 → 2,415 bytes | 79.72% |

All five runs returned `gpt-6-luna`. The operator approved the GUI and native Notion presentation in the first refined-layout run and reported that all 12 acceptance checks passed. The latest run preserved all **78** rows in order: 26 selected preferences, 51 suggested defaults and one delegated decision. Its repeat upload was rejected before either provider was called. [CLI live records](evidence/day3-phase6.md#verified-live-results) · [Original GUI live record](evidence/gui-phase5.md) · [First refined dossier acceptance](evidence/dossier-refinement.md#live-acceptance) · [Latest live verification](evidence/submission-closeout.md#latest-live-verification)

JSON is the structured text used to carry the consultation data. The observed **79.72–90.75%** byte reduction compares the full export with the smaller selection sent for summarization, using compact UTF-8 JSON for both. It excludes the prompt and response schema. API-reported tokens and OpenAI request latency were measured separately. Token, cost and end-to-end time savings were unmeasured.

[Download the project presentation (PowerPoint)](presentation/AI-Assisted-Tailor-Handover-Presentation.pptx) for a short overview of the business case, workflow and verified results.

## Try it without credentials

Start with the browser demo. **Offline mock** simulates OpenAI and Notion on your computer, so you need no accounts or credentials and no real Notion page is created. The included sample files let you try the workflow without access to the original Atelier app.

### 1. Get the project

1. Install Miniconda or Anaconda to manage Python. The tested Python version is **3.14.6**. For the clone option you also need Git.
2. On the [GitHub project page](https://github.com/psonha0911/ATELIER-PHUONG-Ironhack-Week3-Project), choose **Code → Download ZIP**, then extract it. Open the extracted folder containing `README.md`, `requirements.txt` and `examples/`. Alternatively, open a terminal and clone the project:

   ~~~sh
   git clone https://github.com/psonha0911/ATELIER-PHUONG-Ironhack-Week3-Project.git
   cd ATELIER-PHUONG-Ironhack-Week3-Project
   ~~~

3. Use a Conda-enabled terminal. On Windows, open **Anaconda PowerShell Prompt** or **Anaconda Prompt**, then use `cd "path-to-the-extracted-folder"` with your folder’s actual path if you downloaded a ZIP. Run `dir` to check that `README.md` is visible. On macOS or Linux, use a Conda-enabled Terminal and `ls`. Windows users can run Git commands in Git Bash, then switch to a Conda-enabled prompt for Python setup if Git Bash cannot activate Conda.

### 2. Install and start the browser interface

A Conda environment is a separate copy of Python and its dependencies. Use a new environment so the project’s versions do not interfere with other applications. A requirements file lists the package versions to install. Initial downloads need internet access. The demo itself runs locally.

~~~sh
conda create --name atelier-gui python=3.14.6 pip
conda activate atelier-gui
python --version
python -m pip install -r requirements-gui.txt
python -m pip check
python -m streamlit run src/gui.py
~~~

Confirm the Python version and look for `No broken requirements found`. Streamlit serves the interface from your machine. Open [http://127.0.0.1:8501](http://127.0.0.1:8501) in your browser. This local address is only reachable on your own computer. Leave the terminal running while you use the app.

### 3. Try a simulated handover

1. Leave **Offline mock** selected. Upload `examples/three-piece.json` with **Browse files** or drag it into the upload area. The demo should show 78 specifications, valid input and successful duplicate eligibility. The application accepts one file up to 256 KiB even though the uploader displays a 1 MB transport limit.
2. Select **Generate advisory summary**. Read the simulated summary and the three decision groups. Open the original records and **Full proposed Notion dossier** to inspect the exact proposed Markdown.
3. Check **I reviewed the exact proposal and all original specifications**, then select **Deliver to Notion (mock)** within 10 minutes.
4. Expect **Simulated delivery complete**, a validated mock receipt and **78/78** preserved specifications. This run has no real model, token count or OpenAI latency.
5. To see the duplicate safeguard, select **Start new handover** and upload the same file. For a different valid handover, use `examples/two-piece.json` (66 specifications). For a rejection example, upload `examples/input_invalid_missing_id.json`.
6. To stop the app, press **Ctrl+C** in the terminal running Streamlit.

## Command-line quick start

The command-line interface (CLI) runs directly in a terminal and uses only the base dependencies. Start in the project folder. Use a separate environment if you want to test the CLI without Streamlit.

~~~sh
conda create --name atelier-cli python=3.14.6 pip
conda activate atelier-cli
python -m pip install -r requirements.txt
python -m pip check
python -m src.integration examples/three-piece.json --validate-only
python -m src.integration examples/input_invalid_missing_id.json --validate-only
python -m src.integration examples/input_invalid_type.json --validate-only
python -m src.integration examples/two-piece.json --mock
python -m pytest -p no:cacheprovider -q
~~~

- The first validation succeeds with 78 rows. Each invalid sample is deliberately rejected with exit code 1. One is missing the required design ID (`INPUT_MISSING_FIELD`). The other has the wrong type for the schema version (`INPUT_INVALID_TYPE`).
- The first mock delivery of the two-piece export succeeds with 66 rows. CLI mock delivery simulates approval. A second delivery of the same export reports `DUPLICATE`. The GUI and CLI share mock history in the same project folder. If you already delivered that sample in the GUI, read the duplicate result or use the other unused sample. Keep the registry intact.
- Test discovery is limited to `tests/`. Run the same pytest command in the GUI environment for the full suite. Streamlit tests skip in the CLI-only environment. On a restricted Windows shell, add `--basetemp .pytest_cache/local-tests` to give pytest a disposable work directory.

## Optional live integration

Live mode makes real requests and may incur API charges. Use one private Notion destination and synthetic data within the approved scope. Start in the environment you installed above.

### Controlled live verification

1. Use an OpenAI API account with billing enabled and access to `gpt-6-luna` with strict structured Responses output. Access depends on the account. The application stops if the configured model is unavailable. It never substitutes another model automatically.
2. Create a private Notion database with one data source. Give an internal connection read and insert content access to that database. Use the **data source ID** (the underlying table’s ID). The case-sensitive fields are **Name** (title), **Design ID** (text), **Content Hash** (text), and **Status** (select with **Awaiting tailor review**).
3. In the project folder, copy [the configuration template](.env.example) to a file named `.env` and fill it in privately using the names below. You can also use single-line process environment values, which take precedence when nonempty. Keep the file local and out of Git.

   ~~~dotenv
   OPENAI_API_KEY=<your OpenAI API key>
   OPENAI_MODEL=gpt-6-luna
   NOTION_TOKEN=<your internal connection token>
   NOTION_DATA_SOURCE_ID=<your private Notion data source ID>
   ~~~

4. Run `python -m src.integration --check-destination` for a read-only Notion check. It uses no source file or OpenAI key. Expect `mode=check-destination stage=preflight outcome=success`. Use a fresh synthetic export with its original, unused Design ID for a live delivery. The supplied synthetic samples are suitable for a new destination if neither has been delivered there. Use `python -m src.integration examples/three-piece.json --live` in an interactive terminal for the CLI. Type `SYNTHETIC` only after inspecting the full export and `DELIVER` only after reviewing the exact page and target. Other responses cancel.

### GUI live verification

Stop any running GUI process. In the GUI environment, set the server’s opt-in variable and launch the app. In **Windows PowerShell** use:

~~~powershell
$env:ATELIER_GUI_LIVE = '1'
python -m streamlit run src/gui.py
~~~

In **Git Bash, macOS or Linux Bash** use:

~~~bash
ATELIER_GUI_LIVE=1 python -m streamlit run src/gui.py
~~~

1. Open the local interface, select **Live**, and upload a fresh synthetic export. Inspect the full source and the destination, confirm the data is safe to send and select **Generate advisory summary**. The app checks Notion before requesting the summary.
2. Review the summary against the source and inspect the exact proposal. Approve separately and select **Deliver to Notion (live)** within 10 minutes. A refreshed session, changed upload or expired review needs a fresh review.
3. On success, open the validated receipt link privately. Compare the page, original rows and **Awaiting tailor review** status. Use the run ID under **Technical traceability** to find that run’s private record in `runtime/runs/`. Confirm `outcome=success` and `destination_outcome=confirmed`. Re-upload the identical export to see `DUPLICATE` before any provider request.
4. Stop the GUI with **Ctrl+C**. In the PowerShell terminal that set the opt-in, run `Remove-Item Env:ATELIER_GUI_LIVE` before starting mock-only mode again. The Bash form sets the opt-in for that command only.

Keep the registry and evidence intact. If delivery is uncertain or finalization fails after POST, stop and reconcile privately using Design ID and Content Hash. A pending record can still show that no write was attempted even if the request reached Notion. Never replay an uncertain write. After a definite rejection, only the CLI offers a deliberate `RETRY` flow for eligible failures after review, any required delay and confirmation that no page exists.

## Troubleshooting

| What you see | What to check |
|---|---|
| `python` or `conda` is not recognized | Open a Conda-enabled prompt, activate the environment and run `python --version`. If Conda is absent, install Miniconda or Anaconda first. |
| Missing requirements file, `No module named src` or missing package | Move to the folder containing `README.md` and `src/`. Activate the right environment, install its requirements file and rerun `python -m pip check`. |
| Shell rejects `$env:…` or `VAR=1 command` | Use the PowerShell or Bash form shown above for your terminal. |
| Terminal stays busy or the page does not open | A running server occupies that terminal. Use the local URL it prints. If the port is busy, stop the other server you started or add `--server.port 8502` and use that port. |
| Invalid JSON, missing fields or unsupported option values | Use an untouched sample or re-export from the supported Atelier catalog. Read the error code. Labels and option IDs must match the pinned catalog. |
| `DUPLICATE` or `REVISION_REQUIRES_REVIEW` | Use the existing page for an identical export. Compare a changed export with the existing page before proceeding. Keep the registry. |
| Missing credentials or Notion preflight fails | Check the local settings, connection access, data source ID and exact properties. Use the read-only destination check. |
| Approval expired, or an API request failed before delivery | Prepare a fresh review after resolving the reported cause. A confirmed rejection or uncertain write follows the reconciliation rules above. |
| `DESTINATION_UNCERTAIN` or local finalization failed after POST | Stop. Preserve the registry and evidence and reconcile privately before any further attempt. |

<details>
<summary>See the demonstrated invalid input and duplicate rejection</summary>

![GUI validation error INPUT_MISSING_FIELD for the supplied sample without a Design ID](evidence/screenshots/gui-invalid-input.png)

*The missing Design ID stops the export at input validation.*

![GUI showing that the charcoal three-piece export passed validation but was blocked with DUPLICATE](evidence/screenshots/gui-duplicate-rejection.png)

*The repeated export is valid. The registry blocks it before any provider request and directs the operator to the existing page.*

</details>

## Want to go deeper? Technical documentation

| Topic | Where to look |
|---|---|
| Architecture and engineering decisions | [System flow and trust boundaries](contracts.md#system-flow-and-trust-boundaries) shows which data crosses each boundary. [AGENTS.md](AGENTS.md) explains the approval, reservation and evidence rules. |
| Input and destination contracts | [Input contract](contracts.md#1-input-contract), [export format](contracts/HANDOVER.md), [pinned 84-field catalog](contracts/atelier-handover-catalog-339c382.json) and [Notion request and receipt contract](contracts.md#3-destination-contract--notion). Examples include [valid input](examples/three-piece.json), [missing ID](examples/input_invalid_missing_id.json), [invalid type](examples/input_invalid_type.json) and an [illustrative Notion request](examples/notion_request_illustrative.json). |
| AI prompt, projection and output validation | [Prompt](contracts/llm-prompt.txt), [LLM contract](contracts.md#2-llm-contract), [input validation and projection](src/input_validation.py), [OpenAI wrapper](src/llm_transform.py) and [output validation](src/output_validation.py). Only selected IDs and labels are sent, with neutral waistcoat button rows when closure is unselected. The validated result has just the advisory summary and selected source references. |
| CLI, GUI and dossier | [CLI entry point](src/integration.py), [Streamlit presentation](src/gui.py), [draft controller](src/gui_controller.py), [shared workflow](src/workflow.py) and [deterministic dossier builder](src/dossier.py). |
| Approvals, duplicate protection and failures | [Approval lifecycle](contracts.md#shared-workflow-and-approval-lifecycle), [registry](src/registry.py), [duplicate and error policy](contracts.md#duplicate-and-error-policy), [operator guidance](src/operator_messages.py) and [atomic evidence](src/evidence.py). |
| Privacy, tests and supporting evidence | [Safety rules](AGENTS.md#safety), [Git exclusions](.gitignore), [offline tests](tests/), [rejection and failure evidence](evidence/day4-reliability.md), [GUI mock checks](evidence/gui-phase3.md), [guarded live design](evidence/gui-phase4.md), [dossier limits and live evidence](evidence/dossier-refinement.md) and [project verification](evidence/submission-closeout.md). |

The OpenAI wrapper has a 600-token output cap, a 30-second SDK timeout and zero retries. It disables response storage and redirects. Recheck redirect behavior when upgrading the SDK because the pinned client copies share an underlying transport. Notion uses API version `2026-12-01`, a bounded transient preflight retry, 5/30-second connect/read timeouts and one POST attempt. The canonical content hash excludes the design ID and model summary. Mock and live have separate SQLite registries. A successful outcome requires validated receipt, registry finalization and final evidence persistence.

The supported scope is synthetic English men’s two- and three-piece lounge suits. The GUI is a localhost tool for one operator with an intact registry. Concurrent preparations can make separate OpenAI calls before SQLite grants one delivery reservation. Language, garment and multi-operator extensions would need separate requirements and validation.

Developed during the Ironhack AI Consulting & Integration Bootcamp.
