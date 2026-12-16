"""Atomic, sanitized local run evidence."""

import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from uuid import uuid4

from src.input_validation import Handover, selected_preferences
from src.llm_transform import TransformMetrics
from src.notion_client import FAILED, MAX_RETRY_AFTER, UNCERTAIN, DestinationError, page_url_for_storage
from src.output_validation import (
    MOCK_TARGET, STATUS, content_hash, normalize_uuid, validate_payload, validate_summary,
)


class EvidenceError(Exception):
    """A safe evidence preparation or persistence failure."""


def prepare(path: Path, record: dict) -> None:
    """Omit receipt URL extras, then flush and atomically replace the snapshot."""
    temporary = None
    try:
        if "receipt" in record:
            receipt = record["receipt"]
            record = {**record, "receipt": {**receipt, "url": page_url_for_storage(receipt["url"])}}
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except (OSError, KeyError, TypeError, ValueError, RecursionError, KeyboardInterrupt):
        try:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise EvidenceError("EVIDENCE_FAILED") from None


def new_run(mode: Literal["mock", "live", "unknown", "validate-only", "check-destination"]) -> dict:
    return {
        "run_id": str(uuid4()), "timestamp": datetime.now(UTC).isoformat(), "mode": mode,
        "stage": "arguments", "outcome": "failed", "error_code": None,
        "destination_write_attempted": False,
    }


def prepare_delivery(path: Path, run: dict, source: Handover, result: object, payload: dict,
                     target: str, *, metrics: TransformMetrics | None = None) -> dict:
    """Save an approved synthetic request before POST. The caller owns confirmation and reservation."""
    body = validate_payload(payload, source, result, target)
    if run["mode"] == "live" and normalize_uuid(target) == MOCK_TARGET:
        raise EvidenceError("EVIDENCE_FAILED")
    # TransformMetrics comes from the wrapper, which validates provider metadata.
    reported = asdict(metrics) if metrics is not None else {"usage": None}
    record = {
        **{key: run[key] for key in ("run_id", "timestamp", "mode")},
        **reported, "source": source.model_dump(), "content_hash": content_hash(source),
        "selected": selected_preferences(source), "result": validate_summary(result, source).model_dump(),
        "payload": json.loads(body), "stage": "delivery", "outcome": "pending", "error_code": None,
        "destination_write_attempted": False,
    }
    prepare(path, record)
    return record


def validated_delivery_receipt(record: dict, receipt: dict[str, str]) -> dict[str, str]:
    """Bind the sanitized receipt fields to the prepared request."""
    try:
        fields = {
            "page_id": normalize_uuid(receipt["page_id"]), "url": page_url_for_storage(receipt["url"]),
            "design_id": normalize_uuid(receipt["design_id"]),
            "data_source_id": normalize_uuid(receipt["data_source_id"]),
            "content_hash": receipt["content_hash"], "status": receipt["status"],
        }
        if (fields["design_id"] == record["source"]["design_id"]
                and fields["data_source_id"] == record["payload"]["parent"]["data_source_id"]
                and fields["content_hash"] == record["content_hash"] and fields["status"] == STATUS):
            return fields
    except (KeyError, TypeError, ValueError):
        pass
    raise EvidenceError(UNCERTAIN)


def record_outcome(path: Path, record: dict, *, attempted: bool = False,
                   cancelled: bool = False, error: DestinationError | None = None,
                   receipt: dict[str, str] | None = None, registry_pending: bool = False) -> dict:
    """Save a cancellation, destination failure, or validated delivery receipt."""
    final = dict(record, destination_write_attempted=attempted)
    if cancelled and not attempted and error is None and receipt is None:
        final.update(outcome="cancelled", error_code="OPERATOR_CANCELLED")
    elif error is not None and receipt is None and not cancelled:
        code = error.code if error.code in (FAILED, UNCERTAIN) else "INTERNAL_ERROR"
        final.update(outcome="failed", error_code=code)
        if type(error.status) is int and 100 <= error.status <= 599:
            final["http_status"] = error.status
        if error.status == 429:
            delay = error.retry_after
            if delay == "invalid" or (type(delay) is int and 0 <= delay <= MAX_RETRY_AFTER):
                final["retry_after"] = delay
    elif attempted and receipt is not None and not cancelled:
        final.update(
            outcome="pending" if registry_pending else "success",
            destination_outcome="confirmed", error_code=None,
            receipt=validated_delivery_receipt(record, receipt),
        )
    else:
        raise EvidenceError("EVIDENCE_FAILED")
    prepare(path, final)
    return final
