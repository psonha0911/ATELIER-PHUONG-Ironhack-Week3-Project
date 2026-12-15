"""Construct the reviewable Notion request from validated source facts."""

import hashlib
import json
import re
from unicodedata import category
from uuid import UUID

from pydantic import ConfigDict, Field, ValidationError

from src.input_validation import Handover, Specification, StrictModel, strict_json_loads


MOCK_TARGET = "00000000-0000-4000-8000-000000000001"
STATUS = "Awaiting tailor review"
MAX_PAYLOAD_BYTES = 128 * 1024
GROUPS = (
    ("selected", "Selected customer preferences"),
    ("suggested", "Suggested defaults — not approved"),
    ("delegated", "Delegated decisions — tailor to decide"),
)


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
    text = _single_line(parsed.summary)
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


def _single_line(text: str) -> str:
    return "".join(" " if category(c) in {"Cc", "Cf", "Zl", "Zp"} else c for c in text).strip()


def _plain(text: str) -> str:
    # Keep untrusted values on one line and prevent Markdown or Notion commands.
    line = re.sub(r"([\\*_\x60~\[\]<>#@|{}!$:^=])", r"\\\1", _single_line(text))
    line = re.sub(r"(?i)\b(www)\.", r"\1\\.", line)
    if re.fullmatch(r"-(?: *-){2,}", line):
        return "\\" + line
    line = re.sub(r"^(\d+)([.)])(?=\s|$)", r"\1\\\2", line)
    return re.sub(r"^(/|[-+](?=\s|$))", r"\\\1", line)


def _bullet(row: Specification) -> str:
    label = f"{_plain(row.section)} / {_plain(row.field_label)} ({_plain(row.field_id)})"
    choices = "; ".join(
        f"{_plain(text)} [{_plain(key)}]"
        for key, text in zip(row.option_ids, row.option_labels, strict=True)
    )
    return f"- {label}: {choices or 'Tailor to decide'}"


def _markdown(source: Handover, summary: str, digest: str) -> str:
    sections = [f"## AI-generated summary — for review\n{_plain(summary)}"]
    for status, title in GROUPS:
        rows = [_bullet(row) for row in source.specifications if row.status == status]
        sections.append(f"## {title}\n" + ("\n".join(rows) or "None"))
    sections.append(
        "## Traceability\n"
        f"- Source design ID: {source.design_id}\n"
        f"- Source schema version: {source.schema_version}\n"
        f"- Rules revision: {source.rules_revision}\n"
        f"- Content hash: {digest}"
    )
    sections.append(
        "Not a manufacturing authorization. Physical measurements and fitting "
        "require professional confirmation."
    )
    return "\n\n".join(sections)


def _text(value: str) -> list[dict]:
    if not 1 <= len(value) <= 2000:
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
        "markdown": _markdown(source, summary, digest),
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
