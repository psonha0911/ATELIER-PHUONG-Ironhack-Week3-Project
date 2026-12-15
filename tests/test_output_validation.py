import json
from pathlib import Path

import pytest

from src.input_validation import load_handover
from src.output_validation import (
    MOCK_TARGET, PayloadError, build_payload, content_hash, validate_payload,
)


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_bytes())


def test_illustrative_request_and_invalid_fixture() -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    result = example("llm_response_illustrative")
    payload = build_payload(source, result, MOCK_TARGET)
    assert payload == example("notion_request_illustrative")
    validate_payload(payload, source, result, MOCK_TARGET)
    with pytest.raises(PayloadError):
        validate_payload(example("notion_request_invalid"), source, result, MOCK_TARGET)


def test_two_piece_preserves_rows_and_groups() -> None:
    source = load_handover(EXAMPLES / "two-piece.json")
    result = {"summary": "Two-piece lounge suit.", "source_field_ids": ["cut", "type", "lower", "pieces"]}
    payload = build_payload(source, result, MOCK_TARGET)
    body = payload["markdown"]
    assert "Two-piece suit" in payload["properties"]["Name"]["title"][0]["text"]["content"]
    assert "Waistcoat /" not in body
    assert "## Delegated decisions — tailor to decide\nNone" in body
    selected, remainder = body.split("## Suggested defaults")
    suggested, _ = remainder.split("## Delegated decisions")
    for row in source.specifications:
        group = selected if row.status == "selected" else suggested
        assert group.count(f"({row.field_id}):") == 1
        assert body.count(f"({row.field_id}):") == 1
    assert source.model_dump() == example("two-piece")


def test_hash_ignores_row_order_and_design_id_but_preserves_option_order() -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    original = content_hash(source)
    source.specifications.reverse()
    source.design_id = MOCK_TARGET
    assert content_hash(source) == original
    use = next(row for row in source.specifications if row.field_id == "use")
    use.option_ids.reverse()
    use.option_labels.reverse()
    assert content_hash(source) != original


@pytest.mark.parametrize("change", [
    {"summary": " "}, {"summary": "\x00\u200b"}, {"summary": "x" * 1201},
    {"summary": None}, {"extra": True},
    {"source_field_ids": ["cut"]}, {"source_field_ids": "cut"},
    {"source_field_ids": ["cut", "type", "lower", "pieces", "canvas"]},
    {"source_field_ids": ["cut", "type", "lower", "pieces", "cloth"]},
    {"source_field_ids": ["cut", "type", "lower", "pieces", "cut"]},
])
def test_reject_bad_mock_result(change: dict) -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    with pytest.raises(PayloadError):
        build_payload(source, example("llm_response_illustrative") | change, MOCK_TARGET)


def test_summary_cannot_add_commands_or_links() -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    result = example("llm_response_illustrative")
    result["summary"] = "# Heading\n- **bold** [link](https://example.org) <mention> @user | ~x~"
    body = build_payload(source, result, MOCK_TARGET)["markdown"]
    summary = body.splitlines()[1]
    assert summary == r"\# Heading - \*\*bold\*\* \[link\](https\://example.org) \<mention\> \@user \| \~x\~"
    assert body.splitlines()[2] == ""


@pytest.mark.parametrize("text,escaped", [
    ("/page", r"\/page"), ("1. example", r"1\. example"),
    ("    www.example.org", r"www\.example.org"),
    ("---", r"\---"), (" -- - -- ", r"\-- - --"), ("- - -", r"\- - -"),
    ("***", r"\*\*\*"), ("___", r"\_\_\_"),
    ("Single-breasted two-piece suit.", "Single-breasted two-piece suit."),
])
def test_summary_stays_plain_text(text: str, escaped: str) -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    result = example("llm_response_illustrative") | {"summary": text}
    assert build_payload(source, result, MOCK_TARGET)["markdown"].splitlines()[1] == escaped
