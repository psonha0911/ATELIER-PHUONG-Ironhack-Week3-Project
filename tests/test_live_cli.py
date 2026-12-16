import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import httpx2
import pytest
import requests
from openai import DefaultHttpxClient, OpenAI

from src import evidence, integration, provider_config, workflow
from src.notion_client import PROPERTY_TYPES, STATUS
from src.output_validation import MOCK_TARGET


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TARGET = "12345678-1234-4234-8234-123456789abc"


class NotionTransport(requests.adapters.BaseAdapter):
    """Intercept actual Requests calls before any network transport."""

    def __init__(self, respond):
        self.respond = respond

    def send(self, request, **kwargs):
        return self.respond(request, kwargs)

    def close(self):
        pass


@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(integration, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(provider_config, "CONFIG_PATH", tmp_path / "synthetic-settings")
    config = {
        "NOTION_TOKEN": "synthetic-notion-value", "NOTION_DATA_SOURCE_ID": TARGET,
        "OPENAI_API_KEY": "synthetic-openai-value", "OPENAI_MODEL": "gpt-6-luna",
    }
    monkeypatch.setattr(provider_config, "getenv", Mock(side_effect=config.get))
    steps = []
    options = {"preflight": 200, "post": 200, "llm_text": None}

    def notion_reply(request, kwargs):
        assert request.headers["Authorization"] == "Bearer synthetic-notion-value"
        assert request.headers["Notion-Version"] == "2026-12-01"
        assert kwargs["timeout"] == (5, 30)
        reply = requests.Response()
        reply.request = request
        reply.url = request.url
        if request.method == "GET":
            steps.append("preflight")
            assert request.url == f"https://api.notion.com/v1/data_sources/{TARGET}"
            reply.status_code = options["preflight"]
            properties = {name: {"type": kind} for name, kind in PROPERTY_TYPES}
            properties["Status"]["select"] = {"options": [{"name": STATUS}]}
            body = {"object": "data_source", "id": TARGET, "properties": properties}
        else:
            steps.append("post")
            assert request.method == "POST" and request.url == "https://api.notion.com/v1/pages"
            if before_post := options.get("before_post"):
                before_post()
            if options["post"] == "timeout":
                raise requests.Timeout("synthetic transport diagnostic")
            reply.status_code = options["post"]
            if reply.status_code in (307, 308):
                reply.headers["Location"] = "https://api.notion.com/v1/should-not-follow"
            sent = json.loads(request.body)
            pending, = (r for r in records() if r["outcome"] == "pending")
            assert sent == pending["payload"] and not pending["destination_write_attempted"]
            with closing(sqlite3.connect(tmp_path / "registry-live.sqlite3")) as registry:
                row = registry.execute("SELECT state FROM attempts WHERE design_id=?",
                                       (pending["source"]["design_id"],)).fetchone()
                assert row == ("pending",)
            body = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
            body["parent"] = sent["parent"]
            for name in sent["properties"]:
                body["properties"][name].update(sent["properties"][name])
            body["url"] += "?token=synthetic-query#synthetic-fragment"
            if options.get("bad_receipt"):
                body["object"] = "page-mismatch"
            if reply.status_code == 429:
                reply.headers["Retry-After"] = "synthetic malformed delay"
        reply._content = json.dumps(body).encode()
        return reply

    def session():
        http = requests.Session()
        adapter = NotionTransport(notion_reply)
        adapter.max_retries = Mock(total=0)
        http.mount("https://", adapter)
        http.mount("http://", adapter)
        return http

    def openai_reply(request):
        steps.append("transform")
        body = json.loads(request.content)
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["Authorization"] == "Bearer synthetic-openai-value"
        assert body["model"] == "gpt-6-luna" and body["max_output_tokens"] == 600
        assert body["text"]["format"]["strict"] is True and body["store"] is False
        assert set(request.extensions["timeout"].values()) == {30}
        assert all(set(row) == {"field_id", "field_label", "option_labels"} for row in json.loads(body["input"]))
        if options.get("llm_failure") == "timeout":
            raise httpx2.ReadTimeout("synthetic socket diagnostic", request=request)
        if options.get("llm_failure") == "invalid":
            return httpx2.Response(200, content=b"invalid provider response")
        result = {"summary": "A lounge suit.", "source_field_ids": ["cut", "type", "lower", "pieces"]}
        content = [{"type": "output_text", "annotations": [],
                    "text": options["llm_text"] or json.dumps(result)}]
        if options.get("llm_failure") == "refusal":
            content = [{"type": "refusal", "refusal": "synthetic refusal"}]
        return httpx2.Response(200, json={
            "id": "resp_synthetic", "object": "response", "model": "gpt-6-luna", "status": "completed",
            "output": [{"type": "message", "id": "msg_synthetic", "role": "assistant", "status": "completed",
                        "content": content}],
            "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        })

    def sdk_http(**kwargs):
        assert kwargs == {"trust_env": False, "follow_redirects": False}
        return DefaultHttpxClient(transport=httpx2.MockTransport(openai_reply), **kwargs)

    monkeypatch.setattr(provider_config, "Session", Mock(side_effect=session))
    monkeypatch.setattr(provider_config, "DefaultHttpxClient", Mock(side_effect=sdk_http))
    monkeypatch.setattr(provider_config, "OpenAI", Mock(side_effect=OpenAI))
    reader = Mock()
    monkeypatch.setattr(integration, "_read_operator", reader)
    return steps, options, reader, config


def records():
    return [json.loads(path.read_bytes()) for path in integration.RUNS.glob("*.json")]


def run(name="three-piece"):
    return integration.main([str(EXAMPLES / f"{name}.json"), "--live"])


def test_two_live_cli_deliveries_share_registry(live, capsys):
    steps, _, reader, _ = live

    def approve(prompt):
        if "SYNTHETIC" in prompt:
            steps.append("privacy")
            return "SYNTHETIC"
        assert "DELIVER" in prompt
        steps.append("approval")
        return "DELIVER"

    reader.side_effect = approve
    assert run() == run("two-piece") == 0
    assert steps == ["privacy", "preflight", "transform", "approval", "post"] * 2
    assert run() == 1
    assert len(steps) == 10 and reader.call_count == 4
    assert "error=DUPLICATE" in capsys.readouterr().err
    successes = [r for r in records() if r["outcome"] == "success"]
    assert {len(r["source"]["specifications"]) for r in successes} == {66, 78}
    assert len({r["source"]["design_id"] for r in successes}) == 2
    assert all(r["usage"]["total_tokens"] == 15 for r in successes)
    text = json.dumps(successes)
    assert "synthetic-query" not in text and "synthetic-fragment" not in text
    assert "synthetic-notion-value" not in text and "synthetic-openai-value" not in text
    assert all(r["receipt"]["url"].split("?")[0] == r["receipt"]["url"] for r in successes)


@pytest.mark.parametrize("outcome,code,calls", [
    ("success", None, ["preflight", "transform", "post"]),
    ("cancelled", "OPERATOR_CANCELLED", ["preflight", "transform"]),
    ("failed", "DESTINATION_FAILED", ["preflight", "transform", "post"]),
])
def test_cli_reports_saved_workflow_outcome_without_writing_again(live, monkeypatch, capsys, outcome, code, calls):
    steps, options, reader, _ = live
    reader.side_effect = ["SYNTHETIC", "no" if outcome == "cancelled" else "DELIVER"]
    if outcome == "failed":
        options["post"] = 403
    reporting_write = Mock(side_effect=evidence.EvidenceError("EVIDENCE_FAILED"))

    with monkeypatch.context() as patch:
        patch.setattr(integration, "prepare", reporting_write)
        assert run() == (0 if code is None else 1)

    reporting_write.assert_not_called()
    assert steps == calls
    record, = records()
    assert record["outcome"] == outcome and record["error_code"] == code
    assert record["destination_write_attempted"] is ("post" in calls)
    output = capsys.readouterr()
    if code is None:
        assert "outcome=success destination=confirmed" in output.out
        assert run() == 1
        assert "error=DUPLICATE" in capsys.readouterr().err
        assert steps == calls
    else:
        assert f"outcome={outcome}" in output.err and f"error={code}" in output.err


@pytest.mark.parametrize("write_number,replay_code", [
    (1, "DESTINATION_UNCERTAIN"),
    (2, "DUPLICATE"),
])
def test_cli_preserves_last_snapshot_when_required_post_evidence_fails(
    live, monkeypatch, capsys, write_number, replay_code,
):
    steps, _, reader, _ = live
    reader.side_effect = ["SYNTHETIC", "DELIVER"]
    replace = evidence.os.replace
    writes_after_post = 0

    def replace_evidence(temporary, path):
        nonlocal writes_after_post
        if "post" in steps:
            writes_after_post += 1
            if writes_after_post == write_number:
                raise OSError("synthetic filesystem diagnostic")
        replace(temporary, path)

    with monkeypatch.context() as patch:
        patch.setattr(evidence.os, "replace", replace_evidence)
        assert run() == 1

    assert writes_after_post == write_number
    record, = records()
    assert record["outcome"] == "pending"
    assert record["destination_write_attempted"] is (write_number == 2)
    assert ("receipt" in record) is (write_number == 2)
    output = capsys.readouterr()
    assert "outcome=success" not in output.out
    assert "error=EVIDENCE_FAILED" in output.err
    assert f"run_id={record['run_id']}" in output.err
    assert "Design ID and Content Hash" in output.err
    assert run() == 1
    assert f"error={replay_code}" in capsys.readouterr().err
    assert steps == ["preflight", "transform", "post"]


@pytest.mark.parametrize("fault,calls,code", [
    ("invalid_input", [], "INPUT_MISSING_FIELD"), ("privacy", [], "OPERATOR_CANCELLED"),
    ("preflight", ["preflight"], "DESTINATION_FAILED"),
    ("invalid_llm", ["preflight", "transform"], "LLM_INVALID_JSON"),
    ("approval", ["preflight", "transform"], "OPERATOR_CANCELLED"),
    ("evidence", ["preflight", "transform"], "EVIDENCE_FAILED"),
    ("reservation", ["preflight", "transform"], "REGISTRY_FAILED"),
    ("post_500", ["preflight", "transform", "post"], "DESTINATION_UNCERTAIN"),
    ("post_429", ["preflight", "transform", "post"], "DESTINATION_UNCERTAIN"),
    ("post_307", ["preflight", "transform", "post"], "DESTINATION_UNCERTAIN"),
    ("post_308", ["preflight", "transform", "post"], "DESTINATION_UNCERTAIN"),
    ("timeout", ["preflight", "transform", "post"], "DESTINATION_UNCERTAIN"),
])
def test_live_cli_stops_at_failed_boundary(live, monkeypatch, fault, calls, code):
    steps, options, reader, _ = live
    reader.side_effect = ["SYNTHETIC", "DELIVER"]
    name = "three-piece"
    if fault == "invalid_input":
        name = "input_invalid_missing_id"
    elif fault == "privacy":
        reader.side_effect = [EOFError()]
    elif fault == "preflight":
        options["preflight"] = 403
    elif fault == "invalid_llm":
        options["llm_text"] = "synthetic invalid JSON"
    elif fault == "approval":
        reader.side_effect = ["SYNTHETIC", "no"]
    elif fault == "evidence":
        monkeypatch.setattr(workflow, "prepare_delivery", Mock(side_effect=evidence.EvidenceError("EVIDENCE_FAILED")))
    elif fault == "reservation":
        monkeypatch.setattr(workflow.Registry, "reserve", Mock(side_effect=integration.RegistryError("REGISTRY_FAILED")))
    elif fault == "timeout":
        options["post"] = "timeout"
    else:
        options["post"] = int(fault[-3:])
    assert run(name) == 1
    if fault == "invalid_input":
        provider_config.getenv.assert_not_called()
        provider_config.Session.assert_not_called()
    assert steps == calls
    first, = records()
    assert first["error_code"] == code
    assert first["destination_write_attempted"] is ("post" in calls)
    if "post" in calls:
        assert run() == 1
        assert steps == calls
        assert len(records()) == 2 and all(r["error_code"] == code for r in records())


@pytest.mark.parametrize("name,value", [
    ("NOTION_DATA_SOURCE_ID", MOCK_TARGET), ("OPENAI_API_KEY", ""),
    ("OPENAI_MODEL", "different-model"),
])
def test_live_cli_rejects_unsafe_or_missing_settings(live, name, value):
    steps, _, reader, config = live
    config[name] = value
    reader.side_effect = ["SYNTHETIC", "DELIVER"]
    assert run() == 1
    assert steps == ([] if name.startswith("NOTION_") else ["preflight"])
    result, = records()
    assert result["error_code"] == ("CONFIG_MISSING" if value == "" else "CONFIG_INVALID")
    assert not result["destination_write_attempted"]


def test_noninteractive_live_prompt_cannot_accept_piped_input(monkeypatch):
    reader = Mock(return_value="DELIVER")
    monkeypatch.setattr(integration.sys, "stdin", Mock(isatty=Mock(return_value=False)))
    monkeypatch.setattr("builtins.input", reader)
    with pytest.raises(EOFError):
        integration._read_operator("Type DELIVER")
    reader.assert_not_called()


def test_synthetic_config_file_can_supply_live_settings(live):
    steps, _, reader, config = live
    provider_config.CONFIG_PATH.write_text(
        "\n".join(f"{key}={value}" for key, value in config.items()), encoding="utf-8"
    )
    config.clear()
    reader.side_effect = ["SYNTHETIC", "DELIVER"]
    assert run() == 0
    assert steps == ["preflight", "transform", "post"]
