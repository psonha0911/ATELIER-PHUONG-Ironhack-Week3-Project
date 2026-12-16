import json
import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from src import evidence
from src.confirmation import confirm_privacy, review_delivery
from src.dossier import APPENDIX_TITLE, TOGGLE_OPEN
from src.input_validation import load_handover
from src.llm_transform import TransformMetrics
from src.notion_client import DestinationError, validate_receipt
from src.output_validation import MOCK_TARGET, PayloadError, build_payload


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def delivery():
    source = load_handover(EXAMPLES / "three-piece.json")
    result = json.loads((EXAMPLES / "llm_response_illustrative.json").read_bytes())
    return source, result, build_payload(source, result, MOCK_TARGET)


@pytest.mark.parametrize("answer", ["SYNTHETIC", "", "yes", EOFError(), KeyboardInterrupt()])
def test_privacy_requires_attestation(delivery, answer):
    source, _, _ = delivery
    reader = Mock(side_effect=[answer])
    display = Mock()
    assert confirm_privacy(source, read=reader, display=display) is (answer == "SYNTHETIC")
    assert json.loads(display.call_args.args[0]) == source.model_dump()
    prompt = reader.call_args.args[0]
    assert all(term in prompt for term in ("OpenAI", "Notion", "confidential"))


def test_review_shows_full_page_before_explicit_approval(delivery):
    source, result, payload = delivery
    io = Mock()
    io.read.return_value = "DELIVER"
    assert review_delivery(source, result, payload, MOCK_TARGET, read=io.read, display=io.display)
    assert io.mock_calls[0].args[0] == payload["markdown"]
    appendix = payload["markdown"].split(f"{TOGGLE_OPEN}\n{APPENDIX_TITLE}", 1)[1].split("</toggle>", 1)[0]
    original_rows = [row for chunk in re.findall(r"```json\n(.*?)\n```", appendix, flags=re.S)
                     for row in json.loads(chunk)]
    assert original_rows == source.model_dump()["specifications"]
    assert payload["markdown"].find("Delegated") >= 0
    io.read.return_value = "SYNTHETIC"
    assert not review_delivery(source, result, payload, MOCK_TARGET, read=io.read, display=io.display)
    io.reset_mock()
    payload["markdown"] = "changed"
    with pytest.raises(PayloadError):
        review_delivery(source, result, payload, MOCK_TARGET, read=io.read, display=io.display)
    assert not io.mock_calls


@pytest.mark.parametrize("answer", ["", "no", EOFError(), KeyboardInterrupt()])
def test_review_cancellation(delivery, answer):
    source, result, payload = delivery
    assert not review_delivery(source, result, payload, MOCK_TARGET,
                               read=Mock(side_effect=[answer]), display=Mock())


def test_preparation_and_sanitized_failure(tmp_path, delivery):
    source, result, payload = delivery
    run = evidence.new_run("mock")
    path = tmp_path / (run["run_id"] + ".json")
    evidence.prepare_delivery(path, run, source, result, payload, MOCK_TARGET)
    pending = json.loads(path.read_bytes())
    assert pending["source"] == source.model_dump()
    assert pending["payload"] == payload and pending["result"] == result
    assert len(pending["selected"]) < len(source.specifications)
    assert pending["outcome"] == "pending" and not pending["destination_write_attempted"]
    evidence.record_outcome(path, pending, attempted=True,
                            error=DestinationError("DESTINATION_FAILED", "private diagnostic", 429, 0))
    final = json.loads(path.read_bytes())
    assert final["outcome"] == "failed" and final["destination_write_attempted"] is True
    assert (final["http_status"], final["retry_after"]) == (429, 0)
    assert "private diagnostic" not in path.read_text(encoding="utf-8")


def test_cancel_records_only_metadata(tmp_path):
    run = evidence.new_run("live")
    path = tmp_path / "run.json"
    evidence.record_outcome(path, run, cancelled=True)
    record = json.loads(path.read_bytes())
    assert record["outcome"] == "cancelled" and record["error_code"] == "OPERATOR_CANCELLED"
    assert record["destination_write_attempted"] is False
    assert "source" not in record and "payload" not in record


@pytest.mark.parametrize("operation", ["fsync", "replace"])
def test_failed_write_keeps_last_record(tmp_path, monkeypatch, operation):
    path = tmp_path / "run.json"
    evidence.prepare(path, {"outcome": "pending"})
    monkeypatch.setattr(evidence.os, operation, Mock(side_effect=OSError("private path")))
    with pytest.raises(evidence.EvidenceError, match="^EVIDENCE_FAILED$"):
        evidence.prepare(path, {"outcome": "success"})
    assert json.loads(path.read_bytes()) == {"outcome": "pending"}
    assert list(tmp_path.iterdir()) == [path]


def test_success_keeps_only_validated_receipt_and_usage(tmp_path, delivery):
    source, result, payload = delivery
    path = tmp_path / "run.json"
    run = evidence.new_run("live")
    metrics = TransformMetrics(1000, 100, 0.25, "gpt-6-luna", "resp_example",
                               {"input_tokens": 0, "output_tokens": 12, "total_tokens": 12})
    target = "12345678-1234-4234-8234-123456789abc"
    payload = build_payload(source, result, target)
    evidence.prepare_delivery(path, run, source, result, payload, target, metrics=metrics)
    pending = json.loads(path.read_bytes())
    assert pending["usage"]["input_tokens"] == 0 and pending["elapsed_seconds"] == 0.25
    raw = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
    raw["parent"]["data_source_id"] = target
    receipt = validate_receipt(raw, payload)
    with pytest.raises(evidence.EvidenceError, match="DESTINATION_UNCERTAIN"):
        evidence.record_outcome(path, pending, attempted=True, receipt=receipt | {"content_hash": "wrong"})
    assert json.loads(path.read_bytes()) == pending
    evidence.record_outcome(path, pending, attempted=True, receipt=receipt | {"Authorization": "private"})
    final = json.loads(path.read_bytes())
    assert final["outcome"] == "success" and final["receipt"] == receipt


def test_bad_request_leaves_no_evidence(tmp_path, delivery):
    source, result, payload = delivery
    path = tmp_path / "run.json"
    with pytest.raises(PayloadError):
        evidence.prepare_delivery(path, evidence.new_run("mock"), source, result,
                                  payload | {"headers": {"Authorization": "private"}}, MOCK_TARGET)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("suffix", [
    "?token=synthetic-query-canary",
    "#synthetic-fragment-canary",
    "?token=synthetic-query-canary#synthetic-fragment-canary",
])
def test_stored_receipt_url_excludes_query_and_fragment(tmp_path, delivery, suffix):
    source, result, payload = delivery
    raw = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
    page_url = raw["url"] + "/fitting%3Fnotes%23section"
    raw["url"] = page_url + suffix
    receipt = validate_receipt(raw, payload)
    assert receipt["url"] == raw["url"]

    path = tmp_path / "run.json"
    pending = evidence.prepare_delivery(path, evidence.new_run("mock"), source, result, payload, MOCK_TARGET)
    evidence.record_outcome(path, pending, attempted=True, receipt=receipt)
    stored = path.read_text(encoding="utf-8")
    assert json.loads(stored)["receipt"] == {**receipt, "url": page_url}
    assert "synthetic-query-canary" not in stored and "synthetic-fragment-canary" not in stored
    assert receipt["url"] == raw["url"]


def test_atomic_writer_also_sanitizes_existing_cli_receipt(tmp_path, delivery):
    _, _, payload = delivery
    raw = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
    page_url = raw["url"]
    raw["url"] += "?token=synthetic-query-canary#synthetic-fragment-canary"
    receipt = validate_receipt(raw, payload)
    path = tmp_path / "run.json"
    evidence.prepare(path, {"outcome": "success", "receipt": receipt})
    assert json.loads(path.read_bytes())["receipt"] == {**receipt, "url": page_url}
