import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

import pytest

from src import evidence, workflow
from src.gui_controller import DraftController, DraftError
from src.input_validation import MAX_BYTES
from src.notion_client import DestinationError
from src.registry import RegistryError

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
OWNER = "first tab"
OTHER = "second tab"


def upload(controller, name="three-piece", owner=OWNER, previous=None):
    filename = f"{name}.json"
    return controller.upload(owner, previous, filename, (EXAMPLES / filename).read_bytes())


@pytest.fixture
def atelier(tmp_path):
    now = [0.0]
    clients = []

    def providers(source):
        notion, summary = workflow.mock_providers(source, EXAMPLES)
        notion.preflight = Mock(wraps=notion.preflight)
        notion.create_page = Mock(wraps=notion.create_page)
        clients.append(notion)
        return notion, Mock(wraps=summary)

    factory = Mock(side_effect=providers)
    return DraftController(tmp_path / "runs", provider_factory=factory, clock=lambda: now[0]), factory, clients, now


@pytest.mark.parametrize("name,count", [("three-piece", 78), ("two-piece", 66)])
def test_mock_handover_preserves_every_original_row(atelier, name, count):
    controller, factory, clients, _ = atelier
    initial = upload(controller, name)
    assert initial.stage == "upload"
    source = json.loads(initial.inspection.source_json)
    assert source == json.loads((EXAMPLES / initial.filename).read_bytes())
    assert len(source["specifications"]) == count
    assert controller.view(OWNER) == initial
    factory.assert_not_called()
    proposed = controller.generate(OWNER, initial.run_id)
    clients[0].preflight.assert_called_once()
    clients[0].create_page.assert_not_called()
    with pytest.raises(DraftError):
        controller.deliver(OWNER, initial.run_id, proposed.review, confirmed=False)
    finished = controller.deliver(OWNER, initial.run_id, proposed.review, confirmed=True)
    assert finished.outcome == "success" and finished.destination_outcome == "confirmed"
    assert finished.status == "Awaiting tailor review"
    assert finished.selected_bytes < finished.source_bytes
    assert finished.usage is finished.elapsed_seconds is finished.model is None
    clients[0].create_page.assert_called_once()
    stored = json.loads((controller.runs / f"{initial.run_id}.json").read_bytes())
    assert stored["source"] == source
    controller.clear(OWNER, initial.run_id)
    duplicate = upload(controller, name)
    assert duplicate.code == "DUPLICATE"
    factory.assert_called_once()


@pytest.mark.parametrize("name,code", [
    ("input_invalid_missing_id", "INPUT_MISSING_FIELD"),
    ("input_invalid_type", "INPUT_INVALID_TYPE"),
])
def test_bad_exports_are_rejected_before_provider_creation(atelier, name, code):
    controller, factory, _, _ = atelier
    assert upload(controller, name).code == code
    factory.assert_not_called()


def test_catalog_and_byte_limit_rejections(atelier):
    controller, factory, _, _ = atelier
    source = json.loads((EXAMPLES / "two-piece.json").read_bytes())
    source["specifications"][0]["option_ids"] = ["invalid-catalog-value"]
    invalid = controller.upload(OWNER, None, "invalid.json", json.dumps(source).encode())
    assert invalid.code == "INPUT_INVALID_VALUE"
    oversized = controller.upload(OWNER, invalid.run_id, "large.json", b"x" * (MAX_BYTES + 1))
    assert oversized.code == "INPUT_TOO_LARGE"
    factory.assert_not_called()


def test_changed_design_is_blocked_as_revision(atelier):
    controller, factory, _, _ = atelier
    initial = upload(controller)
    review = controller.generate(OWNER, initial.run_id).review
    controller.deliver(OWNER, initial.run_id, review, confirmed=True)
    source = json.loads(initial.inspection.source_json)
    row = next(row for row in source["specifications"] if row["field_id"] == "use")
    row["status"] = "suggested" if row["status"] == "selected" else "selected"
    revision = controller.upload(OWNER, initial.run_id, "revision.json", json.dumps(source).encode())
    assert revision.code == "REVISION_REQUIRES_REVIEW"
    factory.assert_called_once()


def test_mode_switch_invalidates_review_and_live_stays_disabled(atelier):
    controller, factory, clients, _ = atelier
    draft = upload(controller)
    review = controller.generate(OWNER, draft.run_id).review
    controller.set_mode(OWNER, draft.run_id, "live")
    assert controller.view(OWNER) is None
    with pytest.raises(DraftError, match="LIVE_DISABLED"):
        controller.upload(OWNER, None, draft.filename, draft.inspection.source_json, mode="live")
    with pytest.raises(DraftError):
        controller.deliver(OWNER, draft.run_id, review, confirmed=True)
    factory.assert_called_once()
    clients[0].create_page.assert_not_called()


def test_restart_or_other_tab_cannot_reuse_proposal(atelier):
    controller, factory, clients, _ = atelier
    draft = upload(controller)
    proposed = controller.generate(OWNER, draft.run_id)
    assert controller.view(OWNER) == proposed
    assert controller.view(OTHER) is None
    assert controller.foreign_draft(OTHER) == draft.run_id
    with pytest.raises(DraftError):
        controller.deliver(OTHER, draft.run_id, proposed.review, confirmed=True)
    with pytest.raises(DraftError):
        upload(controller, owner=OTHER)
    controller.clear(OTHER, draft.run_id, takeover=True)
    assert controller.view(OWNER) is None
    with pytest.raises(DraftError):
        controller.deliver(OWNER, draft.run_id, proposed.review, confirmed=True)
    assert upload(controller, owner=OTHER).inspection is not None
    factory.assert_called_once()
    clients[0].create_page.assert_not_called()


def test_replacement_and_cancellation_close_draft(atelier):
    controller, _, clients, _ = atelier
    first = upload(controller)
    review = controller.generate(OWNER, first.run_id).review
    second = upload(controller, "two-piece", previous=first.run_id)
    with pytest.raises(DraftError):
        controller.deliver(OWNER, first.run_id, review, confirmed=True)
    assert second.inspection is not None
    record = json.loads((controller.runs / f"{first.run_id}.json").read_bytes())
    assert record["outcome"] == "cancelled"
    clients[0].create_page.assert_not_called()


def test_stale_review_and_expiry(atelier):
    controller, _, clients, now = atelier
    first = upload(controller)
    old = controller.generate(OWNER, first.run_id).review
    second = upload(controller, previous=first.run_id)
    fresh = controller.generate(OWNER, second.run_id)
    with pytest.raises(DraftError, match="APPROVAL_INVALID"):
        controller.deliver(OWNER, second.run_id, old, confirmed=True)
    assert fresh.review_seconds == 600
    now[0] = 600
    assert controller.view(OWNER).review_seconds == 0
    expired = controller.deliver(OWNER, second.run_id, fresh.review, confirmed=True)
    assert expired.code == "REVIEW_EXPIRED"
    for client in clients:
        client.create_page.assert_not_called()


def test_concurrent_generate_and_deliver_are_claimed_once(atelier):
    controller, factory, clients, _ = atelier
    first = upload(controller)

    def attempt(action):
        try:
            return action()
        except DraftError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        proposals = list(pool.map(lambda _: attempt(lambda: controller.generate(OWNER, first.run_id)), range(2)))
        proposal, = (view for view in proposals if view is not None)
        results = list(pool.map(
            lambda _: attempt(lambda: controller.deliver(OWNER, first.run_id, proposal.review, confirmed=True)),
            range(2),
        ))
        finished, = (view for view in results if view is not None)
    assert finished.outcome == "success"
    factory.assert_called_once()
    clients[0].create_page.assert_called_once()


@pytest.mark.parametrize("failure,expected", [("evidence", "EVIDENCE_FAILED"), ("registry", "REGISTRY_FAILED")])
def test_failed_pre_post_writes_stop_delivery(atelier, monkeypatch, failure, expected):
    controller, _, clients, _ = atelier
    first = upload(controller)
    proposed = controller.generate(OWNER, first.run_id)
    if failure == "evidence":
        monkeypatch.setattr(workflow, "prepare_delivery", Mock(side_effect=evidence.EvidenceError(expected)))
    else:
        monkeypatch.setattr(workflow.Registry, "reserve", Mock(side_effect=RegistryError(expected)))
    result = controller.deliver(OWNER, first.run_id, proposed.review, confirmed=True)
    assert result.code == expected
    assert result.guidance
    assert not result.write_attempted
    clients[0].create_page.assert_not_called()


def test_uncertain_delivery_survives_fresh_controller_and_sanitizes_error(atelier):
    controller, factory, clients, _ = atelier
    first = upload(controller)
    proposed = controller.generate(OWNER, first.run_id)
    clients[0].create_page.side_effect = DestinationError("DESTINATION_UNCERTAIN", "raw diagnostic canary")
    result = controller.deliver(OWNER, first.run_id, proposed.review, confirmed=True)
    assert result.code == "DESTINATION_UNCERTAIN" and result.write_attempted
    assert "Design ID and Content Hash" in result.guidance
    assert "raw diagnostic" not in repr(result)
    restarted = DraftController(controller.runs, provider_factory=factory)
    assert upload(restarted, owner=OTHER).code == "DESTINATION_UNCERTAIN"
    clients[0].create_page.assert_called_once()
    factory.assert_called_once()


def test_invalid_mock_output_is_rejected(tmp_path):
    def invalid(source):
        notion, _ = workflow.mock_providers(source, EXAMPLES)
        return notion, lambda _: {"summary": "Missing source references"}

    controller = DraftController(tmp_path / "runs", provider_factory=invalid)
    draft = upload(controller)
    result = controller.generate(OWNER, draft.run_id)
    assert result.code == "LLM_MISSING_FIELD"
    assert result.review is None
    assert not result.write_attempted


def test_wrong_destination_never_reaches_preflight(tmp_path):
    wrong = Mock(target="12345678-1234-4234-8234-123456789abc")
    controller = DraftController(tmp_path / "runs", provider_factory=lambda _: (wrong, Mock()))
    draft = upload(controller)
    result = controller.generate(OWNER, draft.run_id)
    assert result.code == "APPROVAL_INVALID"
    wrong.preflight.assert_not_called()
    wrong.create_page.assert_not_called()
