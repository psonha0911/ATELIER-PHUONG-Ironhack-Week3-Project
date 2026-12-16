"""Durable delivery reservations for one local operator. No network or import-time I/O."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from time import time
from typing import Literal
from uuid import uuid4

from src.input_validation import Handover
from src.notion_client import MAX_RETRY_AFTER, DestinationError, FAILED, UNCERTAIN, page_url_for_storage
from src.output_validation import MOCK_TARGET, STATUS, content_hash, normalize_uuid


@dataclass(frozen=True)
class RetryApproval:
    """The operator's review applies to one specific rejection."""

    attempt_id: str
    reviewed: bool
    verified_no_page: bool
    approved: bool


class RegistryError(Exception):
    """Expose only safe decision fields for the operator and run evidence."""

    def __init__(self, code: str, *, attempt_id: str | None = None, status: int | None = None,
                 retry_after: int | None = None) -> None:
        self.code = code
        self.attempt_id = attempt_id
        self.status = status
        self.retry_after = retry_after
        super().__init__(code)


def _write_one(db: sqlite3.Connection, sql: str, values: tuple) -> None:
    """A skipped write must never authorize delivery or report a saved result."""
    if db.execute(sql, values).rowcount != 1:
        raise RegistryError("REGISTRY_FAILED")


class Registry:
    """Use the same runtime directory across runs. Each operation closes its connection."""

    def __init__(self, directory: Path, mode: Literal["mock", "live"], target: str, *,
                 clock: Callable[[], float] = time) -> None:
        try:
            target = normalize_uuid(target)
        except ValueError:
            raise RegistryError("REGISTRY_FAILED") from None
        if mode not in ("mock", "live") or (mode == "live" and target == MOCK_TARGET):
            raise RegistryError("REGISTRY_FAILED")
        self.path = directory / f"registry-{mode}.sqlite3"
        self._scope = (mode, target)
        self._clock = clock
        with self._transaction(initialize=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS attempts (
                    attempt_id TEXT PRIMARY KEY NOT NULL,
                    mode TEXT NOT NULL, data_source_id TEXT NOT NULL, design_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    state TEXT NOT NULL CHECK (state IN ('pending','success','failed','uncertain')),
                    current INTEGER NOT NULL DEFAULT 1 CHECK (current = 1 OR (current = 0 AND state = 'failed')),
                    page_id TEXT, url TEXT, status TEXT,
                    http_status INTEGER, retry_after INTEGER, retry_at REAL
                )
            """)
            db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS current_design
                ON attempts(mode, data_source_id, design_id) WHERE current = 1
            """)

    @contextmanager
    def _transaction(self, *, initialize: bool = False) -> Iterator[sqlite3.Connection]:
        try:
            if initialize:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            # Only initialization can create a file. Never recreate a lost DB during delivery.
            uri = self.path.resolve().as_uri() + ("?mode=rwc" if initialize else "?mode=rw")
            with closing(sqlite3.connect(uri, uri=True)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN IMMEDIATE")
                yield db
        except (sqlite3.Error, OSError, OverflowError):
            raise RegistryError("REGISTRY_FAILED") from None

    def _eligible(self, db: sqlite3.Connection, design_id: str, digest: str,
                  retry: RetryApproval | None) -> None:
        row = db.execute("""
            SELECT * FROM attempts WHERE mode=? AND data_source_id=? AND design_id=? AND current=1
        """, (*self._scope, design_id)).fetchone()
        if row is None:
            if retry is not None:
                raise RegistryError("INVALID_TRANSITION")
            return
        if row["state"] in ("pending", "uncertain"):
            raise RegistryError(UNCERTAIN)
        if row["content_hash"] != digest:
            raise RegistryError("REVISION_REQUIRES_REVIEW")
        if row["state"] == "success":
            raise RegistryError("DUPLICATE")
        if row["state"] != "failed":
            raise RegistryError("REGISTRY_FAILED")

        remaining = None
        if row["retry_at"] is not None:
            remaining = max(0, ceil(row["retry_at"] - self._clock()))
        if (remaining or retry is None or retry.attempt_id != row["attempt_id"]
                or retry.reviewed is not True or retry.verified_no_page is not True or retry.approved is not True):
            raise RegistryError(FAILED, attempt_id=row["attempt_id"], status=row["http_status"],
                                retry_after=remaining)

    def check(self, source: Handover, *, retry: RetryApproval | None = None) -> None:
        """Check eligibility before preflight or paid transformation. This grants no write permission."""
        with self._transaction() as db:
            self._eligible(db, source.design_id, content_hash(source), retry)

    def reserve(self, source: Handover, *, retry: RetryApproval | None = None) -> str:
        """After review, recheck under a write lock and return only after pending commits."""
        digest = content_hash(source)
        attempt = str(uuid4())
        with self._transaction() as db:
            self._eligible(db, source.design_id, digest, retry)
            if retry is not None:
                _write_one(db, "UPDATE attempts SET current=0 WHERE attempt_id=?", (retry.attempt_id,))
            _write_one(db, """
                INSERT INTO attempts (attempt_id, mode, data_source_id, design_id, content_hash, state)
                VALUES (?, ?, ?, ?, ?, 'pending')
            """, (attempt, *self._scope, source.design_id, digest))
        return attempt

    def _pending(self, db: sqlite3.Connection, attempt: str) -> sqlite3.Row:
        row = db.execute("""
            SELECT * FROM attempts WHERE mode=? AND data_source_id=? AND attempt_id=? AND state='pending'
        """, (*self._scope, attempt)).fetchone()
        if row is None:
            raise RegistryError("INVALID_TRANSITION")
        return row

    def succeed(self, attempt: str, receipt: dict[str, str]) -> None:
        """Bind the Notion client's validated receipt to this exact reservation."""
        with self._transaction() as db:
            row = self._pending(db, attempt)
            try:
                page_id = normalize_uuid(receipt["page_id"])
                url = page_url_for_storage(receipt["url"])
                if (normalize_uuid(receipt["data_source_id"]) != row["data_source_id"]
                        or normalize_uuid(receipt["design_id"]) != row["design_id"]
                        or receipt["content_hash"] != row["content_hash"] or receipt["status"] != STATUS):
                    raise RegistryError(UNCERTAIN)
            except (KeyError, TypeError, ValueError):
                raise RegistryError(UNCERTAIN) from None
            _write_one(db, """
                UPDATE attempts SET state='success', page_id=?, url=?, status=? WHERE attempt_id=?
            """, (page_id, url, STATUS, attempt))

    def record_error(self, attempt: str, error: DestinationError) -> None:
        """Only explicit POST rejections may become retryable. All ambiguity blocks replay."""
        status = error.status if type(error.status) is int else None
        delay = error.retry_after if status == 429 else None
        rejected = error.code == FAILED and status in (400, 401, 403, 404, 429)
        if delay is not None and (type(delay) is not int or not 0 <= delay <= MAX_RETRY_AFTER):
            rejected, delay = False, None
        with self._transaction() as db:
            self._pending(db, attempt)
            # Persist wall time so a new process observes the same deadline.
            deadline = self._clock() + delay if type(delay) is int else None
            _write_one(db, """
                UPDATE attempts SET state=?, http_status=?, retry_after=?, retry_at=? WHERE attempt_id=?
            """, ("failed" if rejected else "uncertain", status, delay, deadline, attempt))
