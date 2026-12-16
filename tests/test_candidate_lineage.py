"""Compare independent readback with a real candidate made using test-only inputs."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from agentic_portfolio.repair_agent import execute
from agentic_portfolio.repair_replay import fingerprint, replay
from tools.verify_candidate import main, verify


class CandidateLineageTests(unittest.TestCase):
    @classmethod
    def git(cls, *args: str) -> str:
        return subprocess.run(
            [
                "git",
                "-C",
                str(cls.repo),
                "-c",
                "user.name=Verifier",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout.strip()

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.repo = Path(tmp.name) / "project"
        cls.repo.mkdir()
        cls.artifact = Path(tmp.name) / "report.json"
        cls.git("init", "-q")
        cls.git("config", "core.autocrlf", "true")
        (cls.repo / "module.py").write_bytes(b"value = 1\n")
        (cls.repo / "check.py").write_bytes(
            b"from module import value\nassert value == 2\n"
        )
        cls.git("add", "module.py", "check.py")
        cls.git("commit", "-qm", "defect")
        cfg = {
            "engineering": {
                "repository": str(cls.repo),
                "allowed_files": ["module.py"],
                "validation_command": [sys.executable, "check.py"],
                "timeout_seconds": 30,
                "commit_identity": {
                    "name": "Verifier",
                    "email": "test@example.invalid",
                },
            },
            "model_endpoint": {"url": "http://localhost"},
        }
        response = json.dumps(
            {
                "path": "module.py",
                "old_text": "value = 1",
                "new_text": "value = 2",
                "rationale": "restore expected value",
            }
        )
        adapter = {
            "response": response,
            "model": "test-adapter",
            "usage": {},
            "response_digest": hashlib.sha256(response.encode()).hexdigest(),
        }
        with patch("agentic_portfolio.repair_agent.invoke_model", return_value=adapter):
            cls.outcome = execute(cfg, approve=lambda r: r["proposal_digest"])

    def save(self, report: dict[str, Any]) -> str:
        data = json.dumps(report).encode()
        self.artifact.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def reseal(self, report: dict[str, Any]) -> None:
        # Model a fabricated but internally consistent journal. Git readback must
        # still independently reject the substituted candidate.
        previous = report["run_id"]
        for event in report["events"]:
            event["previous"] = previous
            del event["hash"]
            event["hash"] = previous = fingerprint(event)
        del report["integrity"]
        report["integrity"] = fingerprint(report)
        replay(report)

    def test_verify_and_reject_tampered_report(self) -> None:
        digest = self.save(self.outcome)
        before = self.git("show-ref")
        args = [
            "verify",
            str(self.artifact),
            "--repository",
            str(self.repo),
            "--sha256",
            digest,
        ]
        with patch.object(sys, "argv", args):
            self.assertEqual(main(), 0)
            self.artifact.write_bytes(self.artifact.read_bytes() + b" ")
            self.assertEqual(main(), 2)
        self.assertEqual(before, self.git("show-ref"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_dirty_source_and_ref_drift(self) -> None:
        digest = self.save(self.outcome)
        path = self.repo / "untracked"
        path.touch()
        try:
            with self.assertRaisesRegex(ValueError, "dirty"):
                verify(self.artifact, digest, self.repo)
        finally:
            path.unlink()
        ref = self.outcome["candidate_ref"]
        self.git("update-ref", ref, self.outcome["base_revision"])
        try:
            with self.assertRaisesRegex(ValueError, "ref drift"):
                verify(self.artifact, digest, self.repo)
        finally:
            self.git("update-ref", ref, self.outcome["candidate_revision"])

    def test_report_changes_even_with_new_pin(self) -> None:
        for field, value in (
            ("status", "AWAITING_APPROVAL"),
            ("allowed_files", ["check.py"]),
            ("diff", "altered"),
            ("tree", "0" * 40),
        ):
            with self.subTest(field=field):
                report = copy.deepcopy(self.outcome)
                target = (
                    report
                    if field in report
                    else next(
                        e for e in report["events"] if e["stage"] == "actual_mutation"
                    )
                )
                target[field] = value
                if field == "tree":
                    report["events"][6]["tree"] = value
                if field in ("tree", "diff"):
                    self.reseal(report)
                with self.assertRaises(ValueError):
                    verify(self.artifact, self.save(report), self.repo)

    def test_independent_git_checks_on_substituted_candidates(self) -> None:
        for fault, message in (
            ("parent", "parent"),
            ("extra", "unexpected paths"),
            ("wrong", "bytes"),
        ):
            with self.subTest(fault=fault):
                report = copy.deepcopy(self.outcome)
                base = report["base_revision"]
                (self.repo / "module.py").write_bytes(
                    b"value = 3\n" if fault == "wrong" else b"value = 2\n"
                )
                if fault == "extra":
                    (self.repo / "check.py").write_bytes(b"assert True\n")
                self.git("add", "-u")
                tree = self.git("write-tree")
                self.git(
                    "restore", "--staged", "--worktree", "--", "module.py", "check.py"
                )
                parent = report["candidate_revision"] if fault == "parent" else base
                sha = self.git("commit-tree", tree, "-p", parent, "-m", "substitution")
                ref = "refs/agentic-repairs/" + sha
                self.git("update-ref", ref, sha)
                report.update(candidate_revision=sha, candidate_ref=ref)
                for event in report["events"]:
                    if event["stage"] == "actual_mutation":
                        event["tree"] = tree
                        event["diff"] = self.git("diff", base, sha, "--", "module.py")
                    if event["stage"] == "persistence_intent":
                        event.update(candidate_revision=sha, ref=ref, tree=tree)
                    if event["stage"] == "persistent_candidate":
                        event.update(candidate_revision=sha, ref=ref)
                self.reseal(report)
                with self.assertRaisesRegex(ValueError, message):
                    verify(self.artifact, self.save(report), self.repo)
