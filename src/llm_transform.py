"""One synchronous Responses API call for a validated, eligible handover."""

import re
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from openai import OpenAI, OpenAIError
from openai.types.responses import Response

from src.input_validation import Handover, compact_json, selected_preferences
from src.output_validation import Summary, SummaryError, parse_summary_json


PROMPT = Path(__file__).resolve().parents[1] / "contracts" / "llm-prompt.txt"
DEFAULT_MODEL = "gpt-6-luna"


@dataclass
class TransformMetrics:
    """Local sizes and API-reported facts, including on rejected responses."""

    source_bytes: int
    selected_bytes: int
    elapsed_seconds: float | None = None
    model: str | None = None
    response_id: str | None = None
    usage: dict[str, int | None] | None = None


class TransformError(Exception):
    def __init__(self, code: str, metrics: TransformMetrics) -> None:
        self.code = code
        self.metrics = metrics
        super().__init__(code)


def _record_metadata(response: Response, metrics: TransformMetrics) -> None:
    """Keep only bounded identifiers and reported integer counts from the SDK."""
    model = getattr(response, "model", None)
    response_id = getattr(response, "id", None)
    if isinstance(model, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", model):
        metrics.model = model
    if isinstance(response_id, str) and re.fullmatch(r"resp_[a-zA-Z0-9_-]{1,123}", response_id):
        metrics.response_id = response_id

    usage = getattr(response, "usage", None)
    counts = {}
    for key in ("input_tokens", "output_tokens", "total_tokens"):
        value = getattr(usage, key, None)
        counts[key] = value if type(value) is int and value >= 0 else None
    if any(count is not None for count in counts.values()):
        metrics.usage = counts


def _summary(response: Response, source: Handover, metrics: TransformMetrics) -> Summary:
    # Keep billable usage even when the returned content fails validation.
    _record_metadata(response, metrics)
    if response.error or response.status == "failed":
        raise TransformError("LLM_API_ERROR", metrics)
    if response.status != "completed" or response.incomplete_details:
        raise TransformError("LLM_INCOMPLETE", metrics)
    for item in response.output:
        if item.type != "message":
            continue
        if item.status != "completed":
            raise TransformError("LLM_INCOMPLETE", metrics)
        # output_text alone would hide a refusal accompanying otherwise valid text.
        if any(part.type == "refusal" for part in item.content):
            raise TransformError("LLM_REFUSAL", metrics)
    text = response.output_text
    if not text or not text.strip():
        raise TransformError("LLM_MISSING_TEXT", metrics)
    return parse_summary_json(text, source)


def transform(
    source: Handover, client: OpenAI, *, model: str = DEFAULT_MODEL,
) -> tuple[Summary, TransformMetrics]:
    """Send selected preferences using a dedicated client owned by the caller."""
    data = compact_json(selected_preferences(source))
    metrics = TransformMetrics(
        source_bytes=len(compact_json(source.model_dump()).encode()),
        selected_bytes=len(data.encode()),
    )
    try:
        instructions = PROMPT.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise TransformError("LLM_PROMPT_ERROR", metrics) from None
    if not instructions.strip():
        raise TransformError("LLM_PROMPT_ERROR", metrics)

    client = client.with_options(timeout=30, max_retries=0)
    # SDK 3.63 shares the HTTP client across copies and exposes no redirect option on create().
    client._client.follow_redirects = False
    schema = Summary.model_json_schema()
    start = monotonic()
    try:
        response = client.responses.create(
            model=model,
            instructions=instructions,
            input=data,
            text={"format": {
                "type": "json_schema", "name": "handover_summary", "strict": True, "schema": schema,
            }},
            max_output_tokens=600,
            store=False,
        )
    except OpenAIError:
        raise TransformError("LLM_API_ERROR", metrics) from None
    except (ValueError, RecursionError):
        # The SDK decodes the HTTP envelope before returning a Response.
        raise TransformError("LLM_INVALID_RESPONSE", metrics) from None
    finally:
        metrics.elapsed_seconds = monotonic() - start

    try:
        return _summary(response, source, metrics), metrics
    except SummaryError as exc:
        raise TransformError(exc.code, metrics) from None
    except (AttributeError, TypeError):
        # A malformed SDK response may lack required output or message fields.
        raise TransformError("LLM_INVALID_RESPONSE", metrics) from None
