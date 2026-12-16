import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from src.gui_controller import DraftController

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def app(tmp_path, monkeypatch):
    from src import gui

    controller = DraftController(tmp_path / "runs")
    monkeypatch.setattr(gui, "_controller", lambda: controller)
    test = AppTest.from_string("from src.gui import main\nmain()").run()
    assert not test.exception
    return test


def upload(app, name):
    filename = f"{name}.json"
    app.file_uploader[0].set_value((filename, (EXAMPLES / filename).read_bytes(), "application/json")).run()
    assert not app.exception


def button(app, label):
    return next(widget for widget in app.button if widget.label == label)


@pytest.mark.parametrize("name,rows", [("three-piece", "78"), ("two-piece", "66")])
def test_app_runs_all_mock_stages(app, name, rows):
    upload(app, name)
    assert app.metric[0].value == rows
    button(app, "Generate advisory summary").click().run()
    assert not app.exception
    assert "Full proposed Notion dossier" in [item.label for item in app.expander]
    assert button(app, "Deliver to Notion (mock)").disabled
    app.checkbox[0].check().run()
    button(app, "Deliver to Notion (mock)").click().run()
    assert not app.exception
    assert "mock receipt validated" in app.success[0].value
    assert app.metric[0].value == f"{rows}/{rows}"
    assert not app.get("link_button")
    button(app, "Start new handover").click().run()
    upload(app, name)
    assert "DUPLICATE" in app.error[0].value


def test_replacing_upload_and_changing_mode_clears_review(app):
    upload(app, "input_invalid_missing_id")
    assert "INPUT_MISSING_FIELD" in app.error[0].value
    upload(app, "two-piece")
    button(app, "Generate advisory summary").click().run()
    app.checkbox[0].check().run()
    app.radio[0].set_value("Live · unavailable").run()
    assert not app.exception
    assert app.file_uploader[0].disabled
    assert app.checkbox[0].disabled
    assert not app.button
    app.radio[0].set_value("Offline mock").run()
    assert app.file_uploader[0].value is None
    assert not app.button


def test_cancel_review_records_cancelled_attempt(app, tmp_path):
    upload(app, "three-piece")
    button(app, "Generate advisory summary").click().run()
    button(app, "Cancel and return to upload").click().run()
    assert not app.exception
    assert app.file_uploader[0].value is None
    record, = (tmp_path / "runs").glob("*.json")
    assert json.loads(record.read_bytes())["outcome"] == "cancelled"


def test_removing_an_upload_leaves_the_picker_ready_for_its_replacement(app):
    upload(app, "input_invalid_type")
    key = app.file_uploader[0].key
    app.file_uploader[0].set_value(None).run()
    assert app.file_uploader[0].key == key
    upload(app, "three-piece")
    assert app.metric[0].value == "78"


def test_consultation_overview_uses_only_selected_options(app):
    source = json.loads((EXAMPLES / "two-piece.json").read_bytes())
    colour = next(row for row in source["specifications"] if row["field_id"] == "color")
    colour["status"] = "suggested"
    app.file_uploader[0].set_value(("consultation.json", json.dumps(source).encode(), "application/json")).run()

    overview = next(item.proto.body for item in app.get("html") if 'class="atelier-facts"' in item.proto.body)
    assert "Lounge suit" in overview and "Two pieces" in overview
    assert "Charcoal" not in overview and "Occasion or purpose" not in overview
    assert "256 KiB" in app.file_uploader[0].label
    assert any("1 MB" in item.value and "transport limit" in item.value for item in app.caption)
    assert [metric.label for metric in app.metric] == [
        "Total specifications", "Selected preferences", "Suggested defaults", "Delegated decisions",
    ]


def test_readable_review_shows_all_rows_and_delivers_the_displayed_payload(app, tmp_path):
    upload(app, "three-piece")
    button(app, "Generate advisory summary").click().run()
    decision_sections = [item for item in app.markdown if "### " in item.value]
    assert [sum(line.startswith("| **") for line in item.value.splitlines())
            for item in decision_sections] == [12, 65, 1]
    assert all(not item.proto.allow_html for item in decision_sections)
    expanders = {item.label: item for item in app.expander}
    assert "Suggested defaults — not approved by customer (65)" in expanders
    assert "Delegated decisions — tailor to decide (1)" in expanders
    assert not expanders["Full proposed Notion dossier"].proto.expanded
    assert not expanders["Technical traceability"].proto.expanded
    code = [item.proto for item in app.get("code")]
    exact_markdown = next(item.code_text for item in code if "## AI-generated advisory summary" in item.code_text)
    trace, = [item for item in code if item.code_text.startswith("Run ID:")]
    assert trace.wrap_lines and "Content hash:" in trace.code_text

    app.run()
    assert not list((tmp_path / "runs").glob("*.json"))
    assert button(app, "Deliver to Notion (mock)").disabled
    app.checkbox[0].check().run()
    button(app, "Deliver to Notion (mock)").click().run()
    record, = (tmp_path / "runs").glob("*.json")
    saved = json.loads(record.read_bytes())
    assert saved["payload"]["markdown"] == exact_markdown
    assert app.metric[0].value == "78/78"
    assert app.metric[1].value == "90.75%"
    assert any("Original JSON" in item.proto.body and "Projected JSON" in item.proto.body for item in app.get("html"))
    assert any("No real Notion page was created" in item.value for item in app.caption)


def test_readable_table_escapes_markup():
    test = AppTest.from_string("""
import streamlit as st
from src.dossier import _table
st.markdown(_table([("<b>Jacket length</b>", "Short & fitted")], "Specification", "Option"))
""").run()
    assert not test.exception
    table, = test.markdown
    assert r"\<b\>Jacket length\</b\>" in table.value
    assert r"Short \& fitted" in table.value
    assert "<b>Jacket length</b>" not in table.value
    assert not table.proto.allow_html


def test_uncertain_result_keeps_reconciliation_and_run_id(app, monkeypatch):
    from src.notion_client import DestinationError, NotionClient

    def uncertain(*args, **kwargs):
        raise DestinationError("DESTINATION_UNCERTAIN", "synthetic diagnostic")

    monkeypatch.setattr(NotionClient, "create_page", uncertain)
    upload(app, "three-piece")
    button(app, "Generate advisory summary").click().run()
    app.checkbox[0].check().run()
    button(app, "Deliver to Notion (mock)").click().run()

    assert not app.success
    assert "DESTINATION_UNCERTAIN" in app.error[0].value
    assert any("Design ID and Content Hash" in item.value for item in app.caption)
    assert app.metric[0].label == "Specifications in export"
    assert app.metric[0].value == "78"
    assert sum("Run ID:" in item.proto.code_text for item in app.get("code")) == 1
