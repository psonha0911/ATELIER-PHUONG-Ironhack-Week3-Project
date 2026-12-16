"""Local SQLite delivery safeguards. All files live under pytest temporary paths."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import pytest

from src.input_validation import Handover, load_handover
from src.notion_client import DestinationError, FAILED, UNCERTAIN, NotionClient, validate_receipt
from src.output_validation import MOCK_TARGET, build_payload, content_hash
from src.registry import Registry, RegistryError, RetryApproval


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def source() -> Handover:
    return load_handover(EXAMPLES / "three-piece.json")


@pytest.fixture
def receipt() -> dict[str, str]:
    page = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
    payload = json.loads((EXAMPLES / "notion_request_illustrative.json").read_bytes())
    return validate_receipt(page, payload)


@pytest.fixture
def registry(tmp_path: Path) -> Registry:
    return Registry(tmp_path, "mock", MOCK_TARGET)


def rows(registry: Registry) -> list[sqlite3.Row]:
    with closing(sqlite3.connect(registry.path)) as db:
        db.row_factory = sqlite3.Row
        return db.execute("SELECT * FROM attempts ORDER BY rowid").fetchall()


def reject(status: int = 400, delay: int | None = None) -> DestinationError:
    return DestinationError(FAILED, "synthetic", status, delay)


def http_response(status: int, delay: str | None = None) -> Mock:
    reply = Mock(status_code=status, headers={} if delay is None else {"Retry-After": delay})
    reply.json.return_value = None
    return reply


def approval(attempt: str) -> RetryApproval:
    return RetryApproval(attempt, reviewed=True, verified_no_page=True, approved=True)


def test_success_and_revision_after_restart(tmp_path: Path, registry: Registry, source: Handover,
                                            receipt: dict[str, str]) -> None:
    registry.check(source)
    assert rows(registry) == []
    attempt = registry.reserve(source)
    registry.succeed(attempt, receipt)
    reopened = Registry(tmp_path, "mock", MOCK_TARGET.replace("-", ""))
    source.specifications.reverse()
    for operation in (reopened.check, reopened.reserve):
        with pytest.raises(RegistryError, match="DUPLICATE"):
            operation(source)
    changed = load_handover(EXAMPLES / "two-piece.json")
    changed.design_id = source.design_id
    for operation in (reopened.check, reopened.reserve):
        with pytest.raises(RegistryError, match="REVISION_REQUIRES_REVIEW"):
            operation(changed)
    record, = rows(reopened)
    assert record["state"] == "success" and record["content_hash"] == content_hash(source)
    for key, value in receipt.items():
        assert record[key] == value


def test_isolation(tmp_path: Path, source: Handover) -> None:
    target = str(uuid4())
    mock = Registry(tmp_path, "mock", target)
    live = Registry(tmp_path, "live", target)
    assert mock.path != live.path
    mock.reserve(source)
    live.reserve(source)
    Registry(tmp_path, "live", str(uuid4())).reserve(source)
    source.design_id = str(uuid4())
    live.reserve(source)
    assert len(rows(mock)) == 1 and len(rows(live)) == 3


@pytest.mark.parametrize("mode,target", [
    ("live", MOCK_TARGET), ("mock", "bad"), ("../unsafe", MOCK_TARGET),
])
def test_invalid_scope(tmp_path: Path, mode: str, target: str) -> None:
    with pytest.raises(RegistryError, match="REGISTRY_FAILED"):
        Registry(tmp_path, mode, target)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("failure", [
    None, DestinationError(UNCERTAIN, "timeout"), DestinationError(UNCERTAIN, "receipt", 200),
    reject(409), reject(500), reject(429, -1), reject(429, True), reject(302),
])
def test_replay_blocked(tmp_path: Path, registry: Registry, source: Handover,
                        failure: DestinationError | None) -> None:
    attempt = registry.reserve(source)
    if failure:
        registry.record_error(attempt, failure)
    restored = Registry(tmp_path, "mock", MOCK_TARGET)
    for operation in (restored.check, restored.reserve):
        with pytest.raises(RegistryError, match=UNCERTAIN):
            operation(source, retry=approval(attempt))
    assert rows(restored)[0]["state"] == ("uncertain" if failure else "pending")


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429])
def test_retry_requires_current_review_and_keeps_history(registry: Registry, source: Handover,
                                                         status: int) -> None:
    first = registry.reserve(source)
    registry.record_error(first, reject(status))
    for permission in (None, RetryApproval(first, False, True, True), RetryApproval(first, True, False, True),
                       RetryApproval(first, True, True, False), RetryApproval(first, True, True, 1)):
        with pytest.raises(RegistryError, match=FAILED) as error:
            registry.check(source, retry=permission)
        assert error.value.attempt_id == first and error.value.status == status
        with pytest.raises(RegistryError, match=FAILED):
            registry.reserve(source, retry=permission)
    registry.check(source, retry=approval(first))
    second = registry.reserve(source, retry=approval(first))
    assert first != second
    with pytest.raises(RegistryError, match="INVALID_TRANSITION"):
        registry.record_error(first, reject())
    registry.record_error(second, reject())
    with pytest.raises(RegistryError, match=FAILED):
        registry.reserve(source, retry=approval(first))
    previous, current = rows(registry)
    assert previous["state"] == current["state"] == "failed"
    assert previous["http_status"] == status and previous["attempt_id"] == first


def test_retry_after_survives_restart(tmp_path: Path, source: Handover, receipt: dict[str, str]) -> None:
    clock = Mock(return_value=1000.5)
    registry = Registry(tmp_path, "mock", MOCK_TARGET, clock=clock)
    first = registry.reserve(source)
    registry.record_error(first, reject(429, 60))
    restored = Registry(tmp_path, "mock", MOCK_TARGET, clock=clock)
    clock.return_value = 1060.4
    for operation in (restored.check, restored.reserve):
        with pytest.raises(RegistryError, match=FAILED) as error:
            operation(source, retry=approval(first))
        assert error.value.retry_after == 1
    clock.return_value = 1060.5
    with pytest.raises(RegistryError, match=FAILED):
        restored.reserve(source)
    second = restored.reserve(source, retry=approval(first))
    restored.succeed(second, receipt)
    previous, current = rows(restored)
    assert previous["retry_after"] == 60 and current["state"] == "success"


@pytest.mark.parametrize("header,parsed", [
    (None, None), ("00000000000", 0), ("00000000060", 60),
    ("synthetic malformed value", "invalid"), ("Wed, 16 Dec 2026 10:00:00 GMT", "invalid"),
    ("", "invalid"), ("100000000000", "invalid"),
])
def test_post_header_retry_boundary_survives_restart(tmp_path: Path, source: Handover,
                                                     header: str | None, parsed: int | str | None) -> None:
    clock = Mock(return_value=1000.5)
    registry = Registry(tmp_path, "mock", MOCK_TARGET, clock=clock)
    attempt = registry.reserve(source)
    http = Mock()
    http.post.return_value = http_response(429, delay=header)
    client = NotionClient(http, MOCK_TARGET)
    summary = valid_summary()
    with pytest.raises(DestinationError) as destination:
        client.create_page(
            build_payload(source, summary, MOCK_TARGET), source, summary,
            confirmed=True, reserved=True,
        )
    assert destination.value.retry_after == parsed
    registry.record_error(attempt, destination.value)
    reopened = Registry(tmp_path, "mock", MOCK_TARGET, clock=clock)
    record, = rows(reopened)
    if parsed == "invalid":
        assert record["state"] == "uncertain" and record["retry_after"] is None
        clock.return_value += 10**12
        with pytest.raises(RegistryError, match=UNCERTAIN):
            reopened.reserve(source, retry=approval(attempt))
    else:
        assert record["state"] == "failed" and record["retry_after"] == parsed
        if parsed:
            clock.return_value = 1060.499
            with pytest.raises(RegistryError, match=FAILED) as blocked:
                reopened.reserve(source, retry=approval(attempt))
            assert blocked.value.retry_after == 1
            clock.return_value = 1060.5
        with pytest.raises(RegistryError, match=FAILED):
            reopened.reserve(source)
        assert reopened.reserve(source, retry=approval(attempt)) != attempt
    http.post.assert_called_once()


def valid_summary() -> dict[str, object]:
    return {"summary": "Three-piece lounge suit.", "source_field_ids": ["cut", "type", "lower", "pieces"]}


@pytest.mark.parametrize("retry", [False, True])
def test_concurrent_reservation(tmp_path: Path, registry: Registry, source: Handover, retry: bool) -> None:
    barrier = Barrier(2)
    permission = None
    if retry:
        first = registry.reserve(source)
        registry.record_error(first, reject())
        permission = approval(first)

    def compete() -> str:
        reopened = Registry(tmp_path, "mock", MOCK_TARGET)
        reopened.check(source, retry=permission)
        barrier.wait(timeout=5)
        try:
            reopened.reserve(source, retry=permission)
        except RegistryError as error:
            return error.code
        return "reserved"

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(compete) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [UNCERTAIN, "reserved"]
    assert [row["state"] for row in rows(registry)] == (["failed", "pending"] if retry else ["pending"])


@pytest.mark.parametrize("state", ["success", "failed", "uncertain", "missing"])
def test_no_terminal_overwrite(registry: Registry, source: Handover, receipt: dict[str, str], state: str) -> None:
    attempt = str(uuid4()) if state == "missing" else registry.reserve(source)
    if state == "success":
        registry.succeed(attempt, receipt)
    elif state == "failed":
        registry.record_error(attempt, reject())
    elif state == "uncertain":
        registry.record_error(attempt, DestinationError(UNCERTAIN, "timeout"))
    before = rows(registry)
    with pytest.raises(RegistryError, match="INVALID_TRANSITION"):
        registry.succeed(attempt, receipt)
    with pytest.raises(RegistryError, match="INVALID_TRANSITION"):
        registry.record_error(attempt, reject())
    assert rows(registry) == before


@pytest.mark.parametrize("field", ["design_id", "content_hash", "data_source_id", "url", "page_id", "status"])
def test_bad_receipt_preserves_pending(registry: Registry, source: Handover,
                                       receipt: dict[str, str], field: str) -> None:
    attempt = registry.reserve(source)
    receipt[field] = "invalid" if field == "page_id" else str(uuid4())
    with pytest.raises(RegistryError, match=UNCERTAIN):
        registry.succeed(attempt, receipt)
    assert rows(registry)[0]["state"] == "pending"


def test_reservation_rollback(registry: Registry, source: Handover) -> None:
    first = registry.reserve(source)
    registry.record_error(first, reject())
    before = rows(registry)
    with closing(sqlite3.connect(registry.path)) as db:
        db.execute("""CREATE TRIGGER stop_insert BEFORE INSERT ON attempts
                      BEGIN SELECT RAISE(ABORT, 'private diagnostic'); END""")
    with pytest.raises(RegistryError) as error:
        registry.reserve(source, retry=approval(first))
    assert str(error.value) == "REGISTRY_FAILED"
    assert rows(registry) == before
    with pytest.raises(RegistryError, match=FAILED):
        registry.check(source)


def test_receipt_storage_failure(registry: Registry, source: Handover, receipt: dict[str, str]) -> None:
    attempt = registry.reserve(source)
    with closing(sqlite3.connect(registry.path)) as db:
        db.execute("""CREATE TRIGGER stop_update BEFORE UPDATE ON attempts
                      BEGIN SELECT RAISE(ABORT, 'private diagnostic'); END""")
    with pytest.raises(RegistryError, match="REGISTRY_FAILED"):
        registry.succeed(attempt, receipt)
    assert rows(registry)[0]["state"] == "pending"
    with pytest.raises(RegistryError, match=UNCERTAIN):
        registry.reserve(source)


def test_corrupt_database_is_not_reset(tmp_path: Path, registry: Registry, source: Handover) -> None:
    registry.path.write_bytes(b"invalid SQLite file")
    with pytest.raises(RegistryError, match="REGISTRY_FAILED"):
        registry.reserve(source)
    with pytest.raises(RegistryError, match="REGISTRY_FAILED"):
        Registry(tmp_path, "mock", MOCK_TARGET)
    assert registry.path.read_bytes() == b"invalid SQLite file"


@pytest.mark.parametrize("operation", ["reserve", "success", "failed"])
def test_silent_sqlite_noop_is_not_success(registry: Registry, source: Handover,
                                           receipt: dict[str, str], operation: str) -> None:
    if operation != "reserve":
        attempt = registry.reserve(source)
    event = "INSERT" if operation == "reserve" else "UPDATE"
    with closing(sqlite3.connect(registry.path)) as db:
        db.execute(f"""CREATE TRIGGER skip_write BEFORE {event} ON attempts
                       BEGIN SELECT RAISE(IGNORE); END""")
    with pytest.raises(RegistryError, match="REGISTRY_FAILED"):
        if operation == "reserve":
            registry.reserve(source)
        elif operation == "success":
            registry.succeed(attempt, receipt)
        else:
            registry.record_error(attempt, reject())
    assert [row["state"] for row in rows(registry)] == ([] if operation == "reserve" else ["pending"])


def test_wrong_destination_cannot_finish_reservation(tmp_path: Path, registry: Registry,
                                                     source: Handover) -> None:
    attempt = registry.reserve(source)
    other = Registry(tmp_path, "mock", str(uuid4()))
    with pytest.raises(RegistryError, match="INVALID_TRANSITION"):
        other.record_error(attempt, reject())
    assert rows(registry)[0]["state"] == "pending"


def test_retry_cannot_change_content(registry: Registry, source: Handover) -> None:
    first = registry.reserve(source)
    registry.record_error(first, reject())
    changed = load_handover(EXAMPLES / "two-piece.json")
    changed.design_id = source.design_id
    with pytest.raises(RegistryError, match="REVISION_REQUIRES_REVIEW"):
        registry.reserve(changed, retry=approval(first))
    assert rows(registry)[0]["state"] == "failed"
