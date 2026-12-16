"""Append-only SQLite execution journal with explicit event IDs and hash links.

SQLite WAL provides transactional append and serializes concurrent writers.
Event payloads must exclude secrets; this journal is not a credential vault.
"""

import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any


def canonical(value: Any) -> str:
    """Serialize event fields for deterministic hashing and signing."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class EventJournal:
    """Store causally linked events under a global hash chain."""

    def __init__(self, path: str | Path) -> None:
        """Create the journal directory, event table and per-run index if absent."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, event_id TEXT NOT NULL UNIQUE, parent_id TEXT, kind TEXT NOT NULL, payload TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE, created_ns INTEGER NOT NULL)"
            )
            db.execute("CREATE INDEX IF NOT EXISTS ix_events_run ON events(run_id,seq)")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a transactional writer and release its file handle on exit."""
        db = sqlite3.connect(self.path, timeout=15)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
        finally:
            db.close()

    def append(
        self,
        run_id: str,
        kind: str,
        payload: dict[str, Any],
        parent_id: str | None = None,
    ) -> dict[str, str]:
        """Atomically link an event to the current journal head."""
        if not run_id or not kind or not isinstance(payload, dict):
            raise ValueError("invalid journal event")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                parent_id
                and not db.execute(
                    "SELECT 1 FROM events WHERE event_id=? AND run_id=?",
                    (parent_id, run_id),
                ).fetchone()
            ):
                raise ValueError("parent event missing or cross-run")
            last = db.execute(
                "SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            previous = last[0] if last else "GENESIS"
            event_id = str(uuid.uuid4())
            created_ns = time.time_ns()
            body = {
                "run_id": run_id,
                "event_id": event_id,
                "parent_id": parent_id,
                "kind": kind,
                "payload": payload,
                "previous_hash": previous,
                "created_ns": created_ns,
            }
            digest = hashlib.sha256(canonical(body).encode()).hexdigest()
            db.execute(
                "INSERT INTO events(run_id,event_id,parent_id,kind,payload,previous_hash,event_hash,created_ns) VALUES(?,?,?,?,?,?,?,?)",
                (
                    run_id,
                    event_id,
                    parent_id,
                    kind,
                    canonical(payload),
                    previous,
                    digest,
                    created_ns,
                ),
            )
            return {"event_id": event_id, "event_hash": digest}

    def read(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """Read events only after verifying the complete snapshot."""
        return self.verified_read(self.path, run_id)

    @staticmethod
    def verified_read(
        path: str | Path, run_id: str | None = None, *, expected_head: str | None = None
    ) -> list[dict[str, Any]]:
        """Verify all stored rows before filtering, optionally pinning an external head."""
        uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
        previous = "GENESIS"
        seen: dict[str, str] = {}
        result = []
        with closing(sqlite3.connect(uri, uri=True, timeout=15)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT seq,run_id,event_id,parent_id,kind,payload,previous_hash,event_hash,created_ns FROM events ORDER BY seq"
            )
            for seq, record in enumerate(rows, 1):
                row = dict(record)
                raw = row["payload"]
                row["payload"] = json.loads(raw)
                if seq != row["seq"] or canonical(row["payload"]) != raw:
                    raise ValueError("journal hash chain broken")
                body = {
                    k: row[k]
                    for k in (
                        "run_id",
                        "event_id",
                        "parent_id",
                        "kind",
                        "payload",
                        "previous_hash",
                        "created_ns",
                    )
                }
                if (
                    row["previous_hash"] != previous
                    or hashlib.sha256(canonical(body).encode()).hexdigest()
                    != row["event_hash"]
                ):
                    raise ValueError("journal hash chain broken")
                parent = row["parent_id"]
                if parent and seen.get(parent) != row["run_id"]:
                    raise ValueError("invalid causal parent")
                seen[row["event_id"]] = row["run_id"]
                previous = row["event_hash"]
                if run_id is None or row["run_id"] == run_id:
                    result.append(row)
        if expected_head is not None and previous != expected_head:
            raise ValueError("journal head mismatch")
        return result

    def verify(self, *, expected_head: str | None = None) -> bool:
        """Check the chain against an optional trusted checkpoint."""
        self.verified_read(self.path, expected_head=expected_head)
        return True
