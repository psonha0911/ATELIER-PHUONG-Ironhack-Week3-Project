import json
import re
from pathlib import Path

import pytest

from src.dossier import FIELD_LABELS, field_label
from src.input_validation import CATALOG_PATH, InputError, load_handover, load_handover_bytes
from src.output_validation import MOCK_TARGET, build_payload, content_hash, validate_payload

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
REQUIRED = ["cut", "type", "lower", "pieces"]
SUMMARY = {"summary": "Advisory text.", "source_field_ids": REQUIRED}


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_bytes())


def original_records(markdown):
    appendix = markdown.split('Original technical specification records (', 1)[1].split("</toggle>", 1)[0]
    return [row for chunk in re.findall(r"```json\n(.*?)\n```", appendix, flags=re.S)
            for row in json.loads(chunk)]


def human_body(markdown):
    return markdown.split('<toggle heading="h2">', 1)[0]


def catalog_fields():
    return json.loads(CATALOG_PATH.read_bytes())["fields"]


def catalog_row(key, options, status="selected", *, vest_context="single"):
    entry = catalog_fields()[key]
    labels = [entry["options"][option] for option in options]
    if key == "vestCount":
        labels = [label[vest_context] for label in labels]
    return dict(field_id=key, field_label=entry["field_label"], section=entry["section"],
                status=status, option_ids=options, option_labels=labels)


def validate_fixture(data):
    return load_handover_bytes(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def summer_fixture():
    source = example("two-piece")
    rows = {row["field_id"]: row for row in source["specifications"]}
    rows.pop("frequency")
    for key, chosen in {"use": ["summer", "guest"], "cloth": ["linen"], "color": ["tan"], "shade": ["pale"]}.items():
        rows[key] = catalog_row(key, chosen)
    rows["canvas"] = catalog_row("canvas", [], "delegated")
    source["specifications"] = list(rows.values())
    return validate_fixture(source)


def maximal_fixture(dense=False):
    fields = catalog_fields()
    source = example("three-piece")
    values = {"cut": ["men"], "type": ["lounge"], "lower": ["pants"], "pieces": ["three"]}
    for key in ("use", "style"):
        values[key] = [option for option in fields[key]["options"] if option != "explore"]
    for key, item in fields.items():
        values.setdefault(key, [max(item["options"], key=lambda option: len(str(item["options"][option])))])
    statuses = ("selected", "suggested") if dense else ("selected", "suggested", "delegated")
    orders = iter(statuses * len(fields))
    source["specifications"] = []
    for key in fields:
        status = next(orders)
        if key in REQUIRED or key in ("vest", "vestCount", "use", "style"):
            status = "selected"
        if key == "breast":
            status = "delegated"  # Permits both button fields in the current validator.
        if key == "pleat":
            values[key] = ["one"]
        if key == "vest":
            values[key] = ["single"]
        source["specifications"].append(catalog_row(key, values[key] if status != "delegated" else [], status))
    return validate_fixture(source)


def test_all_catalog_fields_have_a_label_with_safe_fallback():
    fields = catalog_fields()
    assert set(FIELD_LABELS) == set(fields)
    assert all(field_label(key, entry["field_label"]) for key, entry in fields.items())
    assert field_label("buttons", fields["buttons"]["field_label"]) == "Button type"
    assert field_label("band", fields["band"]["field_label"]) == "Waistband fastening"
    assert field_label("unknown_presentation_key", "Original wording") == "Original wording"


@pytest.mark.parametrize("name,count", [("two-piece", 66), ("three-piece", 78), ("summer", 66)])
def test_dossier_order_primary_classifications_and_exact_appendix(name, count):
    source = summer_fixture() if name == "summer" else load_handover(EXAMPLES / f"{name}.json")
    payload = build_payload(source, SUMMARY, MOCK_TARGET)
    body = payload["markdown"]
    primary = human_body(body)
    headings = (
        "Consultation overview", "AI-generated advisory summary — for review",
        "Selected customer preferences", "Suggested defaults — not approved by customer",
        "Delegated decisions — tailor to decide", "Original technical specification records", "Technical traceability",
    )
    positions = [body.index(heading) for heading in headings]
    assert positions == sorted(positions)
    records = original_records(body)
    assert records == source.model_dump()["specifications"]
    assert len(records) == count
    assert "(breast):" not in primary and '"field_id"' not in primary and "[single]" not in primary
    assert "**Jacket closure**" in primary or name == "two-piece"
    assert body.endswith("measurements and fitting require professional confirmation.")
    assert payload["properties"]["Content Hash"]["rich_text"][0]["text"]["content"] == content_hash(source)
    validate_payload(payload, source, SUMMARY, MOCK_TARGET)


def test_summer_overview_shows_selected_fabric_shade_and_multiple_occasions():
    body = build_payload(summer_fixture(), SUMMARY, MOCK_TARGET)["markdown"]
    overview = body.split("## AI-generated advisory summary", 1)[0]
    assert "| **Fabric** | Linen |" in overview
    assert "| **Colour** | Camel |" in overview
    assert "| **Shade** | Lighter |" in overview
    assert "| **Occasion** | Summer · Wedding guest |" in overview
    assert "Light camel" not in overview
    assert "**Jacket closure**" not in overview


def test_suggested_values_stay_out_of_the_consultation_overview():
    data = example("two-piece")
    colour = next(row for row in data["specifications"] if row["field_id"] == "color")
    colour["status"] = "suggested"
    body = build_payload(validate_fixture(data), SUMMARY, MOCK_TARGET)["markdown"]
    overview, remainder = body.split("## AI-generated advisory summary", 1)
    _, suggested = remainder.split("## Suggested defaults", 1)
    assert "Charcoal" not in overview
    assert "| **Base colour** | Charcoal |" in suggested.split("## Delegated decisions", 1)[0]


def test_unselected_waistcoat_closure_keeps_button_rows_neutral_in_the_primary_view():
    data = example("three-piece")
    fallback = catalog_fields()["vestCount"]["delegated_vest_fallback"]
    for index, row in enumerate(data["specifications"]):
        if row["field_id"] == "vest":
            data["specifications"][index] = catalog_row("vest", [], "delegated")
        elif row["field_id"] == "vestCount":
            data["specifications"][index] = catalog_row("vestCount", ["five"], vest_context=fallback)
    source = validate_fixture(data)
    body = build_payload(source, SUMMARY, MOCK_TARGET)["markdown"]
    assert "| **Waistcoat button arrangement** | 5 button rows |" in human_body(body)
    assert "| **Waistcoat closure** | Tailor to decide |" in human_body(body)
    assert original_records(body) == data["specifications"]


@pytest.mark.parametrize("dense", [False, True])
def test_catalogue_boundary_uses_bounded_table_and_appendix_children(dense):
    source = maximal_fixture(dense)
    # Full union of the pinned catalog with conditional rows accepted by input validation.
    assert len(source.specifications) == 84
    result = SUMMARY | {"summary": "🧵" * 1200}
    payload = build_payload(source, result, MOCK_TARGET)
    body = payload["markdown"]
    wire = validate_payload(payload, source, result, MOCK_TARGET)
    assert len(wire) <= 128 * 1024
    appendix = re.findall(r"```json\n(.*?)\n```", body, flags=re.S)
    assert all(len(chunk.encode("utf-16-le")) // 2 <= 2000 for chunk in appendix)
    assert len(appendix) <= 100
    assert original_records(body) == source.model_dump()["specifications"]
    tables = re.findall(r"(?:^\| .*\|\n?)+", human_body(body), flags=re.M)
    assert tables and all(len(table.splitlines()) - 1 <= 100 for table in tables)
    # Top-level human blocks plus two toggles and the standalone disclaimer.
    roots = len(human_body(body).strip().split("\n\n")) + 3
    children = sum(len(table.splitlines()) - 1 for table in tables) + len(appendix) + 4
    assert roots <= 100 and roots + children <= 1000
    paragraphs = body.split("## AI-generated advisory summary — for review\n\n", 1)[1].split("\n\n## Selected", 1)[0]
    assert "".join(paragraphs.splitlines()) == result["summary"]
    assert all(len(block.encode("utf-16-le")) // 2 <= 2000 for block in paragraphs.split("\n\n"))


def test_gender_neutral_presentation_does_not_change_live_input_scope():
    source = load_handover(EXAMPLES / "two-piece.json")
    cut = next(row for row in source.specifications if row.field_id == "cut")
    cut.option_ids = ["women"]
    cut.option_labels = ["Women's cut"]
    # Renderer-only model: synthetic future value, never admitted by the input contract.
    body = build_payload(source, SUMMARY, MOCK_TARGET)["markdown"]
    assert "| **Tailoring** | Women's cut |" in human_body(body)
    with pytest.raises(InputError):
        validate_fixture(source.model_dump())


def test_technical_records_preserve_punctuation_without_creating_markup():
    source = load_handover(EXAMPLES / "two-piece.json")
    # Exercise renderer-only values containing Markdown delimiters.
    source.specifications[0].option_labels = ["Men's cut </toggle> ``` <tag> &"]
    body = build_payload(source, SUMMARY | {"summary": "&lt;tag&gt;"}, MOCK_TARGET)["markdown"]
    assert original_records(body) == source.model_dump()["specifications"]
    assert body.count("</toggle>") == 2
    assert r"\&lt;tag\&gt;" in human_body(body)
