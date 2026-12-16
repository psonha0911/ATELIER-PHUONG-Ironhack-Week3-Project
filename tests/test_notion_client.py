import json
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from src.input_validation import load_handover
from src.notion_client import DestinationError, NotionClient
from src.output_validation import MOCK_TARGET, PayloadError


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_bytes())


def response(status: int, body: object = None, delay: str | None = None) -> Mock:
    reply = Mock(status_code=status, headers={} if delay is None else {"Retry-After": delay})
    reply.json.return_value = body
    return reply


def schema() -> dict:
    return {
        "object": "data_source", "id": MOCK_TARGET.replace("-", ""),
        "properties": {
            "Name": {"type": "title"}, "Design ID": {"type": "rich_text"},
            "Content Hash": {"type": "rich_text"},
            "Status": {"type": "select", "select": {"options": [{"name": "Awaiting tailor review"}]}},
        },
    }


@pytest.fixture
def http() -> Mock:
    return Mock(spec_set=["get", "post"])


@pytest.fixture
def client(http: Mock) -> NotionClient:
    return NotionClient(http, MOCK_TARGET, sleep=Mock())


@pytest.fixture
def page() -> dict:
    return dict(
        payload=example("notion_request_illustrative"),
        source=load_handover(EXAMPLES / "three-piece.json"),
        result=example("llm_response_illustrative"),
        confirmed=True, reserved=True,
    )


def test_live_rejects_reserved_or_invalid_target(http: Mock) -> None:
    for target in (MOCK_TARGET.replace("-", ""), "bad"):
        with pytest.raises(PayloadError):
            NotionClient(http, target, token="synthetic")
    assert not http.mock_calls


def test_transport_safety() -> None:
    session = Mock(spec=requests.Session)
    with pytest.raises(PayloadError):
        NotionClient(session, MOCK_TARGET)
    session.get_adapter.return_value.max_retries.total = 2
    with pytest.raises(PayloadError):
        NotionClient(session, "12345678-1234-4234-8234-123456789abc", token="synthetic")
    session.get.assert_not_called()
    session.post.assert_not_called()


def test_live_write_blocked_even_after_preflight(http: Mock, page: dict) -> None:
    target = "12345678-1234-4234-8234-123456789abc"
    http.get.return_value = response(200, schema() | {"id": target})
    client = NotionClient(http, target, token="synthetic")
    client.preflight()
    page["payload"]["parent"]["data_source_id"] = target
    with pytest.raises(PayloadError, match="Live page creation is disabled"):
        client.create_page(**page)
    http.get.assert_called_once()
    http.post.assert_not_called()


def test_live_write_opt_in_still_requires_successful_preflight(http: Mock, page: dict) -> None:
    target = "12345678-1234-4234-8234-123456789abc"
    client = NotionClient(http, target, token="synthetic", allow_live_write=True)
    with pytest.raises(PayloadError, match="successful preflight"):
        client.create_page(**page)
    http.get.return_value = response(403)
    with pytest.raises(DestinationError):
        client.preflight()
    with pytest.raises(PayloadError, match="successful preflight"):
        client.create_page(**page)
    http.post.assert_not_called()


def test_preflight_read_only(http: Mock) -> None:
    target = "12345678-1234-4234-8234-123456789abc"
    http.get.return_value = response(200, schema() | {"id": target.upper()})
    NotionClient(http, target, token="synthetic").preflight()
    http.get.assert_called_once_with(
        "https://api.notion.com/v1/data_sources/" + target,
        headers={"Authorization": "Bearer synthetic", "Notion-Version": "2026-12-01",
                 "Content-Type": "application/json"},
        timeout=(5, 30), allow_redirects=False,
    )
    http.post.assert_not_called()


@pytest.mark.parametrize("fault", ["id", "object", "type", "option", "missing", "extra", "json"])
def test_preflight_fails_closed(client: NotionClient, http: Mock, fault: str) -> None:
    data = schema()
    props = data["properties"]
    if fault in {"id", "object"}:
        data[fault] = "wrong"
    elif fault == "type":
        props["Name"]["type"] = "rich_text"
    elif fault == "option":
        props["Status"]["select"]["options"] = []
    elif fault == "missing":
        del props["Design ID"]
    elif fault == "extra":
        props["Other"] = {"type": "number"}
    http.get.return_value = response(200, data)
    if fault == "json":
        http.get.return_value.json.side_effect = ValueError("untrusted")
    with pytest.raises(DestinationError, match="DESTINATION_FAILED"):
        client.preflight()
    http.get.assert_called_once()
    http.post.assert_not_called()


@pytest.mark.parametrize("status,delay", [(401, None), (403, None), (404, None), (302, None),
                                         (429, "11"), (429, "invalid"), (429, "00000000060"),
                                         (429, "99999999999"), (429, "100000000000")])
def test_no_preflight_retry(http: Mock, client: NotionClient, status: int, delay: str | None) -> None:
    http.get.return_value = response(status, delay=delay)
    with pytest.raises(DestinationError, match="DESTINATION_FAILED"):
        client.preflight()
    http.get.assert_called_once()


@pytest.mark.parametrize("delay,expected", [
    (None, None), ("0", 0), ("00000000060", 60), ("2147483647", 2147483647),
    ("9999999999", 9999999999), ("10000000000", "invalid"),
    ("synthetic malformed value", "invalid"), ("100000000000", "invalid"), ("9" * 5000, "invalid"),
])
def test_post_retry_after_is_normalized_and_safe(http: Mock, client: NotionClient,
                                                 page: dict, delay: str | None, expected: object) -> None:
    http.post.return_value = response(429, delay=delay)
    with pytest.raises(DestinationError) as caught:
        client.create_page(**page)
    assert caught.value.status == 429
    assert caught.value.retry_after == expected
    if expected == "invalid":
        assert delay not in str(caught.value)
    assert caught.value.code == "DESTINATION_FAILED"
    http.post.assert_called_once()


@pytest.mark.parametrize("first", [requests.Timeout(), requests.ConnectionError(), response(503),
                                  response(429, delay="3"), response(429, delay="00000000003")])
def test_one_preflight_retry(http: Mock, first: object) -> None:
    sleep = Mock()
    http.get.side_effect = [first, response(200, schema())]
    NotionClient(http, MOCK_TARGET, sleep=sleep).preflight()
    assert http.get.call_count == 2
    sleep.assert_called_once()
    delay = sleep.call_args.args[0]
    assert 0 < delay <= 10
    if isinstance(first, Mock) and first.status_code == 429:
        assert delay >= 3


def test_preflight_retry_exhausted(http: Mock, client: NotionClient) -> None:
    http.get.side_effect = requests.Timeout("untrusted")
    with pytest.raises(DestinationError) as error:
        client.preflight()
    assert "untrusted" not in str(error.value)
    assert http.get.call_count == 2


def test_create_one_page(client: NotionClient, http: Mock, page: dict) -> None:
    data = example("notion_response_mock")
    data["parent"]["data_source_id"] = MOCK_TARGET.replace("-", "")
    data["extra"] = "discard"
    http.post.return_value = response(200, data)
    receipt = client.create_page(**page)
    http.post.assert_called_once()
    args, kwargs = http.post.call_args
    assert args == ("https://api.notion.com/v1/pages",)
    assert kwargs["timeout"] == (5, 30) and kwargs["allow_redirects"] is False
    assert kwargs["headers"]["Notion-Version"] == "2026-12-01"
    assert json.loads(kwargs["data"]) == page["payload"]
    assert receipt == {
        "page_id": data["id"], "url": data["url"], "design_id": page["source"].design_id,
        "content_hash": data["properties"]["Content Hash"]["rich_text"][0]["text"]["content"],
        "status": "Awaiting tailor review", "data_source_id": MOCK_TARGET,
    }


def test_receipt_allows_metadata_and_compact_uuids(client: NotionClient, http: Mock, page: dict) -> None:
    data = example("notion_response_mock")
    data["properties"]["Name"]["id"] = "title"
    data["properties"]["Design ID"]["rich_text"][0]["text"]["content"] = (
        page["source"].design_id.replace("-", "").upper()
    )
    data["url"] = "https://demo.notion.site/caf%C3%A9%20suit"
    http.post.return_value = response(200, data)
    assert client.create_page(**page)["design_id"] == page["source"].design_id


@pytest.mark.parametrize("body", [None, [], {}, {"parent": None, "object": "page"}])
def test_incomplete_receipt(client: NotionClient, http: Mock, page: dict, body: object) -> None:
    http.post.return_value = response(200, body)
    with pytest.raises(DestinationError, match="DESTINATION_UNCERTAIN"):
        client.create_page(**page)
    http.post.assert_called_once()


@pytest.mark.parametrize("fault", [
    "confirmed", "reserved", "parent", "status", "type", "missing", "extra", "async",
    "empty", "oversize", "trace", "row", "reference",
])
def test_invalid_write_never_sent(client: NotionClient, http: Mock, page: dict, fault: str) -> None:
    payload = page["payload"]
    props = payload["properties"]
    if fault in ("confirmed", "reserved"):
        page[fault] = False
    elif fault == "parent":
        payload["parent"]["data_source_id"] = page["source"].design_id
    elif fault == "status":
        props["Status"]["select"]["name"] = "Approved"
    elif fault == "type":
        props["Name"] = props["Design ID"]
    elif fault == "missing":
        page["payload"] = example("notion_request_invalid")
    elif fault == "extra":
        payload["template"] = {}
    elif fault == "async":
        payload["allow_async"] = 0
    elif fault == "empty":
        payload["markdown"] = ""
    elif fault == "oversize":
        payload["markdown"] = "é" * 65537
    elif fault == "trace":
        payload["markdown"] = payload["markdown"].split('<toggle heading="h2">\nTechnical traceability')[0]
    elif fault == "row":
        payload["markdown"] = payload["markdown"].replace('"field_id":"canvas",', "", 1)
    elif fault == "reference":
        page["result"]["source_field_ids"].append("canvas")
    with pytest.raises(PayloadError):
        client.create_page(**page)
    http.post.assert_not_called()


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429])
def test_explicit_failure(http: Mock, client: NotionClient, page: dict, status: int) -> None:
    http.post.return_value = response(status, delay="15" if status == 429 else None)
    with pytest.raises(DestinationError) as error:
        client.create_page(**page)
    assert error.value.code == "DESTINATION_FAILED"
    assert error.value.status == status
    assert error.value.retry_after == (15 if status == 429 else None)
    http.post.assert_called_once()


@pytest.mark.parametrize("failure", [requests.Timeout("private"), requests.ConnectionError("private"),
                                    response(409), response(500), response(503), response(302), response(202)])
def test_ambiguous_write(http: Mock, client: NotionClient, page: dict, failure: object) -> None:
    http.post.side_effect = [failure]
    with pytest.raises(DestinationError, match="DESTINATION_UNCERTAIN") as error:
        client.create_page(**page)
    assert "private" not in str(error.value)
    http.post.assert_called_once()


@pytest.mark.parametrize("fault", [
    "json", "object", "id", "parent", "Name", "Design ID", "Content Hash", "Status",
    "https://notion.so.invalid/path", "https://user@notion.so/path", "http://notion.so/path",
    "https://notion.so", "https://[invalid", "https://.notion.com/path",
    "https://notion.so/page%", "https://notion.so/page%2", "https://notion.so/%zz",
    "https://notion.so/\ud800", "https://notion.so/%ED%A0%80",
])
def test_bad_receipt_is_uncertain(http: Mock, client: NotionClient, page: dict, fault: str) -> None:
    data = example("notion_response_mock")
    if fault in {"object", "id"}:
        data[fault] = "wrong"
    elif fault == "parent":
        data["parent"]["data_source_id"] = data["id"]
    elif fault in data["properties"]:
        prop = data["properties"][fault]
        if fault == "Status":
            prop["select"]["name"] = "Approved"
        else:
            prop[prop["type"]][0]["text"]["content"] = "wrong"
    elif fault.startswith("http"):
        data["url"] = fault
    http.post.return_value = response(200, data)
    if fault == "json":
        http.post.return_value.json.side_effect = ValueError("untrusted")
    with pytest.raises(DestinationError, match="DESTINATION_UNCERTAIN"):
        client.create_page(**page)
    http.post.assert_called_once()
