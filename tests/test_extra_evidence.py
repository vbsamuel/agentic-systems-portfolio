"""Fault injection for evidence boundaries. All artifacts are private test fixtures."""

import hashlib
import io
import json
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from agentic_portfolio import approval_grants, evaluate, release_gate, ssh_approval
from agentic_portfolio import export_qualification as exporter
from agentic_portfolio import external_conformance as external
from agentic_portfolio import operator_workbench_acceptance as acceptance
from agentic_portfolio.effect_ledger import EffectLedger
from agentic_portfolio.event_journal import EventJournal, canonical
from agentic_portfolio.orchestrator import Queue
from agentic_portfolio.repair_agent import git
from agentic_portfolio.workbench_projection import project


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.report = self.root / "run.json"
        self.output = self.root / "out.json"
        self.signers = self.root / "reviewers"
        self.signers.write_text("fixture")
        self.args = [
            "--report",
            self.report,
            "--output",
            self.output,
            "--allowed-signers",
            self.signers,
        ]

    def cli(self, module, expected, *args):
        stdout = io.StringIO()
        with (
            patch.object(sys, "argv", [module.__name__, *map(str, args)]),
            redirect_stdout(stdout),
            warnings.catch_warnings(),
        ):
            warnings.filterwarnings(
                "ignore", message=".*found in sys.modules.*", category=RuntimeWarning
            )
            with self.assertRaises(SystemExit) as raised:
                runpy.run_module(module.__name__, run_name="__main__")
            self.assertEqual(raised.exception.code, expected, stdout.getvalue())
        return json.loads(stdout.getvalue())

    def test_reject_invalid_fields_and_ssh_faults(self):
        attrs = dict(
            run_id="run",
            decision_digest="decision",
            scope="catalog:publish",
            reviewer="test",
            expires_at=12,
        )
        bind = dict(run_id="run", decision_digest="decision")
        with self.assertRaisesRegex(ValueError, "invalid approval"):
            approval_grants.grant_message(**{**attrs, "reviewer": ""})
        with self.assertRaisesRegex(ValueError, "signing key"):
            approval_grants.issue("short", **attrs)
        with self.assertRaisesRegex(ValueError, "malformed"):
            approval_grants.verify("short", {}, **bind)
        with self.assertRaisesRegex(ValueError, "not found"):
            ssh_approval.sign(self.report, **attrs)
        for code, reason in ((1, "signing failed"), (0, "did not return")):
            with (
                patch.object(
                    subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(
                        [], code, b"", b"unavailable"
                    ),
                ),
                self.assertRaisesRegex(ValueError, reason),
            ):
                ssh_approval.sign(self.signers, **attrs)
        for grant in ({}, {**attrs, "auth_type": "unexpected", "signature": ""}):
            with self.assertRaises(ValueError):
                ssh_approval.verify(self.signers, grant, **bind)

    def test_ledger_rejects_identity_collision_and_unknown_states(self):
        ledger = EffectLedger(self.root / "effects")
        ledger.prepare("effect", "run", "digest", {})
        with self.assertRaisesRegex(ValueError, "collision"):
            ledger.prepare("effect", "another", "digest", {})
        with self.assertRaisesRegex(ValueError, "invalid effect"):
            ledger.outcome("effect", "OK", {})
        with self.assertRaisesRegex(ValueError, "not found"):
            ledger.reconcile("unknown", [])
        self.assertEqual(ledger.get("effect")["state"], "PREPARED")

    def test_rehashed_orphan_is_invalid(self):
        journal = EventJournal(self.root / "journal")
        with self.assertRaises(ValueError):
            journal.append("", "start", {})
        journal.append("r", "start", {})
        row = journal.read()[0]
        del row["seq"], row["event_hash"]
        row["parent_id"] = "absent"
        digest = hashlib.sha256(canonical(row).encode()).hexdigest()
        with journal.connect() as db:
            db.execute("UPDATE events SET parent_id=?,event_hash=?", ("absent", digest))
        with self.assertRaisesRegex(ValueError, "causal parent"):
            journal.verify()

    def test_queue_transaction_rollbacks(self):
        queue = Queue(":memory:")
        self.addCleanup(queue.db.close)
        with self.assertRaises(ValueError):
            queue.enqueue("", "rev", "repair")

        failing = Mock()
        failing.execute.return_value.lastrowid = None
        with (
            patch.object(queue, "db", failing),
            self.assertRaisesRegex(RuntimeError, "insert"),
        ):
            queue.enqueue("repo", "rev", "repair")
        failing.execute.assert_called_with("ROLLBACK")
        job = queue.enqueue("repo", "rev", "repair")
        with (
            patch.object(
                queue, "event", side_effect=sqlite3.OperationalError("write failed")
            ),
            self.assertRaises(sqlite3.OperationalError),
        ):
            queue.claim(job, "rev")
        for result in ("", "head"):
            with self.assertRaises(ValueError):
                queue.complete(job, result, True)
        for name in ("", "reviewer"):
            with self.assertRaises(ValueError):
                queue.review(job, True, name, "ok")
        self.assertEqual(queue.claim(job, "rev"), "RUNNING")
        self.assertEqual(queue.claim(job, "rev"), "INVALID_STATE")
        self.assertTrue(queue.verify_chain())

    def test_release_cli_blocks_missing_or_escaping_artifacts(self):
        with self.assertRaises(ValueError):
            release_gate.assess({"evidence": {}}, self.root)
        rows = [
            None,
            {"system": "engineering", "capability": release_gate.CAPABILITIES[0]},
            {
                "system": "engineering",
                "capability": release_gate.CAPABILITIES[1],
                "evidence_file": "../escape",
            },
        ]
        self.report.write_text(json.dumps({"evidence": rows}))
        summary = self.cli(
            release_gate,
            2,
            "--manifest",
            self.report,
            "--evidence-root",
            self.root,
            "--output",
            self.output,
        )
        self.assertEqual(summary["release"], "BLOCKED")
        gates = json.loads(self.output.read_bytes())["gates"]
        self.assertIn("NO_ARTIFACT", gates[0]["errors"])
        self.assertIn("INVALID_ARTIFACT_PATH", gates[1]["errors"])

    def test_preflight_cli_rejects_invalid_data_and_labels_scope(self):
        config = {
            "catalog": {
                key: {"url": f"https://{key}.invalid", "token": "test"}
                for key in ("authoritative", "published")
            }
        }
        self.report.write_text(json.dumps(config))
        product = dict(
            sku="item",
            title="Tea",
            price="1",
            currency="USD",
            availability="in stock",
            image_url="/a",
            description="Tea",
        )
        for body, code in (({}, 2), ([{}], 2), ([product], 0)):
            response = {
                "body": body,
                "etag": "etag",
                "sha256": "test",
                "duration_ms": 1,
            }
            with patch(
                "agentic_portfolio.http_integration.call", return_value=response
            ):
                data = self.cli(
                    external, code, "--config", self.report, "--output", self.output
                )
            if code:
                self.assertEqual(data["error_type"], "ValueError")
            else:
                self.assertIn("NOT_PRODUCTION_SIGNOFF", data["scope"])

    def setup_report(self):
        repo = self.root / "defective_project"
        case = json.loads((evaluate.CASES / "adult.json").read_bytes())
        evaluate.prepare(case, repo)
        revision = git(repo, "rev-parse", "HEAD")
        engineering = dict(
            status=evaluate.SUCCESS,
            base_revision=revision,
            candidate_revision=revision,
            candidate_ref="HEAD",
        )
        catalog = dict(
            status="VERIFIED",
            verified=True,
            writeback_performed=True,
            decision_digest="digest",
            effect_id="effect",
            approval_evidence=dict(
                auth_type="openssh",
                signature_sha256="fixture",
                signed_grant={"fixture": True},
            ),
            publish_evidence={"after": {"status": "PASS", "findings": []}},
        )
        self.data = dict(
            run_id="run",
            state="PASS",
            vertical_workspace=str(self.root),
            engineering=engineering,
            catalog=catalog,
        )
        self.report.write_text(json.dumps(self.data))
        self.ledger = EffectLedger(self.report.with_suffix(".effects.sqlite3"))
        self.ledger.prepare("effect", "run", "digest", {})
        self.journal = EventJournal(self.report.with_suffix(".events.sqlite3"))

    def spans(self, broken=None):
        journal = self.journal
        stage = journal.append("run", "stage_started", {"name": "catalog"})["event_id"]
        for tool in ("git_call", "model_call", "model_call", "http_call", "validation"):
            parent = journal.append(
                "run", tool + "_started", {}, None if broken == "start" else stage
            )["event_id"]
            journal.append(
                "run", tool + "_completed", {}, stage if broken == "end" else parent
            )
        journal.append(
            "run",
            "stage_completed",
            {"name": "catalog", "outcome": "AWAITING_APPROVAL"},
            stage,
        )
        journal.append("run", "execution_finalized", {})

    def refuse(self, target, key, value, pattern):
        with patch.dict(target, {key: value}):
            self.report.write_text(json.dumps(self.data))
            with self.assertRaisesRegex(ValueError, pattern):
                exporter.collect(self.report, self.signers)
        self.report.write_text(json.dumps(self.data))

    def test_export_requires_real_span_parents(self):
        for defect, reason in (("start", "stage parent"), ("end", "started-call")):
            with self.subTest(defect=defect):
                self.report = self.root / (defect + ".json")
                self.journal = EventJournal(self.report.with_suffix(".events.sqlite3"))
                self.report.write_text(
                    json.dumps(
                        dict(
                            state="PASS",
                            run_id="run",
                            engineering={"status": evaluate.SUCCESS},
                            catalog=dict(
                                verified=True,
                                writeback_performed=True,
                                publish_evidence={
                                    "after": {"status": "PASS", "findings": []}
                                },
                            ),
                        )
                    )
                )
                self.spans(defect)
                with self.assertRaisesRegex(ValueError, reason):
                    exporter.collect(self.report)

    def test_export_rejects_mutated_evidence(self):
        self.setup_report()
        eng = self.data["engineering"]
        cat = self.data["catalog"]
        self.refuse(eng, "status", "FAILED", "engineering")
        self.refuse(cat, "verified", False, "catalog")
        self.refuse(cat, "writeback_performed", False, "publication")
        self.refuse(cat, "publish_evidence", {}, "comparison")
        self.assertFalse(self.cli(exporter, 2, *self.args)["qualified"])
        self.assertEqual(self.cli(acceptance, 2, *self.args)["status"], "BLOCKED")
        self.journal.append("run", "execution_finalized", {})
        with self.assertRaisesRegex(ValueError, "spans incomplete"):
            exporter.collect(self.report)
        self.spans()
        self.refuse(self.data, "vertical_workspace", None, "workspace")
        self.refuse(eng, "candidate_revision", "different", "candidate ref")
        self.refuse(eng, "base_revision", "different", "source branch")
        self.refuse(cat, "approval_evidence", None, "identity")
        self.refuse(cat["approval_evidence"], "signed_grant", None, "grant missing")
        with patch("agentic_portfolio.event_journal.time.time_ns", return_value=0):
            self.journal.append("run", "execution_finalized", {})
        with self.assertRaisesRegex(ValueError, "timestamp"):
            exporter.collect(self.report, self.signers, historical=True)
        with patch.object(exporter, "verify_ssh_approval"):
            self.refuse(cat, "effect_id", None, "effect identity")
            with self.assertRaisesRegex(ValueError, "durable effect"):
                exporter.collect(self.report, self.signers)

    def test_workbench_local_scope_and_missing_surfaces(self):
        self.setup_report()
        self.spans()
        self.ledger.outcome("effect", "VERIFIED", {})
        page = self.root / "view.html"
        with patch.object(ssh_approval, "verify"):
            summary = self.cli(exporter, 0, *self.args)
            self.assertIn("LOCAL", summary["scope"])
        with patch.object(exporter, "verify_ssh_approval"):
            summary = self.cli(
                acceptance,
                0,
                "--report",
                self.report,
                "--output",
                page,
                "--allowed-signers",
                self.signers,
            )
            self.assertEqual(
                summary["external_production_qualification"], "NOT_PERFORMED"
            )
            with (
                patch.object(acceptance, "build", return_value=self.report),
                self.assertRaisesRegex(ValueError, "missing workbench"),
            ):
                acceptance.accept(self.report, page, self.signers)
            for mode, reason in (
                ("count", "denominator"),
                ("review", "lifecycle"),
                ("publish", "publication"),
                ("model call", "model span"),
                ("http call", "HTTP span"),
            ):

                def incomplete(record, graph):
                    view = project(record, graph)
                    if mode == "count":
                        view["total_native_events"] += 1
                    for item in view["lifecycle"]:
                        if item["key"] == mode:
                            item["state"] = "NOT_OBSERVED"
                    view["operations"] = [
                        op for op in view["operations"] if op["tool"] != mode
                    ]
                    return view

                with (
                    patch.object(acceptance, "project", side_effect=incomplete),
                    self.assertRaisesRegex(ValueError, reason),
                ):
                    acceptance.accept(self.report, page, self.signers)

    def test_failed_evaluation_and_counterfeit_metrics(self):
        with self.assertRaisesRegex(ValueError, "invalid assertion"):
            evaluate.observations(
                dict(stdout='{"control":true,"defect":true}', exit_code=1)
            )
        destination = self.root / "eval"
        config = {"model": "offline", "url": "https://example.invalid"}
        with (
            patch("agentic_portfolio.demo.endpoint", return_value=config),
            patch.object(evaluate, "git", side_effect=["revision", "dirty"]),
            self.assertRaisesRegex(ValueError, "clean"),
        ):
            evaluate.run(destination)
        fixture = self.root / "source"
        evaluate.prepare(
            json.loads((evaluate.CASES / "adult.json").read_bytes()), fixture
        )
        with (
            patch("agentic_portfolio.demo.endpoint", return_value=config),
            patch.object(evaluate, "ROOT", fixture),
            patch(
                "agentic_portfolio.repair_agent.invoke_model",
                side_effect=OSError("offline"),
            ),
            patch.object(sys, "argv", ["eval", "run", str(destination)]),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(evaluate.main(), 2)
        result = self.cli(evaluate, 2, "metrics", destination)
        self.assertEqual(result["success_rate"], 0)
        self.assertEqual(result["negative_status"], "FAILED")
        conflict = destination / "conflict.json"
        entry = json.loads(conflict.read_bytes())

        def reject(reason):
            conflict.write_text(json.dumps(entry))
            with self.assertRaisesRegex(ValueError, reason):
                evaluate.metrics(destination)

        with patch.dict(entry, model="different"):
            reject("mixed versions")
        events = entry["report"]["events"]
        fabricated = dict(stdout='{"control":true,"defect":true}', exit_code=0)
        with patch.dict(events[0], result=fabricated):
            reject("invalid baseline")
        entry["report"]["status"] = evaluate.SUCCESS
        reject("unsubstantiated")
        events.extend(
            [
                dict(stage="independent_test_execution", result=fabricated),
                dict(stage="persistent_candidate", ref="HEAD"),
            ]
        )
        entry["report"].update(
            approved_digest="fixture",
            proposal_digest="fixture",
            candidate_ref="HEAD",
            candidate_revision=git(destination / "conflict", "rev-parse", "HEAD"),
        )
        reject("contradictory")
