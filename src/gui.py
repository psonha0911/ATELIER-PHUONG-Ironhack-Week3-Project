"""Local Streamlit presentation for the offline tailor handover."""

import json
from html import escape
from uuid import uuid4

import streamlit as st

from src import provider_config
from src.gui_controller import DraftController, DraftError, DraftView
from src.input_validation import MAX_BYTES
from src.operator_messages import operator_guidance
from src.workflow import REVIEW_SECONDS

STEPS = (("upload", "Inspect export"), ("review", "Review proposal"), ("result", "Delivery record"))
MODES = {"Offline mock": "mock", "Live": "live", "Live · unavailable": "live"}
PRIVACY_ATTESTATION = "I inspected the entire export and confirm it is synthetic and safe to share with OpenAI and Notion."
CONSULTATION_FIELDS = (
    ("type", "Garment"), ("pieces", "Configuration"), ("cut", "Tailoring"),
    ("color", "Selected colour"), ("use", "Occasion or purpose"),
)
REVIEW_FIELDS = CONSULTATION_FIELDS + (
    ("cloth", "Cloth"), ("pattern", "Pattern"), ("breast", "Jacket closure"), ("lapel", "Lapel"),
)

STYLE = """
<style>
:root { --atelier-gold: #e3c88e; --atelier-muted: #cad0da; --atelier-border: #344153; }
[data-testid="stMainBlockContainer"] { max-width: 70rem; padding: 4.55rem 2.5rem 3rem; }
[data-testid="stHeader"] { background: #0b1321; }
.atelier-brand { color: var(--atelier-gold); letter-spacing: .22em; font-size: .79rem; font-weight: 650; }
.atelier-title { font-family: "Palatino Linotype", Palatino, Georgia, serif; font-size: clamp(2.4rem, 5vw, 3.9rem);
  line-height: 1.07; letter-spacing: -.025em; margin: .4rem 0 .3rem; color: #f4ecde; font-weight: 400; }
.atelier-intro { color: var(--atelier-muted); margin: 0 0 .55rem; font-size: .97rem; }
.atelier-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .75rem; margin: .35rem 0 .65rem; }
.atelier-step { border-top: 1px solid var(--atelier-border); padding: .6rem 0 0; color: var(--atelier-muted); font-size: .86rem; }
.atelier-step span { display: inline-block; min-width: 1.5rem; font-variant-numeric: tabular-nums; }
.atelier-step.is-complete { border-color: #758b83; color: #d3ded7; }
.atelier-step[aria-current="step"] { border-color: var(--atelier-gold); color: var(--atelier-gold); font-weight: 650; }
[data-testid="stFileUploaderDropzone"] {
  border: 1px dashed #9e895f; border-radius: .6rem; padding: 1.25rem; min-height: 6rem;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--atelier-gold); }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--atelier-muted); }
[data-testid="stBaseButton-primary"]:not(:disabled) {
  background-color: var(--atelier-gold); color: #211a12; border: 1px solid var(--atelier-gold);
}
[data-testid="stBaseButton-primary"]:not(:disabled):hover { background-color: #f0d8a4; }
[data-testid="stBaseButton-primary"]:not(:disabled) p { color: inherit; font-weight: 650; }
[data-testid="stMetricLabel"] { color: var(--atelier-muted); }
[data-testid="stMetricValue"] { font-family: Georgia, serif; }
[data-testid="stHeading"] h2, [data-testid="stHeading"] h3 { font-family: "Palatino Linotype", Palatino, Georgia, serif; }
.atelier-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 8.5rem), 1fr));
  gap: .75rem 1rem; margin: 0; padding: 0; }
.atelier-facts > div { min-width: 0; border-top: 1px solid var(--atelier-border); padding-top: .5rem; }
.atelier-facts dt { color: var(--atelier-muted); font-size: .81rem; }
.atelier-facts dd { margin: .15rem 0 0; overflow-wrap: anywhere; }
.atelier-table-scroll { max-height: 21rem; overflow: auto; scrollbar-color: #7d8ca1 #141f30;
  border: 1px solid var(--atelier-border); border-radius: .45rem; }
.atelier-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: .88rem; table-layout: fixed; }
.atelier-table th, .atelier-table td { padding: .55rem .65rem; text-align: left; vertical-align: top;
  overflow-wrap: anywhere; border-bottom: 1px solid var(--atelier-border); }
.atelier-table th { position: sticky; top: 0; background: #1b2a3e; color: #f4ecde; }
.atelier-table th:first-child { width: 22%; }
.atelier-table th:last-child { width: 32%; }
.atelier-table td:first-child { color: var(--atelier-muted); }
.atelier-table tr:nth-child(even) td { background: #152034; }
.atelier-table tbody tr:last-child td { border-bottom: 0; }
.atelier-size-row { margin: .65rem 0; }
.atelier-size-label { display: flex; justify-content: space-between; flex-wrap: wrap; gap: .25rem .7rem;
  color: var(--atelier-muted); font-size: .88rem; }
.atelier-size-label strong { color: #f4ecde; font-variant-numeric: tabular-nums; }
.atelier-size-track { height: .43rem; margin-top: .3rem; border-radius: .2rem; background: #263345; }
.atelier-size-track span { display: block; height: 100%; border-radius: inherit; background: #7d8ca1; }
.atelier-size-row:last-child .atelier-size-track span { background: var(--atelier-gold); }
.st-key-technical-trace pre, .st-key-technical-trace code { overflow-wrap: anywhere; word-break: break-word; }
@media (max-width: 620px) {
  [data-testid="stMainBlockContainer"] { padding: 4.1rem 1rem 2.5rem; }
  .atelier-steps { gap: .45rem; }
  .atelier-step { font-size: .77rem; }
  .atelier-step span { min-width: 1.15rem; }
  .atelier-table th, .atelier-table td { padding: .42rem .38rem; }
}
</style>
"""


@st.cache_resource
def _controller() -> DraftController:
    return DraftController(allow_live=provider_config.gui_live_enabled())


def _owner() -> str:
    if "owner" not in st.session_state:
        st.session_state.owner = uuid4().hex
        st.session_state.upload_epoch = 0
    return st.session_state.owner


def _remember_error(error: DraftError) -> None:
    st.session_state.action_error = str(error)


def _show_action_error() -> None:
    code = st.session_state.pop("action_error", None)
    if code == "LIVE_DISABLED":
        st.warning("Live execution is unavailable. Select Offline mock to continue.")
    elif code == "PRIVACY_REQUIRED":
        st.warning("Inspect the current export and confirm it is synthetic before requesting a live summary.")
    elif code == "EVIDENCE_FAILED":
        st.error("Local evidence could not be saved. Check workspace write access before starting again.")
    elif code:
        st.warning("This action expired or belongs to a different draft. Review the current stage before continuing.")


def _reset(controller: DraftController, owner: str, run_id: str | None, *, takeover: bool = False) -> None:
    try:
        controller.clear(owner, run_id, takeover=takeover)
    except DraftError as exc:
        _remember_error(exc)
    else:
        st.session_state.upload_epoch += 1


def _switch_mode(controller: DraftController, owner: str, run_id: str | None) -> None:
    try:
        controller.set_mode(owner, run_id, MODES[st.session_state.mode_choice])
    except DraftError as exc:
        _remember_error(exc)
    else:
        st.session_state.upload_epoch += 1


def _file_changed(controller: DraftController, owner: str, widget_key: str) -> None:
    if widget_key != f"upload-{st.session_state.upload_epoch}":
        return
    view = controller.view(owner)
    if view and view.stage != "upload":
        return
    previous = view.run_id if view else None
    file = st.session_state.get(widget_key)
    try:
        if file is None:
            # A replacement can emit removal and addition on the same uploader.
            controller.clear(owner, previous)
            return
        file.seek(0)
        data = file.read(MAX_BYTES + 1)
        controller.upload(owner, previous, file.name, data, size=file.size, mode=MODES[st.session_state.mode_choice])
    except DraftError as exc:
        _remember_error(exc)


def _header(stage: str, *, has_review: bool) -> None:
    st.html(STYLE + """
    <header>
      <div class="atelier-brand">ATELIER PHUONG</div>
      <h1 class="atelier-title">Tailor handover</h1>
      <p class="atelier-intro">The Anatomy of Elegance</p>
    </header>
    """)
    position = next(i for i, (key, _) in enumerate(STEPS) if key == stage)
    steps = []
    for index, (key, label) in enumerate(STEPS):
        complete = index < position and (key != "review" or has_review)
        css_class = "atelier-step is-complete" if complete else "atelier-step"
        marker = "✓" if complete else f"{index + 1:02d}"
        attributes = ' aria-current="step"' if key == stage else ""
        if complete:
            attributes = f' aria-label="{label}, completed"'
        steps.append(f'<div class="{css_class}"{attributes}><span aria-hidden="true">{marker}</span>{label}</div>')
    st.html('<nav class="atelier-steps" aria-label="Handover stages">' + "".join(steps) + "</nav>")


def _source(view: DraftView) -> dict:
    assert view.inspection is not None
    return json.loads(view.inspection.source_json)


def _show_issue(view: DraftView) -> None:
    if view.code is None:
        return
    labels = {
        "DUPLICATE": "Already delivered for this design",
        "REVISION_REQUIRES_REVIEW": "A revision needs manual review",
        "INPUT_TOO_LARGE": "Export exceeds 256 KiB",
        "DESTINATION_UNCERTAIN": "Delivery outcome is unresolved",
        "REVIEW_EXPIRED": "The review expired",
        "EVIDENCE_FAILED": "Local evidence could not be saved",
        "REGISTRY_FAILED": "Local registry could not be updated",
        "DESTINATION_FAILED": "Notion request rejected" if view.mode == "live" else "Mock destination rejected the request",
        "CONFIG_MISSING": "Required live configuration is missing",
        "CONFIG_INVALID": "Live configuration failed validation",
        "INVALID_PAYLOAD": "The proposed dossier failed validation",
        "APPROVAL_INVALID": "The proposal needs a fresh review",
    }
    fallback = "Export failed validation" if view.code.startswith("INPUT_") else "Handover could not continue"
    st.error(f"{labels.get(view.code, fallback)} · {view.code}")
    if view.guidance:
        st.caption(view.guidance)
    if view.retry_after is not None and view.retry_after > 0:
        st.caption(f"Retry-After: {view.retry_after} seconds.")


def _counts(source: dict) -> None:
    rows = source["specifications"]
    counts = [("Total specifications", len(rows))]
    counts += [(label, sum(row["status"] == status for row in rows)) for status, label in (
        ("selected", "Selected preferences"), ("suggested", "Suggested defaults"), ("delegated", "Delegated decisions"),
    )]
    for col, (name, value) in zip(st.columns(4), counts):
        col.metric(name, value)


def _selected_facts(source: dict, fields: tuple[tuple[str, str], ...] = CONSULTATION_FIELDS) -> None:
    selected = {row["field_id"]: " · ".join(row["option_labels"])
                for row in source["specifications"] if row["status"] == "selected"}
    items = [f"<div><dt>{escape(label)}</dt><dd>{escape(selected[key])}</dd></div>"
             for key, label in fields if key in selected]
    st.html('<dl class="atelier-facts">' + "".join(items) + "</dl>")


def _upload(controller: DraftController, owner: str, view: DraftView | None, mode: str) -> None:
    source = _source(view) if view and view.inspection else None
    live = mode == "live"
    left, right = st.columns([1.7, 1], gap="large")
    with left:
        st.subheader("Inspect an Atelier export")
        key = f"upload-{st.session_state.upload_epoch}"
        st.file_uploader(
            "Drop a JSON export here or browse · 256 KiB maximum", type=["json"], key=key, max_upload_size=1,
            disabled=live and not controller.allow_live, on_change=_file_changed, args=(controller, owner, key),
        )
        st.caption("The upload widget has a 1 MB transport limit. Atelier accepts exports up to 256 KiB.")
        if view:
            st.text(f"{view.filename}  ·  {view.upload_size:,} bytes")
            if source or view.code in (
                "DUPLICATE", "REVISION_REQUIRES_REVIEW", "DESTINATION_UNCERTAIN",
                "DESTINATION_FAILED", "REGISTRY_FAILED",
            ):
                st.badge("Export validated", color="green")
            if source and not view.code:
                st.badge("Duplicate and revision check passed", color="blue")
            _show_issue(view)
    with right, st.container(border=True):
        if live and not controller.allow_live:
            st.subheader("Live delivery is unavailable")
            st.caption("When live mode is enabled, inspect the entire export before sharing it with OpenAI and Notion.")
            st.checkbox("I confirm this export contains only synthetic data.", disabled=True)
        elif source is None and live:
            st.subheader("Live handover")
            st.caption("After validation, inspect the entire export before authorizing a request to either provider.")
        elif source is None:
            st.subheader("Offline rehearsal")
            st.markdown("Review a simulated Notion dossier using one synthetic Atelier Phuong export.")
        else:
            st.subheader("Consultation overview")
            _selected_facts(source)
    if not view or source is None or view.code:
        return
    assert view.inspection is not None
    _counts(source)
    if live:
        st.caption("Configured private Notion data source")
        st.text(view.inspection.binding.target)
        _source_preview(source, expanded=True)
    attested = st.checkbox(PRIVACY_ATTESTATION, key=f"privacy-{view.run_id}") if live else False
    if st.button("Generate advisory summary", type="primary", key=f"generate-{view.run_id}",
                 disabled=live and not attested):
        spinner = "Checking the destination and generating the advisory summary…" if live else (
            "Preparing the simulated advisory summary…"
        )
        with st.spinner(spinner):
            try:
                controller.generate(owner, view.run_id, privacy=view.inspection if attested else None)
            except DraftError as exc:
                _remember_error(exc)
        st.rerun()
    if not live:
        _source_preview(source)


def _source_preview(source: dict, *, expanded: bool = False) -> None:
    with st.expander("Inspect full source JSON", expanded=expanded):
        st.code(json.dumps(source, indent=2, ensure_ascii=False), language="json", wrap_lines=True)


def _specification_table(rows: list[dict]) -> None:
    body = []
    for row in rows:
        options = " · ".join(row["option_labels"]) or "Tailor to decide"
        body.append(f"<tr><td>{escape(row['section'])}</td><td>{escape(row['field_label'])}</td>"
                    f"<td>{escape(options)}</td></tr>")
    st.html(
        '<div class="atelier-table-scroll" tabindex="0" role="region" aria-label="Specification rows">'
        '<table class="atelier-table"><thead><tr><th scope="col">Section</th>'
        '<th scope="col">Specification</th><th scope="col">Options</th></tr></thead>'
        "<tbody>" + "".join(body) + "</tbody></table></div>"
    )


def _specification_groups(source: dict) -> None:
    labels = (
        ("selected", "All selected customer preferences"),
        ("suggested", "Suggested defaults — not approved by customer"),
        ("delegated", "Delegated decisions — tailor to decide"),
    )
    for status, label in labels:
        rows = [row for row in source["specifications"] if row["status"] == status]
        with st.expander(f"{label} ({len(rows)})"):
            if not rows:
                st.caption("No specifications in this group.")
                continue
            st.caption(f"All {len(rows)} rows are available below. Scroll the table to see any rows below the fold.")
            _specification_table(rows)


def _traceability(view: DraftView, source: dict) -> None:
    with st.expander("Technical traceability"):
        details = [
            f"Run ID: {view.run_id}", f"Design ID: {source['design_id']}", f"Schema: {source['schema_version']}",
            f"Catalog revision: {source['rules_revision']}",
        ]
        if view.review:
            payload = view.review.payload
            digest = payload["properties"]["Content Hash"]["rich_text"][0]["text"]["content"]
            destination = "Notion data source" if view.mode == "live" else "Mock destination"
            details.extend([f"Content hash: {digest}", f"{destination}: {view.review.binding.target}"])
        if view.inspection:
            details.append(f"Upload SHA-256: {view.inspection.binding.input_digest}")
        with st.container(key="technical-trace"):
            st.code("\n".join(details), language=None, wrap_lines=True)


@st.fragment(run_every="5s")
def _review_clock(controller: DraftController, owner: str, run_id: str) -> None:
    view = controller.view(owner)
    if view is None or view.run_id != run_id or view.review_seconds <= 0:
        st.rerun()
    minutes, seconds = divmod(view.review_seconds, 60)
    st.caption(f"Review expires in {minutes}:{seconds:02d}")


def _review(controller: DraftController, owner: str, view: DraftView) -> None:
    assert view.review is not None
    source = _source(view)
    live = view.mode == "live"
    left, right = st.columns([1.8, 1], gap="large")
    with left:
        st.subheader("Review the proposed dossier")
        with st.container(border=True):
            st.markdown("**Advisory summary · AI-generated**" if live else "**Advisory summary · simulated**")
            st.text(view.review.result["summary"])
            st.caption("The specifications below come directly from the export." if live else
                       "In live mode, only the advisory summary is AI-generated. The specifications below come from the export.")
        st.markdown("**Selected preferences at a glance**")
        _selected_facts(source, REVIEW_FIELDS)
        st.caption(f"All {len(source['specifications'])} original specifications are available in the sections below.")
        _specification_groups(source)
        with st.expander("Full proposed Notion dossier"):
            st.caption("Technical view · exact Markdown prepared for delivery")
            st.code(view.review.payload["markdown"], language=None, wrap_lines=True, height=320)
        _traceability(view, source)
    with right, st.container(border=True):
        st.subheader("Approve live delivery" if live else "Approve mock delivery")
        st.markdown("Approve this exact dossier for delivery to the configured private Notion data source." if live else
                    "Approve this exact dossier for a simulated delivery.")
        if live:
            st.text(view.review.binding.target)
        st.caption("Suggested defaults remain unapproved by the customer.")
        if view.review_seconds:
            _review_clock(controller, owner, view.run_id)
        else:
            st.warning(f"The {REVIEW_SECONDS // 60}-minute review expired. Upload again for a fresh proposal.")
        approved = st.checkbox(
            "I reviewed the exact proposal and all original specifications.", disabled=not view.review_seconds,
            key=f"approve-{view.run_id}",
        )
        if st.button("Deliver to Notion (live)" if live else "Deliver to Notion (mock)",
                     type="primary", width="stretch",
                     disabled=not approved or not view.review_seconds, key=f"deliver-{view.run_id}"):
            with st.spinner("Delivering the approved dossier…" if live else "Recording simulated delivery…"):
                try:
                    controller.deliver(owner, view.run_id, view.review, confirmed=approved)
                except DraftError as exc:
                    _remember_error(exc)
            st.rerun()
        if st.button("Cancel and return to upload", key=f"cancel-{view.run_id}"):
            _reset(controller, owner, view.run_id)
            st.rerun()


def _size_comparison(original: int, projected: int) -> None:
    largest = max(original, projected)
    bars = []
    for label, amount in (("Original JSON", original), ("Projected JSON", projected)):
        width = 100 * amount / largest
        bars.append(
            f'<div class="atelier-size-row"><div class="atelier-size-label"><span>{label}</span>'
            f'<strong>{amount:,} bytes</strong></div><div class="atelier-size-track" aria-hidden="true">'
            f'<span style="width:{width:.2f}%"></span></div></div>'
        )
    st.html("".join(bars))


def _result(controller: DraftController, owner: str, view: DraftView) -> None:
    source = _source(view)
    complete = view.outcome == "success"
    live = view.mode == "live"
    st.subheader("Handover complete" if complete else "Delivery record")
    if complete:
        st.success("Live delivery complete · Notion receipt validated" if live else
                   "Simulated delivery complete · mock receipt validated")
        if not live:
            st.caption("Offline simulation. No real Notion page was created.")
    else:
        if view.destination_outcome == "confirmed":
            destination = "Notion" if live else "The simulated destination"
            st.warning(f"{destination} confirmed delivery. Local finalization is incomplete.")
        _show_issue(view)
    counts, delivery = st.columns([1.2, 1], gap="large")
    with counts, st.container(border=True):
        count = len(source["specifications"])
        if complete:
            st.metric("Preserved specifications", f"{count}/{count}")
        else:
            st.metric("Specifications in export", count)
        if view.source_bytes and view.selected_bytes is not None:
            reduction = 100 * (1 - view.selected_bytes / view.source_bytes)
            st.metric("Compact JSON byte reduction", f"{reduction:.2f}%")
            _size_comparison(view.source_bytes, view.selected_bytes)
    with delivery, st.container(border=True):
        st.markdown("**Consultation overview**")
        _selected_facts(source)
        if view.status and view.destination_outcome == "confirmed":
            status = view.status if live else f"{view.status} (simulated)"
            st.markdown(f"**{escape(status)}**")
            if view.page_url:
                st.link_button("Open validated Notion dossier", view.page_url)
        elif view.destination_outcome == "confirmed":
            st.caption("Notion confirmed delivery" if live else "Mock destination confirmed")
        elif view.write_attempted:
            st.caption("Notion request attempted · review the outcome above" if live else
                       "Simulated request attempted · review the outcome above")
        else:
            st.caption("No Notion delivery attempted" if live else "No mock delivery attempted")
        if st.button("Start new handover", type="primary", width="stretch", key=f"restart-{view.run_id}"):
            _reset(controller, owner, view.run_id)
            st.rerun()
    with st.expander("Provider metrics"):
        if live:
            st.text(f"Model: {view.model or 'unavailable'}")
            for name in ("input", "output", "total"):
                value = (view.usage or {}).get(f"{name}_tokens")
                st.text(f"{name.title()} tokens: {value if value is not None else 'unavailable'}")
            latency = f"{view.elapsed_seconds:.2f} s" if view.elapsed_seconds is not None else "unavailable"
            st.text(f"OpenAI request latency: {latency}")
        else:
            st.caption("Provider model, tokens and latency are unavailable in mock mode.")
    _traceability(view, source)


def main(controller: DraftController | None = None) -> None:
    st.set_page_config(page_title="Tailor handover · ATELIER PHUONG", page_icon="✦", layout="wide")
    if not (st.get_option("server.address") in ("localhost", "127.0.0.1")
            and st.get_option("server.enableCORS") and st.get_option("server.enableXsrfProtection")):
        st.error("Launch from the repository root using its localhost configuration.")
        st.stop()
    controller = controller if controller is not None else _controller()
    owner = _owner()
    view = controller.view(owner)
    _header(view.stage if view else "upload", has_review=bool(view and view.review))
    _show_action_error()
    foreign = controller.foreign_draft(owner)
    if foreign is not None:
        st.info("A draft belongs to another tab or an earlier browser session.")
        if st.button("Start fresh in this tab", type="primary", key=f"takeover-{foreign}"):
            _reset(controller, owner, foreign, takeover=True)
            st.rerun()
        return
    mode = st.radio(
        "Execution mode", ["Offline mock", "Live" if controller.allow_live else "Live · unavailable"],
        horizontal=True, key="mode_choice",
        on_change=_switch_mode, args=(controller, owner, view.run_id if view else None),
    )
    if view and view.stage == "review":
        _review(controller, owner, view)
    elif view and view.stage == "result":
        _result(controller, owner, view)
    else:
        _upload(controller, owner, view, MODES[mode])


if __name__ == "__main__":
    main()
