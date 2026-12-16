"""Process-local draft ownership for the offline atelier interface."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import monotonic

from src.evidence import EvidenceError, new_run, prepare
from src.input_validation import Handover, InputError, compact_json
from src.llm_transform import TransformError
from src.notion_client import DestinationError, NotionClient
from src.operator_messages import operator_guidance
from src.output_validation import MOCK_TARGET, PayloadError, SummaryError
from src.registry import RegistryError
from src.workflow import ROOT, RUNS, Inspection, Review, Workflow, WorkflowError, mock_providers

ProviderFactory = Callable[[dict], tuple[NotionClient, Callable[[Handover], dict]]]


class DraftError(Exception):
    """Expose a stable action error without private diagnostics."""


@dataclass(frozen=True)
class DraftView:
    run_id: str
    filename: str
    upload_size: int
    stage: str
    inspection: Inspection | None
    review: Review | None
    review_seconds: int
    outcome: str | None
    code: str | None
    guidance: str | None
    write_attempted: bool
    destination_outcome: str | None
    status: str | None
    source_bytes: int | None
    selected_bytes: int | None
    model: str | None
    usage: dict | None
    elapsed_seconds: float | None
    retry_after: int | None


@dataclass
class _Draft:
    owner: str
    run: dict
    workflow: Workflow
    filename: str
    size: int
    inspection: Inspection | None = None
    review: Review | None = None
    finished: bool = False


class DraftController:
    """Hold a single server-owned draft. Only its tab can generate or deliver."""

    def __init__(self, runs: Path = RUNS, *, provider_factory: ProviderFactory | None = None,
                 clock: Callable[[], float] = monotonic) -> None:
        self.runs = runs
        self._providers = provider_factory or (lambda source: mock_providers(source, ROOT / "examples"))
        self._clock = clock
        self._lock = Lock()
        self._draft: _Draft | None = None

    def view(self, owner: str) -> DraftView | None:
        with self._lock:
            draft = self._draft
            return self._view(draft) if draft is not None and draft.owner == owner else None

    def foreign_draft(self, owner: str) -> str | None:
        with self._lock:
            draft = self._draft
            return draft.run["run_id"] if draft is not None and draft.owner != owner else None

    def upload(self, owner: str, previous: str | None, filename: str, data: bytes, *,
               mode: str = "mock", size: int | None = None) -> DraftView:
        with self._lock:
            self._clear(owner, previous)
            if mode != "mock":
                raise DraftError("LIVE_DISABLED")
            run = new_run("mock")
            flow = Workflow(run, MOCK_TARGET, runs=self.runs, clock=self._clock)
            draft = _Draft(owner, run, flow, filename, len(data) if size is None else size)
            self._draft = draft
            try:
                draft.inspection = flow.inspect(data)
            except Exception as exc:
                self._fail(draft, exc)
            return self._view(draft)

    def set_mode(self, owner: str, run_id: str | None, mode: str) -> None:
        if mode not in ("mock", "live"):
            raise DraftError("APPROVAL_INVALID")
        self.clear(owner, run_id)

    def clear(self, owner: str, run_id: str | None, *, takeover: bool = False) -> None:
        with self._lock:
            self._clear(owner, run_id, takeover=takeover)

    def _clear(self, owner: str, run_id: str | None, *, takeover: bool = False) -> None:
        if self._draft is None and run_id is None:
            return
        draft = self._require(owner, run_id, takeover=takeover)
        try:
            if not draft.finished and (draft.review is None or draft.workflow.review_seconds_remaining()):
                draft.workflow.cancel()
        except WorkflowError:
            # The review timer can expire between the lifetime check and cancellation.
            if draft.workflow.review_seconds_remaining():
                raise
        except EvidenceError as exc:
            self._fail(draft, exc)
            raise DraftError("EVIDENCE_FAILED") from None
        finally:
            draft.workflow.close()
        self._draft = None

    def _require(self, owner: str, run_id: str | None, *, takeover: bool = False) -> _Draft:
        draft = self._draft
        if draft is None or draft.run["run_id"] != run_id or (draft.owner != owner and not takeover):
            raise DraftError("APPROVAL_INVALID")
        return draft

    def generate(self, owner: str, run_id: str) -> DraftView:
        with self._lock:
            draft = self._require(owner, run_id)
            if draft.finished or draft.inspection is None or draft.review is not None:
                raise DraftError("APPROVAL_INVALID")
            try:
                source = json.loads(draft.inspection.source_json)
                notion, summary = self._providers(source)
                draft.review = draft.workflow.prepare_review(
                    notion_factory=lambda _: notion, mock_summary=summary,
                )
            except Exception as exc:
                self._fail(draft, exc)
            return self._view(draft)

    def deliver(self, owner: str, run_id: str, review: Review, *, confirmed: bool) -> DraftView:
        with self._lock:
            draft = self._require(owner, run_id)
            if draft.finished or review is None or review is not draft.review or confirmed is not True:
                raise DraftError("APPROVAL_INVALID")
            try:
                approval = draft.workflow.approve_delivery(review)
                draft.workflow.deliver(approval)
                draft.finished = True
            except Exception as exc:
                self._fail(draft, exc)
            return self._view(draft)

    def _fail(self, draft: _Draft, error: Exception) -> None:
        run = draft.run
        run.update(outcome="failed", error_code=_error_code(error))
        if isinstance(error, (DestinationError, RegistryError)):
            run.update(http_status=error.status, retry_after=error.retry_after)
        draft.finished = True
        draft.workflow.close()
        try:
            prepare(self.runs / f"{run['run_id']}.json", run)
        except EvidenceError:
            run.update(error_code="EVIDENCE_FAILED", stage="evidence")

    @staticmethod
    def _view(draft: _Draft) -> DraftView:
        run = draft.run
        code = run["error_code"]
        stage = "upload"
        if draft.inspection is not None:
            if draft.finished:
                stage = "result"
            elif draft.review is not None:
                stage = "review"
        source_bytes = selected_bytes = None
        if "selected" in run and "source" in run:
            source_bytes = len(compact_json(run["source"]).encode("utf-8"))
            selected_bytes = len(compact_json(run["selected"]).encode("utf-8"))
        return DraftView(
            run["run_id"], draft.filename, draft.size, stage, draft.inspection, draft.review,
            draft.workflow.review_seconds_remaining() if stage == "review" else 0,
            run["outcome"] if draft.finished else None, code,
            operator_guidance(code, run["stage"], write_attempted=run["destination_write_attempted"]) if code else None,
            run["destination_write_attempted"], run.get("destination_outcome"), run.get("receipt", {}).get("status"),
            source_bytes, selected_bytes, run.get("model"), run.get("usage"), run.get("elapsed_seconds"),
            run.get("retry_after") if type(run.get("retry_after")) is int else None,
        )


def _error_code(error: Exception) -> str:
    if isinstance(error, (InputError, SummaryError, TransformError, RegistryError, DestinationError)):
        return error.code
    if isinstance(error, WorkflowError):
        return str(error)
    if isinstance(error, EvidenceError):
        return "EVIDENCE_FAILED"
    if isinstance(error, PayloadError):
        return "INVALID_PAYLOAD"
    return "INTERNAL_ERROR"
