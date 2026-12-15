"""Load and validate a local Atelier Phuong v1 handover."""

import json
from pathlib import Path
from typing import Literal, Never, TypedDict
from unicodedata import category
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError


CATALOG_PATH = Path(__file__).resolve().parents[1] / "contracts" / "catalog-v1.json"
MAX_BYTES = 256 * 1024


class InputError(ValueError):
    """A stable error code and a safe diagnostic for the operator."""

    def __init__(self, message: str, code: str = "INPUT_INVALID_VALUE") -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


class CatalogEntry(TypedDict):
    section: str
    label: str
    options: list[str]


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Specification(StrictModel):
    field_id: str
    section: str
    field_label: str
    status: Literal["selected", "suggested", "delegated"]
    option_ids: list[str]
    option_labels: list[str]


class Handover(StrictModel):
    schema_version: int = Field(ge=1, le=1)
    source: Literal["atelier_phuong"]
    rules_revision: Literal["339c382"]
    design_id: str
    specifications: list[Specification] = Field(min_length=1, max_length=84)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InputError("duplicate JSON key", "INPUT_INVALID_JSON")
    return result


def _reject_constant(_: str) -> Never:
    # The standard decoder otherwise accepts NaN and infinities.
    raise ValueError("invalid JSON constant")


def _read_json(path: Path) -> object:
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("cannot read source file", "INPUT_READ_ERROR") from None
    if len(data) > MAX_BYTES:
        raise InputError("source exceeds 256 KiB", "INPUT_TOO_LARGE")
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except InputError:
        raise
    except (ValueError, RecursionError):
        raise InputError("expected valid UTF-8 JSON", "INPUT_INVALID_JSON") from None


def _schema_error(exc: ValidationError) -> InputError:
    error = exc.errors(include_input=False, include_url=False)[0]
    location = error["loc"]
    kind = error["type"]
    if kind == "extra_forbidden":
        location = location[:-1]  # An unexpected key may contain arbitrary input.
    field = ".".join(map(str, location)) or "root"
    if kind == "missing":
        return InputError(f"{field} is required", "INPUT_MISSING_FIELD")
    if kind.endswith("_type"):
        return InputError(f"{field} has the wrong type", "INPUT_INVALID_TYPE")
    return InputError(f"{field}: {error['msg']}")


def _check_uuid(value: str) -> None:
    try:
        canonical = str(UUID(value))
    except ValueError:
        canonical = None
    if canonical != value:
        raise InputError("design_id must be a lowercase hyphenated UUID")


def _valid_label(label: str) -> bool:
    return (
        1 <= len(label) <= 160
        and bool(label.strip())
        and all(category(char) not in {"Cc", "Cs", "Zl", "Zp"} for char in label)
    )


def _check_options(row: Specification, entry: CatalogEntry) -> None:
    field = row.field_id
    ids = row.option_ids
    if len(ids) != len(row.option_labels):
        raise InputError(f"{field}: option counts must match")
    if row.status == "delegated":
        if ids:
            raise InputError(f"{field}: delegated options must be empty")
        return
    if not ids or (field not in {"use", "style"} and len(ids) != 1):
        raise InputError(f"{field}: invalid option count")
    if len(set(ids)) != len(ids) or any(key not in entry["options"] for key in ids):
        raise InputError(f"{field}: unknown or duplicate option ID")
    if field == "use" and "explore" in ids and len(ids) > 1:
        raise InputError("use: explore must stand alone")
    if not all(map(_valid_label, row.option_labels)):
        raise InputError(f"{field}: invalid option label")


def _index_rows(
    rows: list[Specification], catalog: dict[str, CatalogEntry]
) -> dict[str, Specification]:
    """Check catalog membership before using field IDs in diagnostics."""
    by_id: dict[str, Specification] = {}
    for index, row in enumerate(rows):
        field = row.field_id
        if field not in catalog:
            raise InputError(f"specifications.{index}: unknown field_id")
        if field in by_id:
            raise InputError(f"duplicate field_id: {field}")
        entry = catalog[field]
        if row.section != entry["section"] or row.field_label != entry["label"]:
            raise InputError(f"{field}: section or field_label differs from catalog")
        _check_options(row, entry)
        by_id[field] = row
    return by_id


def _check_scope(rows: dict[str, Specification]) -> None:
    # The v1 catalog restricts these four fields to the supported suit options.
    for field in ("cut", "type", "lower", "pieces"):
        if field not in rows:
            raise InputError(f"{field} is required", "INPUT_MISSING_FIELD")
        if rows[field].status != "selected":
            raise InputError(f"{field} must be explicitly selected")

    sections = {row.section for row in rows.values()}
    required = {"Cloth", "Jacket", "Lapels", "Finishing", "Trousers"}
    if rows["pieces"].option_ids == ["three"]:
        required.add("Waistcoat")
    elif "Waistcoat" in sections:
        raise InputError("two-piece suit cannot include Waistcoat rows")
    if missing := required - sections:
        names = ", ".join(sorted(missing))
        raise InputError(f"missing sections: {names}", "INPUT_MISSING_FIELD")


def _check_conditions(rows: dict[str, Specification]) -> None:
    for parent, option, forbidden in (
        ("breast", "single", "db"),
        ("breast", "double", "sb"),
        ("pleat", "flat", "direction"),
    ):
        # Delegated parents have empty arrays and cannot activate a restriction.
        if parent in rows and rows[parent].option_ids == [option] and forbidden in rows:
            raise InputError(f"{forbidden} conflicts with {parent}={option}")


def load_handover(path: Path) -> Handover:
    """Validate one source file without changing values or row order."""
    data = _read_json(path)
    try:
        handover = Handover.model_validate(data)
    except ValidationError as exc:
        raise _schema_error(exc) from None
    _check_uuid(handover.design_id)
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    rows = _index_rows(handover.specifications, catalog)
    _check_scope(rows)
    _check_conditions(rows)
    return handover
