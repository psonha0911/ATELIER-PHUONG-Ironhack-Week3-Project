import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from src import integration, workflow
from src.evidence import new_run
from src.input_validation import MAX_BYTES, InputError, load_handover, load_handover_bytes
from src.output_validation import MOCK_TARGET, content_hash
from src.registry import Registry, RegistryError
from src.workflow import Workflow, WorkflowError, mock_providers

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TARGET = "12345678-1234-4234-8234-123456789abc"
FILES = [("three-piece", 78), ("two-piece", 66)]


@pytest.mark.parametrize("name,rows", FILES)
def test_upload_matches_path(name, rows):
    path = EXAMPLES / f"{name}.json"
    uploaded = load_handover_bytes(path.read_bytes())
    original = load_handover(path)
    assert uploaded.model_dump() == original.model_dump()
    assert uploaded.neutral_button_rows == original.neutral_button_rows
    assert len(uploaded.specifications) == rows


@pytest.mark.parametrize("data,code", [
    (b"\xff" * (MAX_BYTES + 1), "INPUT_TOO_LARGE"),
    (b"\xff" * MAX_BYTES, "INPUT_INVALID_JSON"),
    (b'{"key": 1, "key": 2}', "INPUT_INVALID_JSON"),
])
def test_bytes_and_path_reject_with_same_code(tmp_path, data, code):
    path = tmp_path / "input.json"
    path.write_bytes(data)
    for load in (lambda: load_handover_bytes(data), lambda: load_handover(path)):
        with pytest.raises(InputError) as caught:
            load()
        assert caught.value.code == code


def test_accepts_valid_export_at_exact_byte_limit():
    data = (EXAMPLES / "two-piece.json").read_bytes()
    assert len(load_handover_bytes(data.ljust(MAX_BYTES)).specifications) == 66


@pytest.fixture
def make_workflow(tmp_path):
    def make(mode="live", now=lambda: 0):
        run = new_run(mode)
        target = TARGET if mode == "live" else MOCK_TARGET
        notion = Mock(target=target)
        transport = Mock()
        sdk = Mock()
        sdk.with_options.return_value = sdk
        response = sdk.responses.create.return_value
        response.error = response.incomplete_details = response.usage = None
        response.status = "completed"
        response.output = []
        response.output_text = json.dumps({
            "summary": "A lounge suit with trousers.",
            "source_field_ids": ["cut", "type", "lower", "pieces"],
        })

        def post(payload, source, result, **kwargs):
            saved = json.loads((tmp_path / "runs" / f"{run['run_id']}.json").read_bytes())
            assert saved["payload"] == payload and saved["outcome"] == "pending"
            with pytest.raises(RegistryError, match="DESTINATION_UNCERTAIN"):
                Registry(tmp_path, mode, target).check(source)
            return {
                "page_id": "00000000-0000-4000-8000-000000000002",
                "url": "https://notion.so/demo", "design_id": source.design_id,
                "data_source_id": target, "content_hash": content_hash(source),
                "status": "Awaiting tailor review",
            }

        notion.create_page.side_effect = post
        flow = Workflow(run, target, runs=tmp_path / "runs", clock=now)
        return flow, run, notion, transport, sdk

    return make


def prepare(flow, inspection, notion, transport, sdk):
    return flow.prepare_review(
        privacy=flow.approve_privacy(inspection),
        notion_factory=lambda stack: (stack.callback(transport.close), notion)[1],
        openai_factory=lambda stack: (stack.callback(sdk.close), sdk)[1],
    )


@pytest.mark.parametrize("name,rows", FILES)
def test_shared_workflow_orders_providers_and_keeps_all_rows(make_workflow, name, rows):
    data = (EXAMPLES / f"{name}.json").read_bytes()
    flow, run, notion, transport, sdk = make_workflow()
    calls = Mock()
    calls.attach_mock(notion.preflight, "preflight")
    calls.attach_mock(sdk.responses.create, "transform")
    calls.attach_mock(notion.create_page, "post")
    with flow:
        inspection = flow.inspect(data)
        notion.preflight.assert_not_called()
        sdk.responses.create.assert_not_called()
        review = prepare(flow, inspection, notion, transport, sdk)
        notion.preflight.assert_called_once()
        sdk.responses.create.assert_called_once()
        sdk.close.assert_called_once()
        transport.close.assert_not_called()
        notion.create_page.assert_not_called()
        assert len(run["source"]["specifications"]) == rows
        assert run["source"] == json.loads(data)
        approval = flow.approve_delivery(review)
        flow.deliver(approval)
        with pytest.raises(WorkflowError):
            flow.deliver(approval)

    notion.create_page.assert_called_once()
    assert [call[0] for call in calls.mock_calls] == ["preflight", "transform", "post"]
    transport.close.assert_called_once()
    assert run["outcome"] == "success"
    duplicate, _, other_notion, _, _ = make_workflow()
    with pytest.raises(RegistryError, match="DUPLICATE"):
        duplicate.inspect(data)
    other_notion.preflight.assert_not_called()


def test_stale_approvals_and_changed_context_are_rejected(make_workflow):
    data = (EXAMPLES / "three-piece.json").read_bytes()
    flow, run, notion, transport, sdk = make_workflow()
    alternate, _, _, _, _ = make_workflow()
    with flow, alternate:
        inspection = flow.inspect(data)
        other = alternate.inspect(data + b"\n")
        assert inspection.binding.input_digest != other.binding.input_digest
        stale = alternate.approve_privacy(other)
        with pytest.raises(WorkflowError):
            flow.prepare_review(privacy=stale, notion_factory=lambda _: notion)
        notion.preflight.assert_not_called()
        review = prepare(flow, inspection, notion, transport, sdk)
        with pytest.raises(WorkflowError):
            alternate.approve_delivery(review)
        approval = flow.approve_delivery(review)
        run["mode"] = "mock"
        with pytest.raises(WorkflowError):
            flow.deliver(approval)
        transport.close.assert_called_once()
    notion.create_page.assert_not_called()


@pytest.mark.parametrize("action", ["expire", "cancel", "close"])
def test_unusable_review_closes_client_and_rejects_approval(make_workflow, action):
    now = [0]
    flow, _, notion, transport, sdk = make_workflow(now=lambda: now[0])
    with flow:
        review = prepare(flow, flow.inspect((EXAMPLES / "three-piece.json").read_bytes()),
                         notion, transport, sdk)
        approval = flow.approve_delivery(review)
        if action == "expire":
            now[0] = 10000
        else:
            getattr(flow, action)()
        with pytest.raises(WorkflowError):
            flow.deliver(approval)
    notion.create_page.assert_not_called()
    transport.close.assert_called_once()


def test_concurrent_preparation_claim_and_preflight_failure(make_workflow):
    flow, _, notion, transport, sdk = make_workflow()
    start, finish = Event(), Event()
    privacy = flow.approve_privacy(flow.inspect((EXAMPLES / "three-piece.json").read_bytes()))

    def fail_preflight():
        start.set()
        assert finish.wait(5)
        raise ValueError("synthetic")

    notion.preflight.side_effect = fail_preflight
    with flow, ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(
            flow.prepare_review, privacy=privacy,
            notion_factory=lambda stack: (stack.callback(transport.close), notion)[1],
        )
        try:
            assert start.wait(5)
            with pytest.raises(WorkflowError):
                flow.prepare_review(privacy=privacy, notion_factory=lambda _: notion)
        finally:
            finish.set()
        with pytest.raises(ValueError, match="synthetic"):
            first.result(timeout=5)
    notion.preflight.assert_called_once()
    transport.close.assert_called_once()
    sdk.responses.create.assert_not_called()


def test_review_timer_invalidates_and_releases_client(make_workflow, monkeypatch):
    timer = Mock()
    monkeypatch.setattr(workflow, "Timer", timer)
    flow, _, notion, transport, sdk = make_workflow()
    with flow:
        review = prepare(flow, flow.inspect((EXAMPLES / "three-piece.json").read_bytes()),
                         notion, transport, sdk)
        delay, expire = timer.call_args.args
        assert delay == workflow.REVIEW_SECONDS
        expire()
        transport.close.assert_called_once()
        with pytest.raises(WorkflowError, match="REVIEW_EXPIRED"):
            flow.approve_delivery(review)
    notion.create_page.assert_not_called()


def test_lost_preflight_requires_new_review_before_evidence(make_workflow, tmp_path):
    flow, _, notion, transport, sdk = make_workflow()
    with flow:
        review = prepare(flow, flow.inspect((EXAMPLES / "three-piece.json").read_bytes()),
                         notion, transport, sdk)
        approval = flow.approve_delivery(review)
        notion.ready_to_write = False
        with pytest.raises(WorkflowError, match="APPROVAL_INVALID"):
            flow.deliver(approval)
    transport.close.assert_called_once()
    notion.create_page.assert_not_called()
    assert not list((tmp_path / "runs").glob("*.json"))


def test_review_snapshot_and_concurrent_delivery_claim(make_workflow):
    flow, _, notion, transport, sdk = make_workflow()
    entered, finish = Event(), Event()
    post = notion.create_page.side_effect

    def blocked_post(payload, *args, **kwargs):
        assert payload["markdown"] == review.payload["markdown"]
        entered.set()
        assert finish.wait(5)
        return post(payload, *args, **kwargs)

    notion.create_page.side_effect = blocked_post
    with flow, ThreadPoolExecutor(max_workers=1) as pool:
        review = prepare(flow, flow.inspect((EXAMPLES / "three-piece.json").read_bytes()),
                         notion, transport, sdk)
        candidate = review.payload
        candidate["markdown"] = "Unreviewed replacement"
        approval = flow.approve_delivery(review)
        first = pool.submit(flow.deliver, approval)
        try:
            assert entered.wait(5)
            with pytest.raises(WorkflowError, match="APPROVAL_INVALID"):
                flow.deliver(approval)
            flow.close()
            transport.close.assert_not_called()
        finally:
            finish.set()
        first.result(timeout=5)
    notion.create_page.assert_called_once()
    transport.close.assert_called_once()


@pytest.mark.parametrize("cli_first", [True, False])
def test_staged_mock_and_cli_share_registry(tmp_path, monkeypatch, capsys, cli_first):
    runs = tmp_path / "runs"
    monkeypatch.setattr(integration, "RUNS", runs)
    path = EXAMPLES / "three-piece.json"
    source = load_handover(path)
    notion, summary = mock_providers(source, EXAMPLES)
    preflight = Mock(wraps=notion.preflight)
    monkeypatch.setattr(notion, "preflight", preflight)
    with Workflow(new_run("mock"), MOCK_TARGET, runs=runs) as flow:
        if cli_first:
            assert integration.main([str(path)]) == 0
            with pytest.raises(RegistryError, match="DUPLICATE"):
                flow.inspect(path.read_bytes())
            preflight.assert_not_called()
        else:
            flow.inspect(path.read_bytes())
            review = flow.prepare_review(notion_factory=lambda _: notion, mock_summary=summary)
            flow.deliver(flow.approve_delivery(review))
            assert integration.main([str(path)]) == 1
            assert "DUPLICATE" in capsys.readouterr().err
