import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Event
from unittest.mock import Mock

import pytest

from src import evidence, provider_config, workflow
from src.gui_controller import DraftController, DraftError
from src.registry import RegistryError
from test_live_cli import EXAMPLES, TARGET, live, records, run


OWNER = "first tab"
OTHER = "second tab"


@pytest.fixture
def gui_live(live, tmp_path):
    now = [0.0]
    controller = DraftController(tmp_path / "runs", allow_live=True, clock=lambda: now[0])
    return controller, now, live


def upload(controller, name="three-piece", *, mode="live", previous=None, owner=OWNER, data=None):
    filename = f"{name}.json"
    return controller.upload(owner, previous, filename, data or (EXAMPLES / filename).read_bytes(), mode=mode)


def generate(controller, draft):
    return controller.generate(OWNER, draft.run_id, privacy=draft.inspection)


def approve(controller, proposal):
    return controller.deliver(OWNER, proposal.run_id, proposal.review, confirmed=True)


@pytest.mark.parametrize("name,code", [
    ("input_invalid_type", "INPUT_INVALID_TYPE"), ("three-piece", "CONFIG_MISSING"),
])
def test_invalid_or_unconfigured_upload_never_reaches_providers(gui_live, name, code):
    controller, _, (steps, _, _, config) = gui_live
    config["NOTION_TOKEN"] = ""
    result = upload(controller, name)
    assert result.code == code
    assert result.inspection is None
    if code.startswith("INPUT_"):
        provider_config.getenv.assert_not_called()
    assert steps == []


def test_privacy_attestation_is_exact_and_required(gui_live):
    controller, _, (steps, _, _, _) = gui_live
    first = upload(controller)
    assert first.inspection.binding.target == TARGET
    assert first.inspection.binding.input_digest == sha256((EXAMPLES / first.filename).read_bytes()).hexdigest()
    assert controller.view(OWNER) == first
    with pytest.raises(DraftError, match="PRIVACY_REQUIRED"):
        controller.generate(OWNER, first.run_id)
    second = upload(controller, "two-piece", previous=first.run_id)
    with pytest.raises(DraftError, match="PRIVACY_REQUIRED"):
        controller.generate(OWNER, second.run_id, privacy=first.inspection)
    assert steps == []
    provider_config.Session.assert_not_called()


@pytest.mark.parametrize("fault,calls,code", [
    ("preflight", ["preflight"], "DESTINATION_FAILED"),
    ("timeout", ["preflight", "transform"], "LLM_API_ERROR"),
    ("refusal", ["preflight", "transform"], "LLM_REFUSAL"),
    ("invalid", ["preflight", "transform"], "LLM_INVALID_RESPONSE"),
    ("malformed", ["preflight", "transform"], "LLM_INVALID_JSON"),
    ("missing_key", ["preflight"], "CONFIG_MISSING"),
])
def test_gui_live_generation_stops_and_closes_clients(gui_live, monkeypatch, fault, calls, code):
    controller, _, (steps, options, _, config) = gui_live
    if fault == "preflight":
        options["preflight"] = 403
    elif fault == "malformed":
        options["llm_text"] = "not valid JSON"
    elif fault == "missing_key":
        config["OPENAI_API_KEY"] = ""
    else:
        options["llm_failure"] = fault
    create_session = provider_config.Session.side_effect
    sessions = []
    def track():
        session = create_session()
        session.close = Mock(wraps=session.close)
        sessions.append(session)
        return session
    monkeypatch.setattr(provider_config, "Session", Mock(side_effect=track))
    proposal = generate(controller, upload(controller))
    assert proposal.code == code and proposal.review is None
    assert steps == calls
    assert not proposal.write_attempted
    sessions[0].close.assert_called_once()
    record, = records()
    assert record["error_code"] == code
    assert "synthetic socket diagnostic" not in repr(record)


@pytest.mark.parametrize("changed_at,expected_calls", [("generate", []), ("deliver", ["preflight", "transform"])])
def test_destination_change_invalidates_live_draft(gui_live, changed_at, expected_calls):
    controller, _, (steps, _, _, config) = gui_live
    draft = upload(controller)
    if changed_at == "deliver":
        draft = generate(controller, draft)
    config["NOTION_DATA_SOURCE_ID"] = "22345678-1234-4234-8234-123456789abc"
    failure = generate(controller, draft) if changed_at == "generate" else approve(controller, draft)
    assert failure.code == "APPROVAL_INVALID"
    assert steps == expected_calls


def test_live_expiry_is_recorded_on_discard(gui_live):
    controller, now, (steps, _, _, _) = gui_live
    proposal = generate(controller, upload(controller))
    now[0] = 600
    controller.clear(OWNER, proposal.run_id)
    record, = records()
    assert record["mode"] == "live" and record["outcome"] == "cancelled"
    assert not record["destination_write_attempted"]
    assert steps == ["preflight", "transform"]


def test_live_review_rejects_stale_owner_and_approval_at_deadline(gui_live):
    controller, now, (steps, _, _, _) = gui_live
    proposal = generate(controller, upload(controller))
    with pytest.raises(DraftError, match="APPROVAL_INVALID"):
        controller.deliver(OTHER, proposal.run_id, proposal.review, confirmed=True)
    now[0] = 600
    expired = approve(controller, proposal)
    assert expired.code == "REVIEW_EXPIRED"
    assert not expired.write_attempted
    assert steps == ["preflight", "transform"]


@pytest.mark.parametrize("discard", ["cancel", "expire", "deliver"])
def test_gui_closes_openai_after_review_and_notion_at_end(gui_live, monkeypatch, discard):
    controller, now, (steps, _, _, _) = gui_live
    notion_factory, sdk_factory = provider_config.Session.side_effect, provider_config.DefaultHttpxClient.side_effect
    clients = {}

    def tracked(factory, name, *args, **kwargs):
        client = clients[name] = factory(*args, **kwargs)
        client.close = Mock(wraps=client.close)
        return client

    monkeypatch.setattr(provider_config, "Session", lambda: tracked(notion_factory, "notion"))
    monkeypatch.setattr(provider_config, "DefaultHttpxClient", lambda **kwargs: tracked(sdk_factory, "openai", **kwargs))
    timer = Mock()
    monkeypatch.setattr(workflow, "Timer", timer)
    proposal = generate(controller, upload(controller))
    assert clients["openai"].is_closed
    clients["notion"].close.assert_not_called()
    if discard == "expire":
        now[0] = 600
        timer.call_args.args[1]()
        clients["notion"].close.assert_called_once()
    if discard == "deliver":
        assert approve(controller, proposal).outcome == "success"
    else:
        controller.clear(OWNER, proposal.run_id)
        saved, = records()
        assert saved["outcome"] == "cancelled"
    clients["notion"].close.assert_called_once()
    assert steps == ["preflight", "transform"] + (["post"] if discard == "deliver" else [])


@pytest.mark.parametrize("fault,code,replay", [
    ("evidence", "EVIDENCE_FAILED", None), ("reserve", "REGISTRY_FAILED", None),
    ("reject", "DESTINATION_FAILED", "DESTINATION_FAILED"),
    ("receipt", "DESTINATION_UNCERTAIN", "DESTINATION_UNCERTAIN"),
    ("retry_after", "DESTINATION_UNCERTAIN", "DESTINATION_UNCERTAIN"),
    ("post_timeout", "DESTINATION_UNCERTAIN", "DESTINATION_UNCERTAIN"),
    ("receipt_evidence", "EVIDENCE_FAILED", "DESTINATION_UNCERTAIN"),
    ("final_evidence", "EVIDENCE_FAILED", "DUPLICATE"),
    ("final_registry", "DESTINATION_UNCERTAIN", "DESTINATION_UNCERTAIN"),
])
def test_gui_live_delivery_failure_boundaries(gui_live, monkeypatch, fault, code, replay):
    controller, _, (steps, options, _, _) = gui_live
    proposal = generate(controller, upload(controller))
    write = evidence.os.replace
    writes_after_post = 0

    def replace(temporary, path):
        nonlocal writes_after_post
        if "post" in steps:
            writes_after_post += 1
            if (fault, writes_after_post) in (("receipt_evidence", 1), ("final_evidence", 2)):
                raise OSError("synthetic disk diagnostic")
        return write(temporary, path)

    with monkeypatch.context() as patch:
        if fault == "evidence":
            patch.setattr(workflow, "prepare_delivery", Mock(side_effect=evidence.EvidenceError(code)))
        elif fault == "reserve":
            patch.setattr(workflow.Registry, "reserve", Mock(side_effect=RegistryError(code)))
        elif fault == "reject":
            options["post"] = 403
        elif fault == "receipt":
            options["bad_receipt"] = True
        elif fault == "retry_after":
            options["post"] = 429
        elif fault == "post_timeout":
            options["post"] = "timeout"
        elif fault == "final_registry":
            patch.setattr(workflow.Registry, "succeed", Mock(side_effect=RegistryError("REGISTRY_FAILED")))
        else:
            patch.setattr(evidence.os, "replace", replace)
        outcome = approve(controller, proposal)
    assert outcome.code == code and outcome.outcome == "failed"
    assert outcome.page_url is None
    if replay:
        assert steps == ["preflight", "transform", "post"]
        assert outcome.write_attempted
        with pytest.raises(DraftError):
            approve(controller, proposal)
        restarted = DraftController(controller.runs, allow_live=True)
        assert upload(restarted, owner=OTHER).code == replay
        assert steps.count("post") == 1
    else:
        assert steps == ["preflight", "transform"]
        assert not outcome.write_attempted
    if fault in ("receipt_evidence", "final_evidence", "final_registry"):
        assert outcome.destination_outcome == "confirmed"
        assert "Design ID and Content Hash" in outcome.guidance


def test_cli_live_success_blocks_gui_and_requires_revision_review(gui_live):
    controller, _, (steps, _, reader, _) = gui_live
    reader.side_effect = ["SYNTHETIC", "DELIVER"]
    assert run() == 0
    duplicate = upload(controller)
    assert duplicate.code == "DUPLICATE" and "existing page" in duplicate.guidance
    source = json.loads((EXAMPLES / "three-piece.json").read_bytes())
    next(row for row in source["specifications"] if row["field_id"] == "use")["status"] = "suggested"
    revised = upload(controller, previous=duplicate.run_id, data=json.dumps(source).encode())
    assert revised.code == "REVISION_REQUIRES_REVIEW"
    assert steps == ["preflight", "transform", "post"]


def test_mock_does_not_block_live_and_gui_success_blocks_cli(gui_live, capsys):
    controller, _, (steps, _, reader, _) = gui_live
    mock = upload(controller, mode="mock")
    assert approve(controller, controller.generate(OWNER, mock.run_id)).outcome == "success"
    duplicate = upload(controller, mode="mock", previous=mock.run_id)
    assert duplicate.code == "DUPLICATE" and "local simulated" in duplicate.guidance
    proposal = generate(controller, upload(controller, previous=duplicate.run_id))
    complete = approve(controller, proposal)
    assert complete.mode == "live" and complete.outcome == "success"
    assert complete.status == "Awaiting tailor review"
    assert complete.page_url.startswith("https://")
    assert "synthetic-query" not in complete.page_url
    assert complete.model == "gpt-6-luna"
    assert complete.usage == {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    assert complete.elapsed_seconds >= 0
    assert (complete.source_bytes, complete.selected_bytes) == (11927, 1103)
    assert run() == 1 and "DUPLICATE" in capsys.readouterr().err
    assert steps == ["preflight", "transform", "post"]
    reader.assert_not_called()


def test_cli_and_gui_concurrent_delivery_claims_write_only_once(gui_live):
    controller, _, (steps, options, reader, _) = gui_live
    proposal = generate(controller, upload(controller))
    cli_review = Event()
    release = Event()
    finished = Event()

    def answer(prompt):
        if "SYNTHETIC" in prompt:
            return "SYNTHETIC"
        cli_review.set()
        assert release.wait(5)
        return "DELIVER"

    reader.side_effect = answer
    def await_other_outcome():
        assert finished.wait(5)
    options["before_post"] = await_other_outcome

    def cli():
        result = run()
        finished.set()
        return result

    def gui():
        assert release.wait(5)
        outcome = approve(controller, proposal)
        finished.set()
        return outcome

    with ThreadPoolExecutor(max_workers=2) as pool:
        cli_call, gui_call = pool.submit(cli), pool.submit(gui)
        try:
            assert cli_review.wait(5)
        finally:
            release.set()
        cli_code, gui_result = cli_call.result(timeout=10), gui_call.result(timeout=10)
    assert (gui_result.outcome == "success") != (cli_code == 0)
    assert steps.count("post") == 1 and steps.count("transform") == 2
    assert sorted(record["outcome"] for record in records()) == ["failed", "success"]


@pytest.mark.parametrize("value,enabled", [(None, False), ("true", False), ("1", True)])
def test_gui_live_opt_in_is_explicit(monkeypatch, value, enabled):
    lookup = Mock(return_value=value)
    monkeypatch.setattr(provider_config, "getenv", lookup)
    assert provider_config.gui_live_enabled() is enabled
    lookup.assert_called_once_with("ATELIER_GUI_LIVE")


def _app_test(controller, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit import config
    from streamlit.testing.v1 import AppTest
    from src import gui

    # The transport fixture empties the process environment during the test.
    monkeypatch.setattr(config, "get_config_files", lambda name: [str(EXAMPLES.parent / ".streamlit" / name)])
    monkeypatch.setattr(gui, "_controller", lambda: controller)
    app = AppTest.from_string("from src.gui import main\nmain()").run()
    assert not app.exception
    return app


def _button(app, label):
    return next(widget for widget in app.button if widget.label == label)


def _app_upload(app):
    source = EXAMPLES / "three-piece.json"
    app.radio[0].set_value("Live").run()
    app.file_uploader[0].set_value((source.name, source.read_bytes(), "application/json")).run()
    assert not app.exception
    return _button(app, "Generate advisory summary")


def test_live_app_requires_privacy_and_displays_confirmed_metrics(gui_live, monkeypatch):
    controller, _, (steps, _, _, _) = gui_live
    app = _app_test(controller, monkeypatch)
    assert app.radio[0].value == "Offline mock"
    assert _app_upload(app).disabled
    source_preview, = [expander for expander in app.expander if expander.label == "Inspect full source JSON"]
    assert source_preview.proto.expanded
    app.checkbox[0].check().run()
    assert steps == []
    _button(app, "Generate advisory summary").click().run()
    assert steps == ["preflight", "transform"]
    assert any("AI-generated" in item.value for item in app.markdown)
    assert _button(app, "Deliver to Notion (live)").disabled
    app.checkbox[0].check().run()
    assert steps == ["preflight", "transform"]
    _button(app, "Deliver to Notion (live)").click().run()
    assert not app.exception
    assert steps == ["preflight", "transform", "post"]
    assert "Live delivery complete" in app.success[0].value
    link, = app.get("link_button")
    confirmed, = records()
    assert link.proto.url == confirmed["receipt"]["url"]
    metrics = [item.value for item in app.text]
    assert {"Input tokens: 10", "Output tokens: 5", "Total tokens: 15", "Model: gpt-6-luna"} <= set(metrics)
    assert any(value.startswith("OpenAI request latency: ") for value in metrics)
    assert [metric.value for metric in app.metric] == ["78/78", "90.75%"]


def test_overlapping_gui_session_cannot_continue_live_review(gui_live, monkeypatch):
    controller, _, (steps, _, _, _) = gui_live
    app = _app_test(controller, monkeypatch)
    _app_upload(app)
    app.checkbox[0].check().run()
    _button(app, "Generate advisory summary").click().run()
    browser_restart = _app_test(controller, monkeypatch)
    assert [button.label for button in browser_restart.button] == ["Start fresh in this tab"]
    _button(browser_restart, "Start fresh in this tab").click().run()
    app.run()
    assert not app.get("link_button")
    assert not any(button.label.startswith("Deliver") for button in app.button)
    assert steps == ["preflight", "transform"]
    assert [record["outcome"] for record in records()] == ["cancelled"]
