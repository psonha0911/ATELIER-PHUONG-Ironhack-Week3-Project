import json
from pathlib import Path

import pytest

from src.input_validation import InputError, load_handover, selected_preferences


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def design() -> dict:
    return json.loads((EXAMPLES / "three-piece.json").read_bytes())


def row(design: dict, field: str) -> dict:
    return next(r for r in design["specifications"] if r["field_id"] == field)


def write_design(tmp_path: Path, design: dict) -> Path:
    path = tmp_path / "design.json"
    path.write_text(json.dumps(design), encoding="utf-8")
    return path


@pytest.mark.parametrize("name,count", [("three-piece", 78), ("two-piece", 66)])
def test_original_export(name: str, count: int) -> None:
    path = EXAMPLES / f"{name}.json"
    result = load_handover(path)
    assert result.model_dump() == json.loads(path.read_bytes())
    rows = result.specifications
    assert len(rows) == count
    if name == "three-piece":
        assert [r.field_id for r in rows if r.status == "delegated"] == ["canvas"]
    else:
        assert all(r.section != "Waistcoat" for r in rows)


@pytest.mark.parametrize("name,count", [("three-piece", 12), ("two-piece", 11)])
def test_selected_preferences(name: str, count: int) -> None:
    path = EXAMPLES / f"{name}.json"
    source = load_handover(path)
    original = json.loads(path.read_bytes())
    selected = selected_preferences(source)
    assert len(selected) == count
    assert selected == [
        {key: row[key] for key in ("field_id", "field_label", "option_labels")}
        for row in original["specifications"] if row["status"] == "selected"
    ]
    assert source.model_dump() == original


@pytest.mark.parametrize("closure,label", [
    ("selected", "3 × 2 = 6 buttons"), ("suggested", "3 button rows"), ("delegated", "5 button rows"),
])
def test_selected_count_projection(tmp_path: Path, design: dict, closure: str, label: str) -> None:
    vest = row(design, "vest")
    vest.update(status=closure, option_ids=["double"], option_labels=["Double"])
    count = row(design, "vestCount")
    count.update(status="selected", option_ids=["three"], option_labels=["3 × 2 = 6 buttons"])
    if closure == "delegated":
        vest.update(option_ids=[], option_labels=[])
        count.update(option_ids=["five"], option_labels=["5 buttons"])
    source = load_handover(write_design(tmp_path, design))
    selected = {item["field_id"]: item for item in selected_preferences(source)}
    assert ("vest" in selected) == (closure == "selected")
    assert selected["vestCount"]["option_labels"] == [label]
    assert source.model_dump() == design


def test_projection_utf8_limit() -> None:
    source = load_handover(EXAMPLES / "two-piece.json")
    # Simulate a future catalog with larger labels.
    next(r for r in source.specifications if r.field_id == "cut").field_label = "é" * 16384
    with pytest.raises(InputError) as error:
        selected_preferences(source)
    assert error.value.code == "PROJECTION_TOO_LARGE"


@pytest.mark.parametrize("name,code,field", [
    ("missing_id", "INPUT_MISSING_FIELD", "design_id"),
    ("type", "INPUT_INVALID_TYPE", "schema_version"),
])
def test_invalid_fixture(name: str, code: str, field: str) -> None:
    with pytest.raises(InputError, match=field) as error:
        load_handover(EXAMPLES / f"input_invalid_{name}.json")
    assert error.value.code == code


@pytest.mark.parametrize("data", [
    b"{", b"\xff", b'{"a":1,"a":2}', b'{"a":{"b":0,"b":1}}',
    b"NaN", b"Infinity", pytest.param(b"[" * 2000, id="deeply-nested"),
])
def test_invalid_json(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "bad.json"
    path.write_bytes(data)
    with pytest.raises(InputError, match="INPUT_INVALID_JSON"):
        load_handover(path)


def test_file_limit(tmp_path: Path) -> None:
    path = tmp_path / "boundary.json"
    original = (EXAMPLES / "two-piece.json").read_bytes()
    path.write_bytes(original.ljust(256 * 1024))
    assert len(load_handover(path).specifications) == 66
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(InputError, match="INPUT_TOO_LARGE"):
        load_handover(path)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="INPUT_READ_ERROR"):
        load_handover(tmp_path / "absent.json")


@pytest.mark.parametrize("key,value", [
    ("schema_version", True), ("schema_version", 1.0), ("schema_version", 2),
    ("source", "other"), ("rules_revision", "old"), ("extra", "untrusted"),
    ("design_id", "bad"), ("design_id", "A2E0B03C-D8D2-41E8-963F-65C242FDD21F"),
    ("design_id", "a2e0b03cd8d241e8963f65c242fdd21f"),
    ("specifications", []), ("specifications", {}),
])
def test_invalid_root(tmp_path: Path, design: dict, key: str, value: object) -> None:
    design[key] = value
    with pytest.raises(InputError):
        load_handover(write_design(tmp_path, design))


@pytest.mark.parametrize("field,changes", [
    ("cloth", {"field_id": "unknown"}), ("cloth", {"section": "Jacket"}),
    ("cloth", {"field_label": "untrusted"}), ("cloth", {"extra": 1}),
    ("cloth", {"status": "approved"}), ("cloth", {"option_ids": ["bad"]}),
    ("cloth", {"option_ids": [1]}), ("cloth", {"option_labels": [False]}),
    ("cloth", {"option_labels": "Twist"}), ("cloth", {"option_labels": []}),
    ("cloth", {"option_ids": [], "option_labels": []}),
    ("cloth", {"option_ids": ["silk", "twist"], "option_labels": ["Silk", "High-twist wool"]}),
    ("canvas", {"option_ids": ["half"], "option_labels": ["Half"]}),
    ("use", {"option_ids": ["travel", "travel"]}),
    ("use", {"option_ids": ["explore", "travel"]}),
    ("pieces", {"option_ids": ["two"], "option_labels": ["Two pieces"]}),
    ("lower", {"status": "suggested"}),
    ("cut", {"option_ids": ["women"]}), ("type", {"option_ids": ["other"]}),
    ("breast", {"status": "suggested", "option_ids": ["double"], "option_labels": ["Double-breasted"]}),
    ("pleat", {"option_ids": ["flat"], "option_labels": ["Flat front"]}),
])
def test_invalid_row(tmp_path: Path, design: dict, field: str, changes: dict) -> None:
    row(design, field).update(changes)
    with pytest.raises(InputError) as error:
        load_handover(write_design(tmp_path, design))
    assert "untrusted" not in str(error.value)


@pytest.mark.parametrize("label", [" ", "x" * 161, "a\nb", "a\x00", "a\x7f", "a\u2028b", "\ud800"])
def test_invalid_label(tmp_path: Path, design: dict, label: str) -> None:
    row(design, "cloth")["option_labels"] = [label]
    with pytest.raises(InputError):
        load_handover(write_design(tmp_path, design))


@pytest.mark.parametrize("missing", [
    "cut", "type", "lower", "pieces", "Cloth", "Jacket", "Lapels",
    "Finishing", "Trousers", "Waistcoat", "vest", "vestCount",
])
def test_required_rows(tmp_path: Path, design: dict, missing: str) -> None:
    design["specifications"] = [
        r for r in design["specifications"] if missing not in (r["field_id"], r["section"])
    ]
    with pytest.raises(InputError, match="INPUT_MISSING_FIELD"):
        load_handover(write_design(tmp_path, design))


def test_duplicate_row(tmp_path: Path, design: dict) -> None:
    design["specifications"].append(row(design, "cloth"))
    with pytest.raises(InputError, match="duplicate"):
        load_handover(write_design(tmp_path, design))


def test_row_limit_before_duplicate_check(tmp_path: Path, design: dict) -> None:
    design["specifications"] = [row(design, "cloth")] * 85
    with pytest.raises(InputError, match="84"):
        load_handover(write_design(tmp_path, design))


def test_missing_row_key(tmp_path: Path, design: dict) -> None:
    del row(design, "cut")["option_labels"]
    with pytest.raises(InputError, match="specifications.0.option_labels") as error:
        load_handover(write_design(tmp_path, design))
    assert error.value.code == "INPUT_MISSING_FIELD"


def test_unknown_key_is_not_disclosed(tmp_path: Path, design: dict) -> None:
    row(design, "cut")["untrusted key"] = "untrusted value"
    with pytest.raises(InputError) as error:
        load_handover(write_design(tmp_path, design))
    assert "untrusted" not in str(error.value)


def test_duplicate_style(tmp_path: Path) -> None:
    design = json.loads((EXAMPLES / "two-piece.json").read_bytes())
    row(design, "style")["option_ids"] = ["classic", "classic"]
    with pytest.raises(InputError, match="duplicate"):
        load_handover(write_design(tmp_path, design))


def test_explore_alone(tmp_path: Path, design: dict) -> None:
    row(design, "use").update(option_ids=["explore"], option_labels=["Just exploring"])
    assert load_handover(write_design(tmp_path, design)).model_dump() == design


def test_single_breast_with_db(tmp_path: Path) -> None:
    design = json.loads((EXAMPLES / "two-piece.json").read_bytes())
    row(design, "breast").update(option_ids=["single"], option_labels=["Single-breasted"])
    with pytest.raises(InputError, match="db"):
        load_handover(write_design(tmp_path, design))


def test_preserve_labels_and_no_inference(tmp_path: Path, design: dict) -> None:
    for field in ("breast", "pleat"):
        row(design, field).update(status="delegated", option_ids=[], option_labels=[])
    design["specifications"].remove(row(design, "use"))
    assert load_handover(write_design(tmp_path, design)).model_dump() == design


@pytest.mark.parametrize("field,labels", [
    ("cloth", ["Worsted wool"]), ("cloth", ["High-twist wool "]),
    ("cut", ["Men's cut"]), ("use", ["Business", "Travel"]),
])
def test_exact_ordered_labels(tmp_path: Path, design: dict, field: str, labels: list[str]) -> None:
    row(design, field)["option_labels"] = labels
    with pytest.raises(InputError, match=field) as error:
        load_handover(write_design(tmp_path, design))
    assert labels[0] not in str(error.value)


@pytest.mark.parametrize("status", ["selected", "suggested"])
def test_double_vest_context(tmp_path: Path, design: dict, status: str) -> None:
    vest = row(design, "vest")
    vest.update(status=status, option_ids=["double"], option_labels=["Double"])
    # Resolve the context by field ID even when the count appears first.
    design["specifications"].remove(vest)
    design["specifications"].append(vest)
    with pytest.raises(InputError, match="vestCount"):
        load_handover(write_design(tmp_path, design))
    row(design, "vestCount").update(option_ids=["three"], option_labels=["3 × 2 = 6 buttons"])
    result = load_handover(write_design(tmp_path, design))
    assert result.neutral_button_rows == 3
    assert result.model_dump() == design


def test_delegated_vest_validates_only_fallback_label(tmp_path: Path, design: dict) -> None:
    row(design, "vest").update(status="delegated", option_ids=[], option_labels=[])
    count = row(design, "vestCount")
    count["status"] = "selected"
    result = load_handover(write_design(tmp_path, design))
    assert result.neutral_button_rows == 5
    assert result.model_dump() == design
    count["option_labels"] = ["5 × 2 = 10 buttons"]
    with pytest.raises(InputError, match="vestCount"):
        load_handover(write_design(tmp_path, design))


def test_delegated_count_still_requires_vest(tmp_path: Path, design: dict) -> None:
    row(design, "vestCount").update(status="delegated", option_ids=[], option_labels=[])
    result = load_handover(write_design(tmp_path, design))
    assert result.neutral_button_rows is None
    assert all(item["field_id"] != "vestCount" for item in selected_preferences(result))
    assert result.model_dump() == design
    design["specifications"].remove(row(design, "vest"))
    with pytest.raises(InputError, match="INPUT_MISSING_FIELD.*vest"):
        load_handover(write_design(tmp_path, design))
