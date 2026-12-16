"""Shared inspection, review and delivery for one operator-owned run."""

import json
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import ceil
from pathlib import Path
from threading import Lock, Timer
from time import monotonic
from typing import Self
from unittest.mock import Mock
from uuid import UUID

from openai import OpenAI

from src.evidence import EvidenceError, prepare, prepare_delivery, record_outcome, validated_delivery_receipt
from src.input_validation import Handover, load_handover_bytes, selected_preferences
from src.llm_transform import DEFAULT_MODEL, TransformError, TransformMetrics, transform
from src.notion_client import PROPERTY_TYPES, STATUS, UNCERTAIN, DestinationError, NotionClient
from src.output_validation import (
    MOCK_TARGET, build_payload, content_hash, normalize_uuid, parse_summary_json, validate_payload, validate_summary,
)
from src.registry import Registry, RegistryError, RetryApproval

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runtime" / "runs"
REVIEW_SECONDS = 600


class WorkflowError(Exception):
    """Expose a stable operator code for a rejected workflow action."""


@dataclass(frozen=True)
class RunBinding:
    run_id: str
    input_digest: str
    mode: str
    target: str


@dataclass(frozen=True)
class Inspection:
    binding: RunBinding
    source_json: bytes


@dataclass(frozen=True)
class Review:
    binding: RunBinding
    payload_bytes: bytes
    result_json: bytes

    @property
    def payload(self) -> dict:
        return json.loads(self.payload_bytes)

    @property
    def result(self) -> dict:
        return json.loads(self.result_json)


@dataclass(frozen=True)
class Approval:
    binding: RunBinding
    payload_digest: str | None = None


class Workflow:
    """A single run. Hold one instance per draft and discard it when inputs change."""

    def __init__(self, run: dict, target: str | Callable[[], str], *, runs: Path = RUNS,
                 clock: Callable[[], float] = monotonic) -> None:
        self._run = run
        self._run_id = str(UUID(run["run_id"]))
        self._mode = run["mode"]
        self._target = target
        if self._mode not in ("live", "mock"):
            raise WorkflowError("CLI_ARGUMENTS")
        self._runs = runs
        self._path = runs / f"{self._run_id}.json"
        self._clock = clock
        self._lock = Lock()
        self._phase = "new"
        self._resources = ExitStack()
        self._timer: Timer | None = None
        self._deadline = 0.0
        self._inspection: Inspection | None = None
        self._source: Handover | None = None
        self._privacy: Approval | None = None
        self._review: Review | None = None
        self._approval: Approval | None = None
        self._notion: NotionClient | None = None
        self._metrics: TransformMetrics | None = None
        self._registry: Registry | None = None
        self._retry: RetryApproval | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def inspect(self, data: bytes | Handover, *, retry: RetryApproval | None = None) -> Inspection:
        """Validate uploaded bytes or snapshot an already validated CLI source and check replay."""
        with self._lock:
            self._require("new")
            if isinstance(data, bytes):
                self._run["stage"] = "input"
                source = load_handover_bytes(data)
            else:
                source = data.model_copy(deep=True)
            source_json = source.model_dump_json().encode("utf-8")
            digest = sha256(data if isinstance(data, bytes) else source_json).hexdigest()
            if callable(self._target):
                self._run["stage"] = "configuration"
                target = normalize_uuid(self._target())
            else:
                target = normalize_uuid(self._target)
            if (self._mode == "mock") != (target == MOCK_TARGET):
                raise WorkflowError("CLI_ARGUMENTS")
            self._run["stage"] = "registry"
            registry = Registry(self._runs.parent, self._mode, target)
            registry.check(source, retry=retry)
            self._registry, self._retry = registry, retry
            binding = RunBinding(self._run_id, digest, self._mode, target)
            self._inspection = Inspection(binding, source_json)
            self._source = source
            self._phase = "inspected"
            self._run["stage"] = "privacy"
            return self._inspection

    def approve_privacy(self, inspection: Inspection) -> Approval:
        """Bind an explicit operator attestation to the displayed inspection."""
        with self._lock:
            self._require("inspected")
            if inspection is not self._inspection or self._privacy is not None:
                raise WorkflowError("APPROVAL_INVALID")
            self._privacy = Approval(inspection.binding)
            return self._privacy

    def prepare_review(
        self, *, notion_factory: Callable[[ExitStack], NotionClient], privacy: Approval | None = None,
        openai_factory: Callable[[ExitStack], OpenAI] | None = None,
        mock_summary: Callable[[Handover], dict] | None = None, model: str = DEFAULT_MODEL,
    ) -> Review:
        """Claim generation once, preflight, transform and freeze the exact proposal."""
        with self._lock:
            self._require("inspected")
            if self._mode == "live" and (privacy is None or privacy is not self._privacy):
                raise WorkflowError("APPROVAL_INVALID")
            assert self._source is not None and self._inspection is not None and self._registry is not None
            source, binding = self._source, self._inspection.binding
            self._privacy = None
            self._phase = "preparing"

        try:
            self._run["stage"] = "registry"
            self._registry.check(source, retry=self._retry)
            self._run.update(source=source.model_dump(), content_hash=content_hash(source))
            with ExitStack() as resources:
                notion = notion_factory(resources)
                if notion.target != binding.target:
                    raise WorkflowError("APPROVAL_INVALID")
                self._run["stage"] = "preflight"
                notion.preflight()
                with self._lock:
                    self._require("preparing")
                result, metrics = self._transform(source, openai_factory, mock_summary, model)
                self._run["stage"] = "review"
                payload = build_payload(source, result, binding.target)
                body = validate_payload(payload, source, result, binding.target)
                review = Review(binding, body, json.dumps(result).encode("utf-8"))
                with self._lock:
                    self._require("preparing")
                    self._resources = resources.pop_all()
                    self._notion, self._metrics, self._review = notion, metrics, review
                    self._deadline = self._clock() + REVIEW_SECONDS
                    self._phase = "review"
                    self._timer = Timer(REVIEW_SECONDS, self._expire)
                    self._timer.daemon = True
                    self._timer.start()
                return review
        except BaseException:
            self.close()
            raise

    def _transform(self, source: Handover, openai_factory: Callable[[ExitStack], OpenAI] | None,
                   mock_summary: Callable[[Handover], dict] | None,
                   model: str) -> tuple[dict, TransformMetrics | None]:
        self._run["stage"] = "transformation"
        self._run["selected"] = selected_preferences(source)
        if self._mode == "mock" and mock_summary is not None:
            result = mock_summary(source.model_copy(deep=True))
            return validate_summary(result, source).model_dump(), None
        if self._mode != "live" or openai_factory is None:
            raise WorkflowError("CONFIG_MISSING")
        with ExitStack() as resources:
            self._run["stage"] = "configuration"
            client = openai_factory(resources)
            self._run["stage"] = "transformation"
            try:
                result, metrics = transform(source, client, model=model)
            except TransformError as exc:
                self._run.update(asdict(exc.metrics))
                raise
            self._run.update(asdict(metrics))
            return result.model_dump(), metrics

    def approve_delivery(self, review: Review) -> Approval:
        """Record explicit approval of the exact reviewed payload for this run."""
        with self._lock:
            self._require("review")
            if review is not self._review or self._approval is not None:
                raise WorkflowError("APPROVAL_INVALID")
            self._approval = Approval(review.binding, sha256(review.payload_bytes).hexdigest())
            return self._approval

    def review_seconds_remaining(self) -> int:
        """Read the remaining lifetime without claiming approval or delivery."""
        with self._lock:
            if self._phase != "review":
                return 0
            return max(0, ceil(self._deadline - self._clock()))

    def deliver(self, approval: Approval) -> None:
        """Consume approval before I/O, durably reserve and make at most one POST."""
        with self._lock:
            self._require("review")
            if approval is None or approval is not self._approval:
                raise WorkflowError("APPROVAL_INVALID")
            assert self._review is not None and self._registry is not None and self._source is not None
            review, registry, source, notion = self._review, self._registry, self._source, self._notion
            if notion is None or not notion.ready_to_write or notion.target != approval.binding.target:
                self._close_locked()
                raise WorkflowError("APPROVAL_INVALID")
            self._phase = "delivering"
            self._approval = None
            assert self._timer is not None
            self._timer.cancel()

        try:
            payload, result = review.payload, review.result
            body = validate_payload(payload, source, result, approval.binding.target)
            if sha256(body).hexdigest() != approval.payload_digest:
                raise WorkflowError("APPROVAL_INVALID")
            if self._mode == "mock":
                self._run["mock_result"] = result
            self._run["stage"] = "evidence"
            self._run.update(prepare_delivery(
                self._path, self._run, source, result, payload, approval.binding.target, metrics=self._metrics,
            ))
            self._run["stage"] = "reservation"
            attempt = registry.reserve(source, retry=self._retry)
            self._run.update(stage="delivery", attempt_id=attempt)
            _deliver(self._path, self._run, notion, registry, attempt, source, result)
        finally:
            with self._lock:
                self._close_locked()

    def cancel(self) -> None:
        """Cancel before delivery and persist the existing safe cancellation outcome."""
        with self._lock:
            if self._phase not in ("new", "inspected", "review", "expired"):
                raise WorkflowError("APPROVAL_INVALID")
            self._close_locked()
            self._run.update(record_outcome(self._path, self._run, cancelled=True))

    def close(self) -> None:
        """Invalidate the draft and release its client. A claimed POST must finish."""
        with self._lock:
            if self._phase != "delivering":
                self._close_locked()

    def _require(self, phase: str) -> None:
        if self._phase == "review" and self._clock() >= self._deadline:
            self._close_locked()
            self._phase = "expired"
        if self._phase == "expired":
            raise WorkflowError("REVIEW_EXPIRED")
        if (self._run["run_id"], self._run["mode"]) != (self._run_id, self._mode):
            self._close_locked()
            raise WorkflowError("APPROVAL_INVALID")
        if self._phase != phase:
            raise WorkflowError("APPROVAL_INVALID")

    def _expire(self) -> None:
        with self._lock:
            if self._phase == "review":
                self._close_locked()
                self._phase = "expired"

    def _close_locked(self) -> None:
        self._phase = "closed"
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._privacy = self._approval = None
        self._inspection = self._source = self._review = self._notion = None
        self._resources.close()



def _mock_summary(source: Handover, original: bool, examples: Path) -> dict:
    if original:
        raw = (examples / "llm_response_illustrative.json").read_text(encoding="utf-8")
    else:
        pieces = next(row.option_ids[0] for row in source.specifications if row.field_id == "pieces")
        raw = json.dumps({
            "summary": f"{pieces.capitalize()}-piece men's lounge suit with trousers.",
            "source_field_ids": ["cut", "type", "lower", "pieces"],
        })
    return parse_summary_json(raw, source).model_dump()


def mock_providers(source: Handover | dict, examples: Path) -> tuple[NotionClient, Callable[[Handover], dict]]:
    """Build deterministic mock providers without reading credentials."""
    http = Mock(spec_set=["get", "post"])
    properties = {name: {"type": kind} for name, kind in PROPERTY_TYPES}
    properties["Status"]["select"] = {"options": [{"name": STATUS}]}
    http.get.return_value.status_code = 200
    http.get.return_value.json.return_value = {
        "object": "data_source", "id": MOCK_TARGET, "properties": properties,
    }
    snapshot = source.model_dump() if isinstance(source, Handover) else source
    original = snapshot == json.loads((examples / "three-piece.json").read_bytes())

    def post(url: str, *, data: bytes, **options: object) -> Mock:
        page = json.loads((examples / "notion_response_mock.json").read_bytes())
        if not original:
            payload = json.loads(data)
            for name in ("Name", "Design ID", "Content Hash"):
                page["properties"][name].update(payload["properties"][name])
        reply = Mock(status_code=200)
        reply.json.return_value = page
        return reply

    http.post.side_effect = post
    return NotionClient(http, MOCK_TARGET), lambda handover: _mock_summary(handover, original, examples)


def _deliver(path: Path, run: dict, notion: NotionClient, registry: Registry, attempt: str,
             source: Handover, result: object) -> None:
    """Persist the receipt before finalizing SQLite. Publish success only after both writes."""
    receipt = None
    error = None
    try:
        reply = notion.create_page(run["payload"], source, result, confirmed=True, reserved=True)
        receipt = validated_delivery_receipt(run, reply)
    except DestinationError as exc:
        if exc.status == 429 and exc.retry_after == "invalid":
            error = DestinationError(UNCERTAIN, "Unparseable Retry-After", 429, "invalid")
        else:
            error = exc
    except (Exception, KeyboardInterrupt):
        error = DestinationError(UNCERTAIN, "Write outcome unknown")

    run["destination_write_attempted"] = True
    if receipt is not None:
        run.update(destination_outcome="confirmed", stage="registry-finalization")
    try:
        _finalize_delivery(path, run, registry, attempt, error, receipt)
    except KeyboardInterrupt:
        # A registry commit may have completed. Both pending and success block replay.
        run.update(outcome="failed", error_code=UNCERTAIN)


def _finalize_delivery(path: Path, run: dict, registry: Registry, attempt: str,
                       error: DestinationError | None, receipt: dict[str, str] | None) -> None:
    try:
        final = record_outcome(
            path, run, attempted=True, error=error, receipt=receipt, registry_pending=receipt is not None,
        )
    except EvidenceError as exc:
        run.update(outcome="failed", error_code=str(exc))
        return
    run.update(final)
    try:
        if error is not None:
            registry.record_error(attempt, error)
        else:
            registry.succeed(attempt, final["receipt"])
    except (RegistryError, KeyboardInterrupt):
        # A pending or committed attempt continues to block replay after interruption.
        run.update(outcome="failed", error_code=UNCERTAIN)
        try:
            prepare(path, run)
        except EvidenceError:
            run["error_code"] = "EVIDENCE_FAILED"
        return

    if receipt is not None:
        completed = dict(run, stage="complete", outcome="success")
        try:
            prepare(path, completed)
        except EvidenceError as exc:
            run.update(outcome="failed", error_code=str(exc))
        else:
            run.update(completed)
