"""Operator checks for a validated synthetic handover."""

from collections.abc import Callable

from src.input_validation import Handover
from src.output_validation import validate_payload


def _confirm(read: Callable[[str], str], prompt: str, expected: str) -> bool:
    try:
        return read(prompt).strip() == expected
    except (EOFError, KeyboardInterrupt):
        return False


def confirm_privacy(source: Handover, *, read: Callable[[str], str] = input,
                    display: Callable[[str], None] = print) -> bool:
    """Run before contacting either provider or saving source contents as evidence."""
    display(source.model_dump_json(indent=2, ensure_ascii=True))
    return _confirm(
        read,
        "Check the entire export, including option labels, for personal or confidential data. "
        "Type SYNTHETIC to attest that it is synthetic and safe to share with OpenAI and Notion: ",
        "SYNTHETIC",
    )


def review_delivery(source: Handover, result: object, payload: dict, target: str, *,
                    read: Callable[[str], str] = input,
                    display: Callable[[str], None] = print) -> bool:
    """Show the exact validated page for review before requesting approval."""
    validate_payload(payload, source, result, target)
    display(payload["markdown"])
    return _confirm(
        read,
        f"Review the advisory summary against every original row. "
        f"Type DELIVER to approve this page for data source {payload['parent']['data_source_id']}: ",
        "DELIVER",
    )
