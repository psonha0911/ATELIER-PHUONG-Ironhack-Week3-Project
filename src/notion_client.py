"""Injected Notion transport. Only read-only preflight may retry."""

import random
import re
import time
from collections.abc import Callable
from typing import Literal
from urllib.parse import unquote_to_bytes, urlsplit

import requests

from src.input_validation import Handover
from src.output_validation import MOCK_TARGET, STATUS, PayloadError, normalize_uuid, validate_payload


BASE_URL = "https://api.notion.com/v1"
PROPERTY_TYPES = (
    ("Name", "title"), ("Design ID", "rich_text"), ("Content Hash", "rich_text"), ("Status", "select"),
)
FAILED = "DESTINATION_FAILED"
UNCERTAIN = "DESTINATION_UNCERTAIN"
MAX_RETRY_AFTER = 9_999_999_999
RetryAfter = int | Literal["invalid"] | None


class DestinationError(Exception):
    """Expose only the outcome and safe response metadata."""

    def __init__(self, code: str, reason: str, status: int | None = None,
                 retry_after: RetryAfter = None) -> None:
        self.code = code
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"{code}: {reason}")


def _retry_after(reply: requests.Response) -> RetryAfter:
    """Keep absent, valid, and unparseable server delays distinct without retaining raw text."""
    value = reply.headers.get("Retry-After")
    if value is None:
        return None
    value = value.strip(" \t")
    if not re.fullmatch(r"[0-9]+", value):
        return "invalid"
    digits = value.lstrip("0") or "0"
    if len(digits) > len(str(MAX_RETRY_AFTER)):
        return "invalid"
    return int(digits)


def _check_schema(data: dict, target: str) -> None:
    if data["object"] != "data_source" or normalize_uuid(data["id"]) != target:
        raise ValueError
    props = data["properties"]
    if not isinstance(props, dict) or props.keys() != dict(PROPERTY_TYPES).keys():
        raise ValueError
    if any(props[name]["type"] != kind for name, kind in PROPERTY_TYPES):
        raise ValueError
    options = props["Status"]["select"]["options"]
    if not isinstance(options, list) or not any(option["name"] == STATUS for option in options):
        raise ValueError


def _page_url(value: str) -> str:
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        raise ValueError
    if re.search(r"%(?![0-9a-fA-F]{2})", value):
        raise ValueError
    # Validate literal and percent-encoded Unicode without rewriting the receipt.
    unquote_to_bytes(value).decode("utf-8")
    parts = urlsplit(value)
    host = r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*notion\.(?:so|site|com)"
    if parts.scheme != "https" or not re.fullmatch(host, parts.netloc.lower()) or not parts.path.strip("/"):
        raise ValueError
    return value


def _property_value(prop: dict, kind: str) -> str:
    if kind == "select":
        return prop["select"]["name"]
    fragments = prop[kind]
    if not isinstance(fragments, list) or any(item["type"] != "text" for item in fragments):
        raise ValueError
    return "".join(item["text"]["content"] for item in fragments)


def page_url_for_storage(value: str) -> str:
    """Keep the validated Notion page path and omit transient URL components."""
    return _page_url(value).split("#", 1)[0].split("?", 1)[0]


def validate_receipt(data: dict, payload: dict) -> dict[str, str]:
    """Verify the receipt against the submitted page and retain only delivery facts."""
    parent = data["parent"]
    target = payload["parent"]["data_source_id"]
    if data["object"] != "page" or parent["type"] != "data_source_id":
        raise ValueError
    if normalize_uuid(parent["data_source_id"]) != target:
        raise ValueError
    values = {}
    for name, kind in PROPERTY_TYPES:
        prop = data["properties"][name]
        if prop["type"] != kind:
            raise ValueError
        actual = _property_value(prop, kind)
        expected = _property_value(payload["properties"][name], kind)
        if name == "Design ID":
            actual = normalize_uuid(actual)
        if actual != expected:
            raise ValueError
        values[name] = actual
    return {
        "page_id": normalize_uuid(data["id"]), "url": _page_url(data["url"]),
        "data_source_id": target, "design_id": values["Design ID"],
        "content_hash": values["Content Hash"], "status": values["Status"],
    }


class NotionClient:
    """Use a dedicated requests session for live calls or a fake transport for mocks."""

    def __init__(self, http: requests.Session, target: str, *, token: str | None = None,
                 allow_live_write: bool = False, sleep: Callable[[float], None] = time.sleep) -> None:
        self.target = normalize_uuid(target)
        self._live = token is not None
        self._allow_live_write = allow_live_write is True
        self._preflight_ok = False
        self._http = http
        self._sleep = sleep
        self._headers = {"Notion-Version": "2026-12-01", "Content-Type": "application/json"}
        if token is None:
            if self.target != MOCK_TARGET or isinstance(http, requests.Session):
                raise PayloadError("Mock mode requires a fake transport and reserved target")
        else:
            if not token.strip() or self.target == MOCK_TARGET:
                raise PayloadError("Invalid live Notion configuration")
            self._headers["Authorization"] = f"Bearer {token}"
            if isinstance(http, requests.Session):
                # Disable ambient credentials and refuse transports that can replay writes.
                http.trust_env = False
                for path in ("/pages", f"/data_sources/{self.target}"):
                    if http.get_adapter(BASE_URL + path).max_retries.total != 0:
                        raise PayloadError("HTTP retries must be disabled")

    def _read_schema(self, url: str) -> requests.Response | None:
        try:
            return self._http.get(url, headers=self._headers, timeout=(5, 30), allow_redirects=False)
        except (requests.ConnectionError, requests.Timeout):
            return None
        except requests.RequestException:
            raise DestinationError(FAILED, "Preflight request failed") from None

    def preflight(self) -> None:
        """Verify destination schema, with one bounded retry for transient reads."""
        self._preflight_ok = False
        url = f"{BASE_URL}/data_sources/{self.target}"
        for attempt in range(2):
            reply = self._read_schema(url)
            status = reply.status_code if reply is not None else None
            if reply is not None and status == 200:
                try:
                    _check_schema(reply.json(), self.target)
                except (KeyError, TypeError, ValueError, RecursionError):
                    raise DestinationError(FAILED, "Invalid data source schema", status) from None
                self._preflight_ok = True
                return
            if status is not None and status != 429 and not 500 <= status < 600:
                raise DestinationError(FAILED, "Preflight rejected", status)
            retry_after = _retry_after(reply) if reply is not None else None
            if attempt or (type(retry_after) is int and retry_after > 10) or retry_after == "invalid":
                raise DestinationError(FAILED, "Preflight unavailable", status, retry_after)
            backoff = 0.5 * 2**attempt + random.uniform(0, 0.25)
            self._sleep(max(backoff, retry_after if type(retry_after) is int else 0))

    @property
    def ready_to_write(self) -> bool:
        return not self._live or (self._allow_live_write and self._preflight_ok)

    def create_page(self, payload: dict, source: Handover, result: object, *,
                    confirmed: bool, reserved: bool) -> dict[str, str]:
        """Create one page when the caller provides approval and a reservation."""
        if not self.ready_to_write:
            raise PayloadError("Live page creation is disabled without write opt-in and successful preflight")
        if confirmed is not True or reserved is not True:
            raise PayloadError("Confirmation and reservation required")
        body = validate_payload(payload, source, result, self.target)
        try:
            reply = self._http.post(
                BASE_URL + "/pages", data=body, headers=self._headers,
                timeout=(5, 30), allow_redirects=False,
            )
        except requests.RequestException:
            raise DestinationError(UNCERTAIN, "Write outcome unknown") from None

        status = reply.status_code
        if status in (400, 401, 403, 404, 429):
            delay = _retry_after(reply) if status == 429 else None
            reason = "Page rejected" if delay != "invalid" else "Invalid Retry-After"
            raise DestinationError(FAILED, reason, status, delay)
        if status != 200:
            raise DestinationError(UNCERTAIN, "Unexpected write response", status)
        try:
            return validate_receipt(reply.json(), payload)
        except (KeyError, TypeError, ValueError, RecursionError):
            raise DestinationError(UNCERTAIN, "Invalid page receipt", status) from None
