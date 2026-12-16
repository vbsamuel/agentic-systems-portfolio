"""Exercise read-only evidence surfaces and the catalog's failure paths."""

import hashlib
import io
import json
import runpy
import sys
import tempfile
import threading
import unittest
import warnings
from contextlib import closing, redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from agentic_portfolio.catalog import reconcile
from agentic_portfolio.catalog_flow import Cases, csv_records
from agentic_portfolio.causal_graph import native_graph, verify
from agentic_portfolio.event_journal import EventJournal
from agentic_portfolio.live_monitor import create_server
from agentic_portfolio.trace_spans import emit, stage_scope
from agentic_portfolio.workbench import build
from agentic_portfolio.workbench_projection import project


class EvidenceSurfaceTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.report = Path(folder.name) / "report.json"

    def test_missing_product_and_invalid_price_are_reviewable(self) -> None:
        with self.assertRaisesRegex(ValueError, "published: missing SKU"):
            reconcile([], [{"sku": "   "}])
        findings = reconcile(
            [{"sku": "a"}, {"sku": "b", "price": "12.0"}],
            [{"sku": "b", "price": "unknown"}, {"sku": "c"}],
        )
        self.assertIn(
            ("a", "page", "missing"), [(f.sku, f.field, f.observed) for f in findings]
        )
        self.assertIn(("c", "catalog_record"), [(f.sku, f.field) for f in findings])
        (issue,) = [f for f in findings if f.field == "price"]
        self.assertEqual(
            (issue.sku, issue.observed, issue.severity), ("b", "unknown", "high")
        )

    def test_bad_csv_and_invalid_closure_cannot_create_cases(self) -> None:
        source = self.report.with_suffix(".csv")
        source.write_text("id,title\na,Example\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "sku header"):
            csv_records(str(source))
        cases = Cases(":memory:")
        with closing(cases.db):
            with self.assertRaisesRegex(ValueError, "reviewer"):
                cases.resolve("id", " ", "checked", str(source), str(source))
            with self.assertRaisesRegex(ValueError, "unknown or closed"):
                cases.resolve("id", "reviewer", "checked", str(source), str(source))
            self.assertEqual(
                cases.db.execute("SELECT COUNT(*) FROM cases").fetchone(), (0,)
            )

    def test_causal_integrity(self) -> None:
        with self.assertRaisesRegex(ValueError, "cross-run"):
            native_graph("local", [{"run_id": "other"}])
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            native_graph(
                "local",
                [{"run_id": "local", "event_id": "child", "parent_id": "missing"}],
            )
        loop = {
            "id": "a",
            "parent_id": "a",
            "kind": "validation_started",
            "observation": {},
        }
        with self.assertRaisesRegex(ValueError, "cycle"):
            verify({"nodes": [loop]})
        with self.assertRaisesRegex(ValueError, "causal cycle"):
            project({"run_id": "local"}, {"nodes": [loop]})
        with self.assertRaisesRegex(ValueError, "duplicate native"):
            project({"run_id": "local"}, {"nodes": [loop, loop]})

    def test_cli_argv_and_read_only_export(self) -> None:
        destination = self.report.with_suffix(".html")
        self.report.write_text("[]")
        with self.assertRaisesRegex(ValueError, "must be an object"):
            build(self.report, destination)
        destination.write_text("preserve")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            build(destination, destination)
        self.assertEqual(destination.read_text(), "preserve")
        self.report.write_text(
            json.dumps(
                {
                    "run_id": "local",
                    "events": [{"stage": "approval", "accepted": False}],
                }
            )
        )
        args = ["workbench", "--report", str(self.report), "--output", str(destination)]
        output = io.StringIO()
        with (
            patch.object(sys, "argv", args),
            redirect_stdout(output),
            warnings.catch_warnings(),
        ):
            warnings.filterwarnings(
                "ignore", message=".*found in sys.modules.*", category=RuntimeWarning
            )
            runpy.run_module("agentic_portfolio.workbench", run_name="__main__")
        self.assertEqual(json.loads(output.getvalue())["workbench"], str(destination))
        self.assertIn('"accepted": false', destination.read_text(encoding="utf-8"))

    def test_monitor_cli_interrupt_closes_local_socket(self) -> None:
        args = ["monitor", "--report", str(self.report), "--port", "0"]
        output = io.StringIO()
        bound = []

        def interrupt(server: ThreadingHTTPServer) -> None:
            bound.append(server)
            raise KeyboardInterrupt

        with (
            patch.object(sys, "argv", args),
            patch.object(ThreadingHTTPServer, "serve_forever", interrupt),
            redirect_stdout(output),
            warnings.catch_warnings(),
        ):
            warnings.filterwarnings(
                "ignore", message=".*found in sys.modules.*", category=RuntimeWarning
            )
            runpy.run_module("agentic_portfolio.live_monitor", run_name="__main__")
        self.assertTrue(json.loads(output.getvalue())["read_only"])
        self.assertEqual(bound[0].fileno(), -1)

    def test_monitor_rejects_unavailable_or_corrupt_evidence(self) -> None:
        with self.assertRaisesRegex(ValueError, "poll interval"):
            create_server(self.report, port=0, interval_ms=0)
        server = create_server(self.report, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"

        def rejected(path: str, code: int, reason: str) -> None:
            with self.assertRaises(HTTPError) as caught:
                with urlopen(base + path, timeout=5):
                    self.fail("invalid evidence was served")
            with closing(caught.exception) as response:
                self.assertEqual(response.code, code)
                self.assertEqual(json.load(response)["error"], reason)

        try:
            self.report.write_text("{}")
            rejected("/api/run", 503, "evidence_unavailable")
            self.report.write_text(json.dumps({"run_id": "a"}))
            rejected("/api/events", 404, "journal_not_found")
            path = self.report.with_suffix(".events.sqlite3")
            journal = EventJournal(path)
            parent = journal.append("a", "stage_started", {"name": "engineering"})[
                "event_id"
            ]
            journal.append("b", "stage_started", {"name": "other"})
            with stage_scope(journal, "a", parent):
                child = emit("validation_started", {})
            self.assertIsNone(emit("validation_completed", {}))
            with urlopen(base + "/api/events", timeout=5) as response:
                raw = response.read()
                self.assertEqual(
                    response.headers["X-Evidence-Digest"],
                    hashlib.sha256(raw).hexdigest(),
                )
                events = json.loads(raw)["events"]
                self.assertEqual(
                    [event["event_id"] for event in events], [parent, child]
                )
                self.assertEqual(events[-1]["parent_id"], parent)
            with journal.connect() as db:
                db.execute("UPDATE events SET payload='{}' WHERE event_id=?", (parent,))
            for path_name in ("/api/events", "/"):
                rejected(path_name, 409, "journal_integrity_failure")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
