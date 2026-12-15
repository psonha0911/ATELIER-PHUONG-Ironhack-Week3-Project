"""Offline Responses API boundary tests using synthetic SDK objects."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock, create_autospec

import httpx2
import pytest
from openai import APITimeoutError, DefaultHttpxClient, OpenAI, OpenAIError
from openai.resources.responses import Responses
from openai.types.responses import (
    Response, ResponseOutputMessage, ResponseOutputRefusal, ResponseOutputText, ResponseUsage,
)

from src import llm_transform
from src.input_validation import Handover, InputError, load_handover, selected_preferences
from src.llm_transform import TransformError, transform
from src.output_validation import Summary


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture
def source() -> Handover:
    return load_handover(EXAMPLES / "three-piece.json")


@pytest.fixture
def response() -> Response:
    text = (EXAMPLES / "llm_response_illustrative.json").read_text(encoding="utf-8")
    message = ResponseOutputMessage(
        type="message", id="msg_mock", role="assistant", status="completed",
        content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
    )
    return Response.model_construct(
        id="resp_mock", model="returned-model", status="completed", output=[message],
        usage=ResponseUsage.model_construct(input_tokens=102, output_tokens=48, total_tokens=150),
    )


@pytest.fixture
def client(response: Response) -> Mock:
    client = Mock(spec=OpenAI)
    client._client = Mock(follow_redirects=True)
    client.with_options.return_value = client
    client.responses = create_autospec(Responses, instance=True)
    client.responses.create.return_value = response
    return client


@pytest.mark.parametrize("name,full_size,selected_size", [
    ("three-piece", 11927, 1103), ("two-piece", 10052, 1012),
])
def test_transform(name: str, full_size: int, selected_size: int, client: Mock,
                   response: Response, monkeypatch: pytest.MonkeyPatch) -> None:
    source = load_handover(EXAMPLES / f"{name}.json")
    original = source.model_dump()
    if name == "two-piece":
        response.output[0].content[0].text = json.dumps({
            "summary": "Two-piece men's lounge suit with trousers.",
            "source_field_ids": ["cut", "type", "lower", "pieces"],
        })
    monkeypatch.setattr(llm_transform, "monotonic", Mock(side_effect=[1.0, 1.25]))
    summary, metrics = transform(source, client)
    client.with_options.assert_called_once_with(timeout=30, max_retries=0)
    client.responses.create.assert_called_once()
    args = client.responses.create.call_args.kwargs
    assert set(args) == {"model", "instructions", "input", "text", "max_output_tokens", "store"}
    assert args["model"] == "gpt-6-luna"
    assert args["store"] is False and args["max_output_tokens"] == 600
    assert args["instructions"] == (ROOT / "contracts/llm-prompt.txt").read_text(encoding="utf-8")
    assert args["input"] == json.dumps(selected_preferences(source), ensure_ascii=False, separators=(",", ":"))
    assert source.design_id not in args["input"]
    fmt = args["text"]["format"]
    assert fmt["type"] == "json_schema" and fmt["strict"] is True and fmt["name"]
    schema = fmt["schema"]
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    assert set(schema["required"]) == schema["properties"].keys() == {"summary", "source_field_ids"}
    assert schema["properties"]["summary"]["type"] == "string"
    refs = schema["properties"]["source_field_ids"]
    assert refs["type"] == "array" and refs["items"]["type"] == "string"
    assert summary.model_dump() == json.loads(response.output_text)
    assert source.model_dump() == original
    assert metrics.model == response.model and metrics.response_id == response.id
    assert metrics.usage == {"input_tokens": 102, "output_tokens": 48, "total_tokens": 150}
    assert metrics.elapsed_seconds == 0.25
    assert (metrics.source_bytes, metrics.selected_bytes) == (full_size, selected_size)


def test_missing_usage_and_explicit_model(client: Mock, response: Response, source: Handover) -> None:
    response.usage = None
    _, metrics = transform(source, client, model="configured-model")
    assert client.responses.create.call_args.kwargs["model"] == "configured-model"
    assert metrics.usage is None


def test_sdk_absent_identifiers(sdk: tuple[OpenAI, Mock], source: Handover, response: Response) -> None:
    client, handler = sdk
    data = response.model_dump(exclude={"model", "id"})
    data["usage"] = {"input_tokens": 0}
    handler.return_value = httpx2.Response(200, json=data)
    _, metrics = transform(source, client)
    assert metrics.model is None and metrics.response_id is None
    assert metrics.usage == {"input_tokens": 0, "output_tokens": None, "total_tokens": None}


def test_partial_usage_preserves_zero_without_estimating(client: Mock, response: Response,
                                                       source: Handover) -> None:
    response.usage = ResponseUsage.model_construct(input_tokens=20, output_tokens=0)
    _, metrics = transform(source, client)
    assert metrics.usage == {"input_tokens": 20, "output_tokens": 0, "total_tokens": None}


@pytest.mark.parametrize("prompt", [None, "  "])
def test_prompt_required(prompt: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                         client: Mock, source: Handover) -> None:
    path = tmp_path / "prompt.txt"
    if prompt is not None:
        path.write_text(prompt, encoding="utf-8")
    monkeypatch.setattr(llm_transform, "PROMPT", path)
    with pytest.raises(TransformError) as caught:
        transform(source, client)
    assert caught.value.code == "LLM_PROMPT_ERROR"
    assert caught.value.metrics.elapsed_seconds is None
    client.responses.create.assert_not_called()


def test_sdk_timeout(client: Mock, source: Handover) -> None:
    client.responses.create.side_effect = APITimeoutError(request=Mock(headers={}))
    with pytest.raises(TransformError) as caught:
        transform(source, client)
    assert caught.value.code == "LLM_API_ERROR"
    assert caught.value.metrics.usage is None
    client.responses.create.assert_called_once()


@pytest.mark.parametrize("fault,code", [
    ("api", "LLM_API_ERROR"), ("failed", "LLM_API_ERROR"),
    ("incomplete", "LLM_INCOMPLETE"), ("partial_message", "LLM_INCOMPLETE"),
    ("refusal", "LLM_REFUSAL"), ("empty", "LLM_MISSING_TEXT"),
    ("blank", "LLM_MISSING_TEXT"), ("malformed", "LLM_INVALID_JSON"),
    ("invalid_envelope", "LLM_INVALID_RESPONSE"),
    ("missing", "LLM_MISSING_FIELD"), ("delegated", "LLM_INVALID_SOURCE_REFERENCES"),
])
def test_one_attempt_only(fault: str, code: str, client: Mock, source: Handover, response: Response) -> None:
    message = response.output[0]
    if fault == "api":
        client.responses.create.side_effect = OpenAIError("private diagnostic")
    elif fault in ("failed", "incomplete"):
        response.status = fault
    elif fault == "partial_message":
        message.status = "incomplete"
    elif fault == "refusal":
        message.content.append(ResponseOutputRefusal(type="refusal", refusal="private diagnostic"))
    elif fault == "empty":
        response.output = []
    elif fault == "invalid_envelope":
        response.output = None
    elif fault == "blank":
        message.content[0].text = "  "
    elif fault == "malformed":
        message.content[0].text = "private diagnostic"
    elif fault == "missing":
        message.content[0].text = '{"summary":"private diagnostic"}'
    elif fault == "delegated":
        result = json.loads(response.output_text)
        result["source_field_ids"].append("canvas")
        message.content[0].text = json.dumps(result)

    with pytest.raises(TransformError) as caught:
        transform(source, client)
    client.responses.create.assert_called_once()
    error = caught.value
    assert error.code == str(error) == code
    assert "private diagnostic" not in repr(error.metrics)
    assert error.metrics.elapsed_seconds >= 0
    if fault == "api":
        assert error.metrics.usage is None and error.metrics.response_id is None
    else:
        assert error.metrics.usage["total_tokens"] == 150


def test_oversize_before_request(client: Mock, source: Handover) -> None:
    next(r for r in source.specifications if r.field_id == "cut").field_label = "é" * 16384
    with pytest.raises(InputError) as error:
        transform(source, client)
    assert error.value.code == "PROJECTION_TOO_LARGE"
    client.responses.create.assert_not_called()


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[OpenAI, Mock]]:
    """Exercise SDK serialization and decoding without ambient settings or sockets."""
    monkeypatch.setattr(os, "environ", {})
    handler = Mock()
    http = DefaultHttpxClient(transport=httpx2.MockTransport(handler), trust_env=False)
    with OpenAI(api_key="synthetic", base_url="https://mock.invalid/v1", http_client=http) as client:
        yield client, handler


@pytest.mark.parametrize("status", [307, 308, 429, 500])
def test_sdk_no_replay(sdk: tuple[OpenAI, Mock], source: Handover, status: int) -> None:
    client, handler = sdk
    handler.side_effect = [
        httpx2.Response(status, headers={"location": "/replayed"}),
        httpx2.Response(500),
    ]
    with pytest.raises(TransformError) as caught:
        transform(source, client)
    assert caught.value.code == "LLM_API_ERROR"
    handler.assert_called_once()
    request, = handler.call_args.args
    assert request.method == "POST" and request.url.path == "/v1/responses"
    assert request.extensions["timeout"] == dict.fromkeys(("connect", "read", "write", "pool"), 30)
    body = json.loads(request.content)
    assert body["model"] == "gpt-6-luna" and body["store"] is False
    assert body["max_output_tokens"] == 600
    assert body["input"] == json.dumps(selected_preferences(source), ensure_ascii=False, separators=(",", ":"))
    fmt = body["text"]["format"]
    assert fmt["strict"] is True and fmt["type"] == "json_schema"
    assert fmt["schema"] == Summary.model_json_schema()


@pytest.mark.parametrize("body", [b'{"private diagnostic":', b'\xffprivate diagnostic'])
def test_sdk_bad_envelope(sdk: tuple[OpenAI, Mock], source: Handover, body: bytes) -> None:
    client, handler = sdk
    handler.return_value = httpx2.Response(200, headers={"content-type": "application/json"}, content=body)
    with pytest.raises(TransformError) as caught:
        transform(source, client)
    handler.assert_called_once()
    error = caught.value
    assert str(error) == error.code == "LLM_INVALID_RESPONSE"
    assert error.metrics.elapsed_seconds >= 0 and error.metrics.usage is None
    assert "private diagnostic" not in repr(error.metrics)
    assert error.__suppress_context__


@pytest.mark.parametrize("bad_count", [True, False, -1, 1.5, "13", "private diagnostic"])
def test_sdk_optional_metadata(sdk: tuple[OpenAI, Mock], source: Handover,
                               response: Response, bad_count: object) -> None:
    client, handler = sdk
    data = response.model_dump()
    data.update(model="private diagnostic", id="resp_mock\nprivate diagnostic",
                usage={"input_tokens": bad_count, "output_tokens": 0, "total_tokens": 13})
    handler.return_value = httpx2.Response(200, json=data)
    _, metrics = transform(source, client)
    handler.assert_called_once()
    assert metrics.model is None and metrics.response_id is None
    assert metrics.usage == {"input_tokens": None, "output_tokens": 0, "total_tokens": 13}


def test_sdk_invalid_summary_metadata(sdk: tuple[OpenAI, Mock], source: Handover,
                                      response: Response) -> None:
    client, handler = sdk
    data = response.model_dump()
    data["output"][0]["content"][0]["text"] = "invalid"
    data.update(model="x" * 500, id="https://mock.invalid", usage={"total_tokens": True})
    handler.return_value = httpx2.Response(200, json=data)
    with pytest.raises(TransformError) as caught:
        transform(source, client)
    handler.assert_called_once()
    assert caught.value.code == "LLM_INVALID_JSON"
    metrics = caught.value.metrics
    assert metrics.model is None and metrics.response_id is None
    assert metrics.usage is None
