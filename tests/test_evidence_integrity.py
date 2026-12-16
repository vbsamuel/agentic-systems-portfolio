"""Tamper and qualification regression checks."""

import hashlib
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from agentic_portfolio.approval_grants import issue, verify
from agentic_portfolio.event_journal import EventJournal
from agentic_portfolio.release_gate import CAPABILITIES, assess


class EvidenceIntegrityTests(unittest.TestCase):
    def test_one_byte_grant_change_and_ambiguous_expiry(self):
        key = secrets.token_hex(32)
        fields = dict(run_id="run", decision_digest="digest")
        grant = issue(
            key, **fields, reviewer="a", expires_at=500, scope="catalog:publish"
        )
        for field, value in (
            ("reviewer", "b"),
            ("expires_at", 500.1),
            ("scope", "catalog:publisH"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(key, {**grant, field: value}, **fields, now=300)

    def test_foreign_run_tamper_and_truncation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "ledger.sqlite3"
            journal = EventJournal(path)
            journal.append("one", "begin", {})
            head = journal.append("two", "begin", {"n": 1})["event_hash"]
            self.assertTrue(journal.verify(expected_head=head))
            with closing(sqlite3.connect(path, isolation_level=None)) as db:
                for payload in ('{"n":2}', '{"n":1} '):
                    db.execute("UPDATE events SET payload=? WHERE seq=2", (payload,))
                    with self.assertRaisesRegex(ValueError, "hash chain"):
                        EventJournal.verified_read(path, "one")
                db.execute("DELETE FROM events WHERE seq=2")
                with self.assertRaisesRegex(ValueError, "head mismatch"):
                    journal.verify(expected_head=head)

    def test_environment_must_be_explicit_and_artifact_nonempty(self):
        with tempfile.TemporaryDirectory() as temp:
            artifact = Path(temp) / "result"
            artifact.write_bytes(b"")
            item = dict(
                system="engineering",
                capability=CAPABILITIES[0],
                evidence_file=artifact.name,
                evidence_sha256=hashlib.sha256(b"").hexdigest(),
            )
            for label in (
                "Fixture",
                "mock ",
                "simulation",
                "unknown",
                "local-integrations",
            ):
                item["environment"] = label
                errors = assess({"evidence": [item]}, temp)["gates"][0]["errors"]
                self.assertIn("NOT_PRODUCTION_PATH", errors)
                self.assertIn("EMPTY_ARTIFACT", errors)
