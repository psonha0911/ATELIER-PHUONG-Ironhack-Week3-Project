"""Deterministic tailor-facing Markdown and lossless technical records."""

import re
from types import MappingProxyType
from unicodedata import category

from src.input_validation import Handover, Specification, compact_json


GROUPS = (
    ("selected", "Selected customer preferences"),
    ("suggested", "Suggested defaults — not approved by customer"),
    ("delegated", "Delegated decisions — tailor to decide"),
)
SECTION_ORDER = ("Consultation", "Cloth", "Jacket", "Lapels", "Finishing", "Trousers", "Waistcoat")
ADVISORY_TITLE = "AI-generated advisory summary — for review"
APPENDIX_TITLE = "Original technical specification records"
TRACEABILITY_TITLE = "Technical traceability"
TOGGLE_OPEN = '<toggle heading="h2">'
MANUFACTURING_DISCLAIMER = (
    "Not a manufacturing authorization. Physical measurements and fitting require professional confirmation."
)
MAX_TEXT_UNITS = 2_000
MAX_CHILDREN = 100
MAX_BLOCKS = 1_000

# Presentation labels keyed by the pinned catalog's stable field IDs.
FIELD_LABELS = MappingProxyType({
    "cut": "Tailoring", "use": "Occasion", "climate": "Climate", "season": "Season",
    "frequency": "Wear frequency", "priority": "Priority", "style": "Style influences",
    "type": "Garment", "lower": "Lower garment", "pieces": "Configuration",
    "cloth": "Fabric", "color": "Base colour", "pattern": "Pattern", "scale": "Pattern scale",
    "contrast": "Contrast", "shade": "Shade", "temperature": "Colour temperature",
    "fit": "Jacket fit", "breast": "Jacket closure", "structure": "Shoulder structure",
    "canvas": "Jacket construction", "waist": "Waist shaping", "length": "Jacket length",
    "vent": "Vents", "lining": "Lining", "pad": "Shoulder padding", "extend": "Shoulder reach",
    "head": "Sleeve head", "drape": "Chest drape", "stance": "Button point",
    "quarters": "Front quarters", "arm": "Sleeve length",
    "lapel": "Lapel shape", "width": "Lapel width", "facing": "Lapel finish",
    "gorge": "Gorge height", "angle": "Gorge angle", "belly": "Lapel edge",
    "roll": "Lapel roll", "flower": "Lapel buttonhole",
    "sb": "Front buttons", "db": "Double-breasted layout", "buttons": "Button type",
    "pocket": "Hip pockets", "ticket": "Ticket pocket", "sleeve": "Cuff buttons",
    "welt": "Breast pocket", "spacing": "Cuff button spacing",
    "working": "Cuff buttonholes", "finish": "Button finish", "tone": "Horn colour",
    "stitch": "Lapel stitching", "inside": "Inside pockets", "liningColor": "Lining colour",
    "liningPattern": "Lining pattern", "liningFiber": "Lining material",
    "rise": "Trouser rise", "band": "Waistband fastening", "pleat": "Pleats per side",
    "direction": "Pleat direction", "leg": "Leg line", "break": "Trouser break",
    "turn": "Trouser hem", "bandWidth": "Waistband depth", "braces": "Suspender buttons",
    "thigh": "Thigh ease", "opening": "Hem width", "frontPocket": "Front pockets",
    "rearPocket": "Rear pockets", "crease": "Trouser crease",
    "vest": "Waistcoat closure", "vestColor": "Waistcoat colour", "neck": "Neckline",
    "vestLapel": "Waistcoat lapels", "vestCount": "Waistcoat button arrangement",
    "points": "Waistcoat hem", "vestLength": "Waistcoat length", "vestFit": "Waistcoat fit",
    "vestPocket": "Waistcoat pockets", "back": "Waistcoat back", "adjuster": "Back adjuster",
    "vestStance": "First waistcoat button", "vestWidth": "Waistcoat lapel width",
    "vestMaterial": "Contrasting fabric",
})
OVERVIEW_FIELDS = (
    ("type", "Garment"), ("pieces", "Configuration"), ("cut", "Tailoring"),
    ("use", "Occasion"), ("cloth", "Fabric"), ("color", "Colour"), ("shade", "Shade"),
)


class DossierLimitError(ValueError):
    """The rendered dossier would exceed a destination limit."""


def field_label(field_id: str, original_label: str) -> str:
    return FIELD_LABELS.get(field_id, original_label)


def single_line(text: str) -> str:
    return "".join(" " if category(c) in {"Cc", "Cf", "Zl", "Zp"} else c for c in text).strip()


def _plain(text: str) -> str:
    # Escape user/provider text before introducing any Markdown structure.
    line = re.sub(r"([\\*_\x60~\[\]<>#@|{}!$:^=&])", r"\\\1", single_line(text))
    line = re.sub(r"(?i)\b(www)\.", r"\1\\.", line)
    if re.fullmatch(r"-(?: *-){2,}", line):
        return "\\" + line
    line = re.sub(r"^(\d+)([.)])(?=\s|$)", r"\1\\\2", line)
    return re.sub(r"^(/|[-+](?=\s|$))", r"\\\1", line)


def text_units(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def _options(row: Specification, neutral_rows: int | None = None) -> str:
    if row.field_id == "vestCount" and neutral_rows is not None:
        return f"{neutral_rows} button rows"
    return " · ".join(row.option_labels) if row.option_labels else "Tailor to decide"


def _table(rows: list[tuple[str, str]], left: str, right: str) -> str:
    if len(rows) + 1 > MAX_CHILDREN or any(text_units(cell) > MAX_TEXT_UNITS for row in rows for cell in row):
        raise DossierLimitError("Dossier table exceeds destination limits")
    header = [f"| {left} | {right} |", "| --- | --- |"]
    return "\n".join(header + [f"| **{_plain(label)}** | {_plain(value)} |" for label, value in rows])


def _summary_blocks(summary: str) -> list[str]:
    text = single_line(summary)
    escaped = _plain(text)
    if text_units(escaped) <= MAX_TEXT_UNITS:
        return [escaped]
    # At most 1,200 code points. Each half below is within 1,000 code points,
    # even with astral characters or Markdown escapes.
    split_at = text.rfind(" ", len(text) - 1000, 1001)
    if split_at < 0:
        split_at = 1000
    return [_plain(text[:split_at]), _plain(text[split_at:])]


def _technical_chunks(source: Handover) -> list[str]:
    chunks, rows = [], []
    units = 4  # Opening and closing brackets and their line breaks.
    for row in source.specifications:
        # Keep Notion's toggle and code delimiters out of the encoded records.
        encoded = compact_json(row.model_dump()).translate({60: r"\u003c", 62: r"\u003e", 96: r"\u0060"})
        size = text_units(encoded)
        if size + 4 > MAX_TEXT_UNITS:
            raise DossierLimitError("A technical specification exceeds destination limits")
        if units + size + (2 if rows else 0) > MAX_TEXT_UNITS:
            chunks.append("[\n" + ",\n".join(rows) + "\n]")
            rows, units = [], 4
        units += size + (2 if rows else 0)
        rows.append(encoded)
    if rows:
        chunks.append("[\n" + ",\n".join(rows) + "\n]")
    if len(chunks) > MAX_CHILDREN:
        raise DossierLimitError("Technical appendix exceeds destination limits")
    return [f"```json\n{chunk}\n```" for chunk in chunks]


def _toggle(title: str, children: list[str]) -> str:
    return f"{TOGGLE_OPEN}\n{title}\n\n" + "\n\n".join(children) + "\n</toggle>"


def render_dossier(source: Handover, summary: str, digest: str) -> str:
    """Render one Notion Markdown v2 body with bounded, two-level block structure."""
    selected = {row.field_id: row for row in source.specifications if row.status == "selected"}
    neutral_rows = None if "vest" in selected else source.neutral_button_rows
    overview = [(label, _options(selected[key])) for key, label in OVERVIEW_FIELDS if key in selected]
    blocks = ["## Consultation overview", _table(overview, "Detail", "Selection"),
              f"## {ADVISORY_TITLE}", *_summary_blocks(summary)]
    nested = len(overview) + 1
    for status, title in GROUPS:
        sections: dict[str, list[Specification]] = {}
        for row in source.specifications:
            if row.status == status:
                sections.setdefault(row.section, []).append(row)
        count = sum(map(len, sections.values()))
        blocks.extend([f"## {title}", f"{count} {'specification' if count == 1 else 'specifications'}"])
        ordered = dict.fromkeys((*SECTION_ORDER, *sections))
        for section in ordered:
            if section in sections:
                rows = [
                    (field_label(row.field_id, row.field_label), _options(row, neutral_rows))
                    for row in sections[section]
                ]
                blocks.extend([f"### {_plain(section)}", _table(rows, "Specification", "Option")])
                nested += len(rows) + 1

    records = _technical_chunks(source)
    trace = [
        f"**Design ID:** {source.design_id}",
        f"**Schema version:** {source.schema_version}",
        f"**Rules revision:** {source.rules_revision}",
        f"**Content Hash:** {digest}",
    ]
    blocks.extend([
        _toggle(f"{APPENDIX_TITLE} ({len(source.specifications)})", records),
        _toggle(TRACEABILITY_TITLE, trace),
        MANUFACTURING_DISCLAIMER,
    ])
    if len(blocks) > MAX_CHILDREN or len(blocks) + nested + len(records) + len(trace) > MAX_BLOCKS:
        raise DossierLimitError("Dossier block count exceeds destination limits")
    return "\n\n".join(blocks)
