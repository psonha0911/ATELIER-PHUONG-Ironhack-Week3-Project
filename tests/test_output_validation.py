import json
import re
from pathlib import Path

import pytest

from src.dossier import ADVISORY_TITLE, APPENDIX_TITLE, TOGGLE_OPEN, field_label
from src.input_validation import load_handover
from src.output_validation import (
    MOCK_TARGET, PayloadError, SummaryError, build_payload, content_hash, parse_summary_json,
    validate_payload, validate_summary,
)


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_bytes())


def advisory_text(body: str) -> str:
    return body.split(f"## {ADVISORY_TITLE}\n\n", 1)[1].split("\n\n## Selected customer preferences", 1)[0]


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
    assert "### Waistcoat" not in body
    assert "## Delegated decisions — tailor to decide\n\n0 specifications" in body
    _, human = body.split("## Selected customer preferences", 1)
    selected, remainder = human.split("## Suggested defaults", 1)
    suggested, _ = remainder.split("## Delegated decisions", 1)
    for row in source.specifications:
        group = selected if row.status == "selected" else suggested
        assert group.count(f"| **{field_label(row.field_id, row.field_label)}** |") == 1
    appendix = body.split(f"{TOGGLE_OPEN}\n{APPENDIX_TITLE}", 1)[1].split("</toggle>", 1)[0]
    original_rows = [row for chunk in re.findall(r"```json\n(.*?)\n```", appendix, flags=re.S)
                     for row in json.loads(chunk)]
    assert original_rows == source.model_dump()["specifications"]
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


@pytest.mark.parametrize("raw,code", [
    (None, "LLM_INVALID_TYPE"),
    ("plain prose", "LLM_INVALID_JSON"),
    ('{"summary":"A","summary":"B"}', "LLM_INVALID_JSON"),
    ('{"summary":NaN}', "LLM_INVALID_JSON"),
    ('{"summary":"A suit."}', "LLM_MISSING_FIELD"),
    ('{"source_field_ids":[]}', "LLM_MISSING_FIELD"),
    ("[]", "LLM_INVALID_TYPE"),
])
def test_summary_json_errors(raw: str | None, code: str) -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    with pytest.raises(SummaryError) as error:
        parse_summary_json(raw, source)
    assert error.value.code == code


@pytest.mark.parametrize("change,code", [
    ({"summary": None}, "LLM_INVALID_TYPE"),
    ({"summary": "  "}, "LLM_INVALID_SUMMARY"),
    ({"summary": "x" * 1201}, "LLM_INVALID_SUMMARY"),
    ({"extra": True}, "LLM_EXTRA_FIELD"),
    ({"source_field_ids": "cut"}, "LLM_INVALID_TYPE"),
    ({"source_field_ids": [False]}, "LLM_INVALID_TYPE"),
    ({"source_field_ids": []}, "LLM_INVALID_SOURCE_REFERENCES"),
    ({"source_field_ids": ["cut"]}, "LLM_INVALID_SOURCE_REFERENCES"),
    *[({"source_field_ids": ["cut", "type", "lower", "pieces", field]}, "LLM_INVALID_SOURCE_REFERENCES")
      for field in ("cut", "canvas", "cloth", "unknown")],
])
def test_independent_summary_errors(change: dict, code: str) -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    with pytest.raises(SummaryError) as error:
        validate_summary(example("llm_response_illustrative") | change, source)
    assert error.value.code == code


def test_validation_keeps_unescaped_summary() -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    result = example("llm_response_illustrative") | {"summary": "A *suit*."}
    parsed = parse_summary_json(json.dumps(result), source)
    assert parsed.model_dump() == result
    assert build_payload(source, parsed, MOCK_TARGET) == build_payload(source, result, MOCK_TARGET)
    parsed.source_field_ids.append("canvas")
    with pytest.raises(PayloadError):
        build_payload(source, parsed, MOCK_TARGET)


def test_summary_cannot_add_commands_or_links() -> None:
    source = load_handover(EXAMPLES / "three-piece.json")
    result = example("llm_response_illustrative")
    result["summary"] = "# Heading\n- **bold** [link](https://example.org) <mention> @user | ~x~"
    body = build_payload(source, result, MOCK_TARGET)["markdown"]
    summary = advisory_text(body)
    assert summary == r"\# Heading - \*\*bold\*\* \[link\](https\://example.org) \<mention\> \@user \| \~x\~"
    assert f"{summary}\n\n## Selected customer preferences" in body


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
    assert advisory_text(build_payload(source, result, MOCK_TARGET)["markdown"]) == escaped
