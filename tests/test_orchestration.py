import json
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest
from openai import OpenAIError

from src import evidence, integration, workflow
from src.input_validation import load_handover
from src.notion_client import DestinationError
from src.output_validation import PayloadError
from src.registry import Registry, RegistryError


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TARGET = "12345678-1234-4234-8234-123456789abc"


@pytest.fixture
def flow(tmp_path, monkeypatch):
    source = load_handover(EXAMPLES / "three-piece.json")
    monkeypatch.setattr(integration, "RUNS", tmp_path / "runs")
    notion = Mock(target=TARGET)
    sdk = Mock()
    sdk.with_options.return_value = sdk
    response = sdk.responses.create.return_value
    response.error = response.incomplete_details = response.usage = None
    response.status = "completed"
    response.output = []
    response.output_text = (EXAMPLES / "llm_response_illustrative.json").read_text(encoding="utf-8")
    reader = Mock(side_effect=["SYNTHETIC", "DELIVER"])
    display = Mock()
    run = evidence.new_run("live")
    return source, notion, sdk, reader, display, run


def submit(flow):
    source, notion, sdk, reader, display, run = flow
    return integration._submit(source, run, notion.target, notion_factory=lambda _: notion,
                               openai_factory=lambda _: sdk, read=reader, display=display)


def stored(run):
    return json.loads((integration.RUNS / f"{run['run_id']}.json").read_bytes())


def test_order_receipt_and_duplicate_after_restart(flow):
    source, notion, sdk, reader, display, run = flow
    steps = []
    reader.side_effect = lambda _: (steps.append("privacy" if not steps else "approval")
                                     or ("SYNTHETIC" if len(steps) == 1 else "DELIVER"))
    notion.preflight.side_effect = lambda: steps.append("preflight")
    response = sdk.responses.create.return_value
    sdk.responses.create.side_effect = lambda **_: steps.append("transform") or response

    def post(payload, source, result, **kwargs):
        steps.append("post")
        pending = stored(run)
        assert pending["outcome"] == "pending" and pending["payload"] == payload
        with pytest.raises(RegistryError, match="DESTINATION_UNCERTAIN"):
            Registry(integration.RUNS.parent, "live", TARGET).check(source)
        assert kwargs == {"confirmed": True, "reserved": True}
        return {
            "page_id": "00000000-0000-4000-8000-000000000002",
            "url": "https://notion.so/demo?token=synthetic-query#synthetic-fragment",
            "design_id": source.design_id, "data_source_id": TARGET,
            "content_hash": pending["content_hash"], "status": "Awaiting tailor review",
        }

    notion.create_page.side_effect = post
    submit(flow)
    assert steps == ["privacy", "preflight", "transform", "approval", "post"]
    assert stored(run)["receipt"]["url"] == "https://notion.so/demo"
    with closing(sqlite3.connect(integration.RUNS.parent / "registry-live.sqlite3")) as db:
        assert db.execute("SELECT state, url FROM attempts").fetchone() == ("success", "https://notion.so/demo")
    with pytest.raises(RegistryError, match="DUPLICATE"):
        submit((*flow[:-1], evidence.new_run("live")))
    assert reader.call_count == 2
    notion.preflight.assert_called_once()
    sdk.responses.create.assert_called_once()
    notion.create_page.assert_called_once()


@pytest.mark.parametrize("stage", ["privacy", "preflight", "json", "missing", "refusal", "incomplete",
                                  "api", "invalid_payload", "approval", "evidence", "reservation"])
def test_stops_before_post(flow, monkeypatch, stage):
    _, notion, sdk, reader, _, run = flow
    response = sdk.responses.create.return_value
    if stage == "privacy":
        reader.side_effect = ["no"]
    elif stage == "preflight":
        notion.preflight.side_effect = DestinationError("DESTINATION_FAILED", "synthetic")
    elif stage in ("json", "missing"):
        response.output_text = "invalid" if stage == "json" else '{"summary":"Missing references"}'
    elif stage in ("refusal", "incomplete"):
        response.status = "incomplete" if stage == "incomplete" else "completed"
        if stage == "refusal":
            response.output = [Mock(type="message", status="completed", content=[Mock(type="refusal")])]
    elif stage == "api":
        sdk.responses.create.side_effect = OpenAIError("synthetic diagnostic")
    elif stage == "invalid_payload":
        monkeypatch.setattr(workflow, "build_payload", Mock(return_value={}))
    elif stage == "approval":
        reader.side_effect = ["SYNTHETIC", EOFError()]
    elif stage == "evidence":
        monkeypatch.setattr(workflow, "prepare_delivery", Mock(side_effect=evidence.EvidenceError("EVIDENCE_FAILED")))
    else:
        monkeypatch.setattr(Registry, "reserve", Mock(side_effect=RegistryError("REGISTRY_FAILED")))
    if stage in ("privacy", "approval"):
        submit(flow)
        assert run["outcome"] == "cancelled"
        assert ("source" in run) == (stage == "approval")
    else:
        with pytest.raises(Exception) as caught:
            submit(flow)
        assert type(caught.value) in (
            DestinationError, integration.TransformError, PayloadError, evidence.EvidenceError, RegistryError,
        )
    notion.create_page.assert_not_called()
    if stage == "privacy":
        notion.preflight.assert_not_called()
    if stage in ("privacy", "preflight"):
        sdk.responses.create.assert_not_called()


@pytest.mark.parametrize("fault", ["timeout", "receipt", "evidence", "registry"])
def test_post_failure_blocks_replay(flow, monkeypatch, fault):
    source, notion, sdk, _, _, run = flow
    if fault == "timeout":
        notion.create_page.side_effect = DestinationError("DESTINATION_UNCERTAIN", "synthetic")
    else:
        def post(payload, *args, **kwargs):
            return {
                "page_id": "00000000-0000-4000-8000-000000000002",
                "url": "invalid" if fault == "receipt" else "https://notion.so/demo",
                "design_id": source.design_id,
                "data_source_id": TARGET, "content_hash": stored(run)["content_hash"],
                "status": "Awaiting tailor review",
            }
        notion.create_page.side_effect = post
        if fault == "evidence":
            monkeypatch.setattr(workflow, "record_outcome", Mock(side_effect=evidence.EvidenceError("EVIDENCE_FAILED")))
        else:
            monkeypatch.setattr(Registry, "succeed", Mock(side_effect=RegistryError("REGISTRY_FAILED")))
    submit(flow)
    assert run["outcome"] == "failed"
    if fault == "receipt":
        final = stored(run)
        assert final["error_code"] == "DESTINATION_UNCERTAIN"
        assert final["destination_write_attempted"] and "receipt" not in final
    with pytest.raises(RegistryError, match="DESTINATION_UNCERTAIN"):
        submit((*flow[:-1], evidence.new_run("live")))
    sdk.responses.create.assert_called_once()
    notion.create_page.assert_called_once()


def test_rejection_requires_new_operator_approval(flow):
    _, notion, sdk, reader, _, run = flow
    notion.create_page.side_effect = DestinationError("DESTINATION_FAILED", "synthetic", 403)
    submit(flow)
    first = stored(run)
    assert first["error_code"] == "DESTINATION_FAILED" and first["http_status"] == 403
    reader.side_effect = ["no"]
    cancelled = evidence.new_run("live")
    submit((*flow[:-1], cancelled))
    assert stored(cancelled)["outcome"] == "cancelled"
    notion.preflight.assert_called_once()
    sdk.responses.create.assert_called_once()
    notion.create_page.assert_called_once()

    reader.side_effect = ["RETRY", "SYNTHETIC", "DELIVER"]
    submit((*flow[:-1], evidence.new_run("live")))
    assert notion.create_page.call_count == 2
    assert stored(run) == first


def test_rate_limit_blocks_before_retry_prompt(flow, capsys):
    _, notion, sdk, reader, _, run = flow
    notion.create_page.side_effect = DestinationError("DESTINATION_FAILED", "synthetic", 429, 60)
    submit(flow)
    assert stored(run)["retry_after"] == 60
    assert integration._report(run, saved=True) == 1
    assert "Retry-After 60 seconds" in capsys.readouterr().err
    with pytest.raises(RegistryError, match="DESTINATION_FAILED"):
        submit((*flow[:-1], evidence.new_run("live")))
    assert reader.call_count == 2
    sdk.responses.create.assert_called_once()
    notion.create_page.assert_called_once()


@pytest.mark.parametrize("fault,state", [
    ("none", "success"), ("registry", "pending"), ("receipt_write", "pending"),
    ("final_write", "success"), ("combined", "pending"),
    ("interrupt_registry", "pending"), ("interrupt_registry_and_evidence", "pending"),
    ("interrupt_receipt_write", "pending"),
    ("interrupt_final_write", "success"),
])
def test_confirmed_receipt_and_local_finalization(flow, monkeypatch, capsys, fault, state):
    source, notion, sdk, _, _, run = flow
    replace = evidence.os.replace
    succeed = Registry.succeed
    replacements_after_post = 0
    provisional = None

    def replace_evidence(temporary, path):
        nonlocal replacements_after_post
        if notion.create_page.called:
            replacements_after_post += 1
            failure_at = {"receipt_write": 1, "final_write": 2, "combined": 2,
                          "interrupt_receipt_write": 1, "interrupt_final_write": 2,
                          "interrupt_registry_and_evidence": 2}.get(fault)
            if replacements_after_post == failure_at:
                if fault in ("interrupt_receipt_write", "interrupt_final_write"):
                    raise KeyboardInterrupt
                raise OSError("synthetic filesystem diagnostic")
        replace(temporary, path)

    def finalize(registry, attempt, receipt):
        nonlocal provisional
        provisional = stored(run)
        assert provisional["outcome"] == "pending"
        assert provisional["destination_outcome"] == "confirmed"
        assert provisional["receipt"] == receipt
        if fault in ("interrupt_registry", "interrupt_registry_and_evidence"):
            raise KeyboardInterrupt
        if fault in ("registry", "combined"):
            raise RegistryError("REGISTRY_FAILED")
        succeed(registry, attempt, receipt)

    def post(payload, *args, **kwargs):
        return {
            "page_id": "00000000-0000-4000-8000-000000000002",
            "url": "https://notion.so/demo", "design_id": source.design_id,
            "data_source_id": TARGET, "content_hash": stored(run)["content_hash"],
            "status": "Awaiting tailor review",
        }

    notion.create_page.side_effect = post
    monkeypatch.setattr(Registry, "succeed", finalize)
    monkeypatch.setattr(evidence.os, "replace", replace_evidence)
    submit(flow)
    final = stored(run)
    assert (final["outcome"] == "success") is (fault == "none")
    if fault not in ("receipt_write", "interrupt_receipt_write"):
        assert final["destination_outcome"] == "confirmed"
        assert final["receipt"]["url"] == "https://notion.so/demo"
    if fault == "interrupt_registry":
        assert final["outcome"] == "failed" and final["error_code"] == "DESTINATION_UNCERTAIN"
        assert final["destination_write_attempted"] is True
    if fault == "interrupt_registry_and_evidence":
        assert replacements_after_post == 2 and final == provisional
        assert run["error_code"] == "EVIDENCE_FAILED"
    assert integration._report(run, saved=True) == (0 if fault == "none" else 1)
    output = capsys.readouterr()
    if fault != "none":
        assert "destination=confirmed" in output.err
        assert "Design ID and Content Hash" in output.err
        assert f"run_id={run['run_id']}" in output.err
        assert "outcome=success" not in output.err
    assert not list(integration.RUNS.glob("*.tmp"))
    reopened = Registry(integration.RUNS.parent, "live", TARGET)
    with pytest.raises(RegistryError, match="DUPLICATE" if state == "success" else "DESTINATION_UNCERTAIN"):
        reopened.check(source)
    notion.create_page.assert_called_once()
    sdk.responses.create.assert_called_once()


def test_unparseable_retry_after_requires_reconciliation(flow, capsys):
    _, notion, sdk, reader, _, run = flow
    notion.create_page.side_effect = DestinationError(
        "DESTINATION_FAILED", "synthetic raw header canary", 429, "invalid",
    )
    submit(flow)
    final = stored(run)
    assert final["error_code"] == "DESTINATION_UNCERTAIN"
    assert final["retry_after"] == "invalid" and final["http_status"] == 429
    assert "synthetic raw header canary" not in json.dumps(final)
    assert integration._report(run, saved=True) == 1
    error = capsys.readouterr().err
    assert "DESTINATION_UNCERTAIN" in error
    assert "Manual reconciliation required" in error and "Design ID and Content Hash" in error
    with pytest.raises(RegistryError, match="DESTINATION_UNCERTAIN"):
        submit((*flow[:-1], evidence.new_run("live")))
    assert reader.call_count == 2
    sdk.responses.create.assert_called_once()
    notion.create_page.assert_called_once()
