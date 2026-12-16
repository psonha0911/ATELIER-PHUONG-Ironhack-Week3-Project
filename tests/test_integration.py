import json
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from src import integration, provider_config
from src.output_validation import MOCK_TARGET


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
THREE = str(EXAMPLES / "three-piece.json")
TARGET = "12345678-1234-4234-8234-123456789abc"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(integration, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(provider_config, "CONFIG_PATH", tmp_path / "synthetic.txt")
    monkeypatch.setattr(provider_config, "getenv", Mock(side_effect=AssertionError("Unexpected config")))
    monkeypatch.setattr(provider_config, "Session", Mock(side_effect=AssertionError("Unexpected HTTP")))


def record() -> dict:
    path, = integration.RUNS.glob("*.json")
    return json.loads(path.read_bytes())


@pytest.mark.parametrize("args", [
    [], ["--validate-only"], ["--mock"], [THREE, "--check-destination"],
    ["--check-dest"], ["--bad-private-argument"], [THREE, "--mock", "--validate-only"],
    ["--check-destination", "--live"], [THREE, THREE],
])
def test_bad_arguments(args: list[str], capsys: pytest.CaptureFixture) -> None:
    assert integration.main(args) == 2
    error = capsys.readouterr().err
    assert "CLI_ARGUMENTS" in error and "private-argument" not in error


def test_live_requires_source(capsys: pytest.CaptureFixture) -> None:
    assert integration.main(["--live"]) == 2
    assert "CLI_ARGUMENTS" in capsys.readouterr().err
    assert record()["destination_write_attempted"] is False


@pytest.mark.parametrize("name,code", [
    ("input_invalid_missing_id", "INPUT_MISSING_FIELD"),
    ("input_invalid_type", "INPUT_INVALID_TYPE"),
    ("private-path", "INPUT_READ_ERROR"),
])
def test_invalid_input_stops_before_mock(name: str, code: str, monkeypatch: pytest.MonkeyPatch,
                                         capsys: pytest.CaptureFixture) -> None:
    mock = Mock(side_effect=AssertionError("Unexpected mock processing"))
    monkeypatch.setattr(integration, "_run_mock", mock)
    assert integration.main([str(EXAMPLES / f"{name}.json")]) == 1
    error = capsys.readouterr().err
    run = record()
    assert code in error and run["error_code"] == code
    assert name not in error + json.dumps(run)
    assert run["destination_write_attempted"] is False and "source" not in run
    mock.assert_not_called()


def test_validate_only(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(integration, "_run_mock", Mock(side_effect=AssertionError))
    assert integration.main([THREE, "--validate-only"]) == 0
    assert "78" in capsys.readouterr().out
    run = record()
    assert run["mode"] == "validate-only" and run["destination_write_attempted"] is False
    assert "receipt" not in run and "payload" not in run


@pytest.mark.parametrize("name,args", [("three-piece", []), ("two-piece", ["--mock"])])
def test_offline_mock(name: str, args: list[str], capsys: pytest.CaptureFixture) -> None:
    path = EXAMPLES / f"{name}.json"
    assert integration.main([str(path), *args]) == 0
    assert "mock" in capsys.readouterr().out.lower()
    run = record()
    assert run["mode"] == "mock" and run["outcome"] == "success"
    assert run["source"] == json.loads(path.read_bytes())
    assert run["receipt"]["design_id"] == run["source"]["design_id"]
    assert run["receipt"]["data_source_id"] == MOCK_TARGET
    assert run["receipt"]["content_hash"] == run["content_hash"]
    assert run["destination_write_attempted"] is True
    selected = [r["field_id"] for r in run["source"]["specifications"] if r["status"] == "selected"]
    assert [r["field_id"] for r in run["selected"]] == selected
    assert set(run["mock_result"]["source_field_ids"]) <= set(selected)
    assert "Authorization" not in json.dumps(run)
    if name == "three-piece":
        assert run["payload"] == json.loads((EXAMPLES / "notion_request_illustrative.json").read_bytes())
    else:
        assert "Two-piece" in run["payload"]["markdown"]
        assert "vest" not in run["mock_result"]["source_field_ids"]


def test_mock_keeps_delegated_closure_out_of_projection(tmp_path: Path) -> None:
    data = json.loads(Path(THREE).read_bytes())
    rows = {row["field_id"]: row for row in data["specifications"]}
    rows["vest"].update(status="delegated", option_ids=[], option_labels=[])
    rows["vestCount"]["status"] = "selected"
    path = tmp_path / "delegated.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert integration.main([str(path)]) == 0
    run = record()
    selected = {row["field_id"]: row for row in run["selected"]}
    assert "vest" not in selected
    assert selected["vestCount"]["option_labels"] == ["5 button rows"]
    assert run["source"] == data


def test_default_mock_blocks_duplicate_across_cli_runs(capsys: pytest.CaptureFixture) -> None:
    assert integration.main([THREE]) == 0
    assert integration.main([THREE]) == 1
    assert "DUPLICATE" in capsys.readouterr().err
    records = [json.loads(path.read_bytes()) for path in integration.RUNS.glob("*.json")]
    assert len(records) == 2
    rejected = next(run for run in records if run["error_code"] == "DUPLICATE")
    assert not rejected["destination_write_attempted"] and "result" not in rejected


@pytest.mark.parametrize("raw,code", [
    ('{"summary":"A","summary":"B"}', "LLM_INVALID_JSON"),
    ('{"summary":"A"}', "LLM_MISSING_FIELD"),
])
def test_invalid_mock_summary_stops_before_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                 raw: str, code: str) -> None:
    (tmp_path / "three-piece.json").write_bytes(Path(THREE).read_bytes())
    (tmp_path / "llm_response_illustrative.json").write_text(raw, encoding="utf-8")
    monkeypatch.setattr(integration, "EXAMPLES", tmp_path)
    assert integration.main([THREE]) == 1
    run = record()
    assert run["error_code"] == code
    assert not run["destination_write_attempted"]
    assert "payload" not in run and "mock_result" not in run


def test_mock_rejects_mismatched_fixture_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("three-piece.json", "llm_response_illustrative.json", "notion_response_mock.json"):
        data = json.loads((EXAMPLES / name).read_bytes())
        if name == "notion_response_mock.json":
            data["properties"]["Status"]["select"]["name"] = "Wrong status"
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(integration, "EXAMPLES", tmp_path)
    assert integration.main([THREE]) == 1
    run = record()
    assert run["error_code"] == "DESTINATION_UNCERTAIN"
    assert run["destination_write_attempted"] and "receipt" not in run


@pytest.mark.parametrize("config,code", [
    ({}, "CONFIG_MISSING"), ({"NOTION_TOKEN": "private-value"}, "CONFIG_MISSING"),
    ({"NOTION_DATA_SOURCE_ID": TARGET}, "CONFIG_MISSING"),
    ({"NOTION_TOKEN": "private-value", "NOTION_DATA_SOURCE_ID": "bad"}, "CONFIG_INVALID"),
    ({"NOTION_TOKEN": "private-value", "NOTION_DATA_SOURCE_ID": MOCK_TARGET}, "CONFIG_INVALID"),
])
def test_preflight_requires_notion_config(config: dict, code: str, monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(provider_config, "getenv", config.get)
    assert integration.main(["--check-destination"]) == 1
    error = capsys.readouterr().err
    assert code in error
    assert "private-value" not in error + json.dumps(record())


@pytest.mark.parametrize("status", [200, 401])
def test_read_only_preflight(status: int, monkeypatch: pytest.MonkeyPatch,
                             capsys: pytest.CaptureFixture) -> None:
    provider_config.CONFIG_PATH.write_text(
        f"NOTION_TOKEN=private-value\nNOTION_DATA_SOURCE_ID={TARGET}\n", encoding="utf-8"
    )
    lookup = Mock(return_value=None)
    monkeypatch.setattr(provider_config, "getenv", lookup)
    session = MagicMock()
    monkeypatch.setattr(provider_config, "Session", Mock(return_value=session))
    http = session.__enter__.return_value
    reply = http.get.return_value
    reply.status_code = status
    reply.json.return_value = {
        "object": "data_source", "id": TARGET,
        "properties": {
            "Name": {"type": "title"}, "Design ID": {"type": "rich_text"},
            "Content Hash": {"type": "rich_text"},
            "Status": {"type": "select", "select": {"options": [{"name": "Awaiting tailor review"}]}},
        },
    }
    assert integration.main(["--check-destination"]) == (0 if status == 200 else 1)
    assert {c.args[0] for c in lookup.call_args_list} == {"NOTION_TOKEN", "NOTION_DATA_SOURCE_ID"}
    http.get.assert_called_once()
    http.post.assert_not_called()
    output = capsys.readouterr()
    text = output.out + output.err + json.dumps(record())
    assert "private-value" not in text and TARGET not in text
    if status == 401:
        assert "DESTINATION_FAILED" in output.err and "401" in output.err
    else:
        assert "preflight" in output.out


def test_unexpected_error_is_sanitized(monkeypatch: pytest.MonkeyPatch,
                                       capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(integration, "_run_mock", Mock(side_effect=RuntimeError("private-value")))
    assert integration.main([THREE]) == 1
    error = capsys.readouterr().err
    assert "INTERNAL_ERROR" in error
    assert "private-value" not in error + json.dumps(record())


@pytest.mark.parametrize("code,stage,expected", [
    ("INPUT_MISSING_FIELD", "input", "Export a fresh handover"),
    ("LLM_INVALID_JSON", "transformation", "No Notion page was submitted"),
    ("DUPLICATE", "registry", "already submitted"),
    ("REVISION_REQUIRES_REVIEW", "registry", "Review the existing page"),
    ("DESTINATION_FAILED", "preflight", "Check the Notion connection"),
    ("DESTINATION_FAILED", "delivery", "verify that no page exists"),
    ("LLM_API_ERROR", "transformation", "Check OpenAI access"),
    ("REGISTRY_FAILED", "registry", "Keep the SQLite registry intact"),
])
def test_cli_explains_safe_next_action(code, stage, expected, capsys):
    run = integration.new_run("live")
    run.update(error_code=code, stage=stage)
    assert integration._report(run) == 1
    message = capsys.readouterr().err
    assert expected in message and f"error={code}" in message


def test_cli_keeps_run_id_when_evidence_cannot_be_saved(monkeypatch, capsys):
    run = integration.new_run("mock")
    monkeypatch.setattr(integration, "prepare", Mock(side_effect=integration.EvidenceError("private-path")))
    assert integration._report(run) == 1
    error = capsys.readouterr().err
    assert f"run_id={run['run_id']}" in error and "EVIDENCE_FAILED" in error
    assert "Check local storage" in error and "private-path" not in error
