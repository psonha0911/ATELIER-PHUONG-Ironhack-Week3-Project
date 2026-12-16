"""Construct the reviewable Notion request from validated source facts."""

import hashlib
import json
from unicodedata import category
from uuid import UUID

from pydantic import ConfigDict, Field, ValidationError

from src.dossier import DossierLimitError, MAX_TEXT_UNITS, render_dossier, single_line, text_units
from src.input_validation import Handover, StrictModel, strict_json_loads


MOCK_TARGET = "00000000-0000-4000-8000-000000000001"
STATUS = "Awaiting tailor review"
MAX_PAYLOAD_BYTES = 128 * 1024


class PayloadError(ValueError):
    """A local rejection before any page creation attempt."""


class SummaryError(ValueError):
    """Expose only a stable error code for untrusted model output."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class Summary(StrictModel):
    model_config = ConfigDict(revalidate_instances="always")
    summary: str = Field(min_length=1, max_length=1200)
    source_field_ids: list[str] = Field(min_length=1, max_length=84)


def parse_summary_json(text: object, source: Handover) -> Summary:
    """Decode raw model text before validating its structure and references."""
    if not isinstance(text, str):
        raise SummaryError("LLM_INVALID_TYPE")
    try:
        result = strict_json_loads(text)
    except (ValueError, RecursionError):
        raise SummaryError("LLM_INVALID_JSON") from None
    return validate_summary(result, source)


def validate_summary(result: object, source: Handover) -> Summary:
    """Validate the summary independently of the destination and its formatting."""
    try:
        parsed = Summary.model_validate(result)
    except ValidationError as exc:
        error = exc.errors(include_input=False, include_url=False)[0]
        kind = error["type"]
        if kind == "missing":
            raise SummaryError("LLM_MISSING_FIELD") from None
        if kind == "extra_forbidden":
            raise SummaryError("LLM_EXTRA_FIELD") from None
        if kind.endswith("_type"):
            raise SummaryError("LLM_INVALID_TYPE") from None
        if error["loc"] == ("source_field_ids",):
            raise SummaryError("LLM_INVALID_SOURCE_REFERENCES") from None
        raise SummaryError("LLM_INVALID_SUMMARY") from None
    text = single_line(parsed.summary)
    if not text or any(category(c) == "Cs" for c in text):
        raise SummaryError("LLM_INVALID_SUMMARY")
    selected = {row.field_id for row in source.specifications if row.status == "selected"}
    refs = set(parsed.source_field_ids)
    required = {"cut", "type", "lower", "pieces"}
    if len(refs) != len(parsed.source_field_ids) or not required <= refs <= selected:
        raise SummaryError("LLM_INVALID_SOURCE_REFERENCES")
    return parsed


def normalize_uuid(value: str) -> str:
    if not isinstance(value, str):
        raise PayloadError("Invalid Notion UUID")
    try:
        target = str(UUID(value))
    except ValueError:
        raise PayloadError("Invalid Notion UUID") from None
    if value.lower() not in (target, target.replace("-", "")):
        raise PayloadError("Invalid Notion UUID")
    return target


def _encoded(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def content_hash(source: Handover) -> str:
    data = source.model_dump(exclude={"design_id"})
    data["specifications"].sort(key=lambda row: row["field_id"])
    return hashlib.sha256(_encoded(data)).hexdigest()


def _text(value: str) -> list[dict]:
    if not 1 <= text_units(value) <= MAX_TEXT_UNITS:
        raise PayloadError("Invalid Notion text length")
    return [{"type": "text", "text": {"content": value}}]


def build_payload(source: Handover, result: object, target: str) -> dict:
    """Build a deterministic page for review. The caller supplies a validated handover."""
    target = normalize_uuid(target)
    try:
        summary = validate_summary(result, source).summary
    except SummaryError:
        raise PayloadError("Invalid summary") from None
    digest = content_hash(source)
    try:
        markdown = render_dossier(source, summary, digest)
    except DossierLimitError as exc:
        raise PayloadError(str(exc)) from None
    pieces = next(row for row in source.specifications if row.field_id == "pieces")
    title = f"AP — {pieces.option_ids[0].capitalize()}-piece suit — {source.design_id[:8]}"
    payload = {
        "parent": {"type": "data_source_id", "data_source_id": target},
        "properties": {
            "Name": {"title": _text(title)},
            "Design ID": {"rich_text": _text(source.design_id)},
            "Content Hash": {"rich_text": _text(digest)},
            "Status": {"select": {"name": STATUS}},
        },
        "markdown": markdown,
        "markdown_version": "v2",
        "allow_async": False,
    }
    if len(_encoded(payload)) > MAX_PAYLOAD_BYTES:
        raise PayloadError("Page exceeds 128 KiB")
    return payload


def validate_payload(payload: dict, source: Handover, result: object, target: str) -> bytes:
    """Compare the exact wire representation to a fresh build, including JSON types."""
    expected = build_payload(source, result, target)
    try:
        body = _encoded(payload)
    except (TypeError, ValueError, RecursionError):
        raise PayloadError("Malformed page JSON") from None
    if len(body) > MAX_PAYLOAD_BYTES or body != _encoded(expected):
        raise PayloadError("Page differs from validated source, summary or destination")
    return body
