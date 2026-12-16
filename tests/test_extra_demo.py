"""Boundary and fault-injection tests. Model and service doubles are test-only."""

import io
import json
import runpy
import secrets
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import Mock, patch

from env_scope import temporary_env

from agentic_portfolio import approve, demo, finish, vertical
from agentic_portfolio import engineering_flow as flow
from agentic_portfolio import integrated_run as integrated
from agentic_portfolio import live_e2e as live
from agentic_portfolio import operator_release as release
from agentic_portfolio import operator_review as review
from agentic_portfolio import operator_session as session
from agentic_portfolio import qualification as qual
from agentic_portfolio import repair_agent as repair

KEY = "AGENTIC_APPROVAL_SIGNING_KEY"
MODEL = {"MODEL_URL": "http://localhost", "MODEL_NAME": "test-adapter"}
POLICY = {"engineering_worktree_mutation": False, "catalog_writeback": False}
CAT = {
    "status": "AWAITING_APPROVAL",
    "decision": {"action": "CORRECT"},
    "decision_digest": "digest",
    "before": {"findings": []},
}
REVIEW = {
    "run_id": "test",
    "state": "BLOCKED_CATALOG",
    "catalog": CAT,
    "engineering": {
        "status": "VERIFIED_CANDIDATE_PERSISTED",
        "candidate_revision": "sha",
    },
}


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = self.root / "config.json"
        self.out = self.root / "run.json"
        self.args = ["--config", str(self.cfg), "--output", str(self.out)]
        self.cli = [
            "--config",
            str(self.cfg),
            "--report",
            str(self.out),
            "--reviewer",
            "qa",
        ]
        self.keys = ["--ssh-private-key", "key", "--allowed-signers", "signers"]
        self.base = {
            "approvals": POLICY,
            "vertical": {},
            "catalog_model_endpoint": {},
            "catalog_model_driven": True,
            "catalog_authority_policy": {"catalog_is_source_of_truth": True},
        }
        self.cfg.write_text(json.dumps(self.base))
        self.out.write_text(json.dumps(REVIEW))

    def invoke(self, module, args, code):
        with patch.object(sys, "argv", [module.__name__, *args]):
            self.assertEqual(module.main(), code)

    def test_command_entrypoints(self):
        with (
            warnings.catch_warnings(),
            patch.object(sys, "argv", ["tool", "--help"]),
            patch("sys.stdout", new_callable=io.StringIO),
        ):
            warnings.simplefilter("ignore", RuntimeWarning)
            for mod in (
                approve,
                finish,
                integrated,
                live,
                release,
                review,
                session,
                qual,
                repair,
                vertical,
            ):
                with self.subTest(module=mod), self.assertRaises(SystemExit) as exit:
                    runpy.run_module(mod.__name__, run_name="__main__")
                self.assertEqual(exit.exception.code, 0)

    def test_approval_grant_cli(self):
        dest = self.root / "grant"
        args = self.cli[2:] + ["--output", str(dest), "--confirm-local-publish"]
        with temporary_env({KEY: ""}), self.assertRaisesRegex(ValueError, "configured"):
            self.invoke(approve, args, None)
        with temporary_env({KEY: secrets.token_hex()}):
            with self.assertRaisesRegex(ValueError, "duration"):
                self.invoke(approve, args + ["--minutes", "0"], None)
            self.invoke(approve, args, None)
            self.assertEqual(json.loads(dest.read_text())["decision_digest"], "digest")
            with self.assertRaises(FileExistsError):
                self.invoke(approve, args, None)
            self.out.write_text("{}")
            with self.assertRaisesRegex(ValueError, "CORRECT"):
                self.invoke(approve, args, None)

    def test_finish(self):
        args = self.cli + ["--confirm-local-publish"]
        with temporary_env({KEY: ""}):
            self.invoke(finish, self.cli, 2)
            self.invoke(finish, args, 2)
            self.invoke(finish, args + self.keys[:2], 2)
        with (
            temporary_env({KEY: secrets.token_hex()}),
            patch.object(finish, "run", return_value=REVIEW) as run,
        ):
            self.invoke(finish, args, 2)
            self.assertTrue(
                run.call_args.args[0]["catalog_approval_grant"]["signature"]
            )
            with (
                patch.object(finish, "ssh_sign", return_value={}),
                patch.object(finish, "ssh_verify") as verify,
            ):
                self.invoke(finish, args + self.keys, 2)
                verify.assert_called_once()
            for cfg in ({}, {"catalog_model_driven": True}):
                self.cfg.write_text(json.dumps(cfg))
                self.invoke(finish, args, 2)
            self.out.write_text("{}")
            self.invoke(finish, args, 2)
            self.assertEqual(run.call_count, 2)

    def test_review_and_release(self):
        args = [
            "--base-config",
            str(self.cfg),
            "--workspace",
            str(self.root / "workspace"),
            "--private-config",
            str(self.root / "private"),
            "--report",
            str(self.out),
        ]
        self.out.unlink()
        with patch.object(review, "run", return_value=REVIEW):
            for config, code in (
                ({}, 2),
                ({"catalog_model_driven": True}, 2),
                (self.base, 0),
            ):
                self.cfg.write_text(json.dumps(config))
                self.invoke(review, args, code)
        args = self.cli + self.keys + ["--evidence", "e", "--workbench", "w"]
        self.invoke(release, args, 2)
        with patch.object(release, "qualify", return_value={"scope": "test"}) as call:
            self.invoke(release, args + ["--confirm-local-publish"], 0)
            self.assertTrue(call.call_args.kwargs["confirmed"])

    def test_session_recovery(self):
        args = ["--run-root", str(self.root), "--reviewer", "qa", *self.keys]
        with self.assertRaises(SystemExit):
            self.invoke(session, args, 2)
        args += ["--resume-report", str(self.out), "--base-config", str(self.cfg)]
        self.invoke(session, args, 2)
        (self.root / "runtime.json").write_text(json.dumps(self.base))
        self.out.write_text("{}")
        self.invoke(session, args, 2)
        self.out.write_text(json.dumps(REVIEW))
        with patch.object(vertical, "run", side_effect=[{}, REVIEW]) as run:
            self.invoke(session, args, 2)
            result = session.session(
                self.cfg,
                self.root,
                "qa",
                "key",
                "signers",
                lambda prompt: "reject",
                self.out,
            )
            self.assertFalse(result["publication_performed"])
            self.assertFalse(run.call_args.args[0]["approvals"]["catalog_writeback"])
        with patch.object(session, "session", return_value={"state": "DEFERRED"}):
            self.invoke(session, args, 0)

    def test_heartbeat_during_interruption(self):
        ticker = Mock()
        ticker.wait.side_effect = [False, False, True]
        thread = Mock()
        thread.Thread.side_effect = lambda target, daemon: Mock(start=target)
        thread.Event.return_value = ticker
        with (
            patch.object(session, "threading", thread),
            patch.object(session, "prepare", side_effect=KeyboardInterrupt),
            patch.object(session.uuid, "uuid4", return_value=Mock(hex=".")),
            patch.object(session.json, "loads", side_effect=[ValueError(), REVIEW]),
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            with self.assertRaises(KeyboardInterrupt):
                session.session(self.cfg, self.root, "qa", "key", "signers")
            self.assertIn("waiting for readable progress", output.getvalue())
            self.assertIn("catalog model", output.getvalue())
            ticker.set.assert_called_once()

    def test_qualification_faults(self):
        self.invoke(qual, ["--output", str(self.out)], 0)
        self.assertTrue(json.loads(self.out.read_text())["passed"])
        self.assertFalse(
            qual.Qualification().check("a", "b", lambda: 1 / 0, bool)["accepted"]
        )
        self.assertEqual(
            qual._expect_exception(lambda: None, ValueError), "NO_EXCEPTION"
        )
        with patch.object(
            qual,
            "verify_change",
            side_effect=[
                Mock(status="FAILED", exit_code=0),
                Mock(status="FAILED", exit_code=9),
            ],
        ):
            self.assertEqual(
                qual._failed_check(Mock(), "repo", "sha"), "UNEXPECTED_EXECUTION_RESULT"
            )
            self.assertEqual(
                qual._failed_check(Mock(), "repo", "sha"), "INVALID_APPROVAL_ACCEPTED"
            )

    def test_validation_faults(self):
        q = Mock()
        q.claim.return_value = "RUNNING"
        cmd = ("python", "-V")
        with patch.object(flow, "git_revision", return_value="sha"):
            for candidate, command, limit in (
                ("sha", (), 1),
                ("sha", cmd, 0),
                ("other", cmd, 1),
            ):
                with self.assertRaises(ValueError):
                    flow.verify_change(q, "repo", "sha", candidate, command, limit)
            with patch.object(
                subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd, 1)
            ):
                result = flow.verify_change(q, "repo", "sha", "sha", cmd)
                self.assertEqual(result.exit_code, 124)
            q.claim.return_value = "BUSY"
            with self.assertRaises(RuntimeError):
                flow.verify_change(q, "repo", "sha", "sha", cmd)

    def test_live_failure_reports(self):
        self.cfg.unlink()
        self.out.unlink()
        self.invoke(live, self.args, 2)
        self.out.write_text("{")
        self.invoke(live, self.args, 2)
        self.cfg.write_text(json.dumps({"approvals": POLICY}))
        self.invoke(live, self.args, 2)
        self.assertEqual(
            json.loads(self.out.read_text())["stages"][0]["state"], "FAILED"
        )
        with self.assertRaisesRegex(ValueError, "booleans"):
            live.execute({"approvals": {}}, self.out)
        resume = {
            "resume_verified_engineering": True,
            "engineering": {"repository": "unused"},
        }
        with self.assertRaisesRegex(ValueError, "verification missing"):
            live.execute(resume, self.out)
        self.out.write_text(
            json.dumps(
                {"engineering": dict(REVIEW["engineering"], base_revision="old")}
            )
        )
        with (
            patch.object(subprocess, "run", return_value=Mock(stdout="new")),
            self.assertRaisesRegex(ValueError, "clean source"),
        ):
            live.execute(resume, self.out)
        with patch.object(live, "execute_repair", return_value={"status": "DECLINED"}):
            self.invoke(live, self.args, 2)
            self.assertEqual(
                json.loads(self.out.read_text())["state"], "BLOCKED_ENGINEERING"
            )

    def test_vertical_locks(self):
        lock = self.root / "lock"
        for module, platform, func in (
            ("fcntl", "linux", "flock"),
            ("msvcrt", "win32", "locking"),
        ):
            api = Mock(LOCK_EX=2, LOCK_NB=4, LK_NBLCK=1)
            with (
                patch.dict(sys.modules, {module: api}),
                patch.object(sys, "platform", platform),
            ):
                with vertical.operator_lock(lock):
                    getattr(api, func).assert_called_once()
                getattr(api, func).side_effect = PermissionError
                with (
                    self.assertRaisesRegex(RuntimeError, "another operator"),
                    vertical.operator_lock(lock),
                ):
                    self.fail("double lock")
        with patch.object(vertical, "run", return_value=REVIEW):
            self.invoke(vertical, self.args, 2)
        self.invoke(vertical, self.args, 2)
        (self.root / "defective_project" / ".git").mkdir(parents=True)
        with (
            patch.object(vertical, "git", return_value="dirty"),
            self.assertRaisesRegex(ValueError, "not clean"),
        ):
            vertical.run({"vertical": {"workspace": str(self.root)}}, self.out)

    def test_model_response_limits(self):
        with temporary_env(MODEL):
            config = demo.endpoint()
        config.update(max_tokens=4)
        for limit in [1, 1000]:
            config["max_response_bytes"] = limit
            data = io.BytesIO(b'{"choices":[{"message":{"content":""}}]}')
            with (
                patch.object(integrated, "urlopen", return_value=data),
                self.assertRaisesRegex(ValueError, "exceeds|empty"),
            ):
                integrated.invoke_model(config, "diagnose")
        events = []
        with self.assertRaises(ZeroDivisionError):
            integrated.stage(events, "test", "failure", lambda: 1 / 0)
        self.assertEqual(events[0]["status"], "FAILED")

    def test_integrated(self):
        url = {"url": "http://localhost", "token": "test"}
        config = {
            "engineering": {
                "repository": str(self.root),
                "validation_command": [sys.executable, "-V"],
                "timeout_seconds": 20,
            },
            "model_endpoint": url,
            "catalog": {"authoritative": url, "published": url},
            "approved_actions": {
                "engineering_validation": True,
                "catalog_writeback": True,
            },
        }
        product = {
            "sku": "x",
            "title": "t",
            "price": "2",
            "availability": "yes",
            "image_url": "a",
            "currency": "USD",
            "description": "text",
        }
        truth = {"body": [product], "etag": "1"}
        observed = {"body": [dict(product, price="1")], "etag": "2"}
        self.cfg.write_text(json.dumps(config))
        with (
            patch.object(integrated, "git_revision", return_value="sha"),
            patch.object(
                integrated, "invoke_model", return_value={"response_digest": "test"}
            ),
            patch.object(integrated, "call") as call,
        ):
            with self.assertRaisesRegex(ValueError, "cannot publish"):
                integrated.execute(config)
            call.assert_not_called()
            config["approved_actions"]["catalog_writeback"] = False
            self.cfg.write_text(json.dumps(config))
            call.side_effect = [truth, truth, truth]
            self.invoke(integrated, self.args, 0)
            self.assertEqual(
                json.loads(self.out.read_text())["catalog"]["mutation"]["status"],
                "NO_CHANGE_NEEDED",
            )
            for before, after in (
                (truth, observed),
                (truth, dict(observed, etag="")),
                (truth, dict(observed, body=[])),
                ({"body": [{"sku": "x"}]}, observed),
            ):
                call.side_effect = [before, after, after]
                result = integrated.execute(config)
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(
                    result["catalog"]["mutation"]["status"], "REVIEW_REQUIRED"
                )
            self.assertTrue(
                all(
                    item.kwargs.get("method", "GET") == "GET"
                    for item in call.call_args_list
                )
            )
            call.side_effect = TimeoutError
            self.invoke(integrated, self.args, 2)
            self.assertEqual(json.loads(self.out.read_text())["status"], "FAILED")

    def test_demo(self):
        with temporary_env({"MODEL_URL": ""}), self.assertRaises(SystemExit) as exit:
            runpy.run_module(demo.__name__, run_name="__main__")
        self.assertEqual(exit.exception.code, 2)
        with (
            temporary_env(MODEL),
            patch.object(tempfile, "mkdtemp", return_value=str(self.root)),
            patch.object(demo, "run_cli", return_value=2) as run,
        ):
            self.assertEqual(demo.main(), 2)
            config, out, interactive = run.call_args.args
            self.assertTrue(interactive)
            spec = config["engineering"]
            result = repair.run_isolated_check(
                spec["validation_command"], spec["repository"], 20
            )
            self.assertIn("AssertionError", result["stderr"])
            self.assertFalse(out.exists())
        with patch("builtins.input", return_value=" abc "):
            self.assertEqual(repair.review({}), "abc")

    def test_repair_config_failures(self):
        with self.assertRaisesRegex(ValueError, "invalid proposal"):
            repair.parse_proposal(
                '{"path":"","old_text":"x","new_text":"y","rationale":"fix"}'
            )
        spec = {
            "repository": str(self.root),
            "allowed_files": ["app.py"],
            "timeout_seconds": 1,
            "validation_command": [],
        }
        cfg = {"engineering": spec}
        with self.assertRaisesRegex(ValueError, "outside"):
            repair.run_cli(cfg, self.out, False)
        repo = self.root / "target"
        repo.mkdir()
        spec["repository"] = str(repo)
        self.cfg.write_text(json.dumps(cfg))
        self.out.unlink()
        self.invoke(repair, self.args, 2)
        self.assertIn("model_endpoint.url", self.out.read_text())
        cfg["model_endpoint"] = {"url": "http://localhost"}
        with patch.object(repair, "git", return_value=""):
            for files, error in (
                ("app", "list"),
                (["../app"], "allowlisted"),
                (["app.py"], "argv"),
            ):
                spec["allowed_files"] = files
                with self.assertRaisesRegex(ValueError, error):
                    repair.execute(cfg)

    def test_repair_faults(self):
        spec = {
            "repository": str(self.root),
            "allowed_files": ["app.py"],
            "timeout_seconds": 5,
            "validation_command": ["python", "-V"],
            "commit_identity": {"name": "test", "email": "test@example.invalid"},
        }
        cfg = {"engineering": spec, "model_endpoint": {"url": "http://localhost"}}
        proposal = {
            "path": "app.py",
            "old_text": "bad",
            "new_text": "good",
            "rationale": "test",
        }
        model = {
            "response": json.dumps(proposal),
            "model": "test",
            "usage": {},
            "response_digest": "test",
        }

        def git(path, command, *args):
            if command == "worktree":
                target = Path(args[2])
                target.mkdir()
                (target / "app.py").write_text("bad")
            if command == "ls-files" and "-s" in args:
                return "100644 blob"
            if command == "rev-parse":
                return "head"
            if command == "diff" and "--cached" in args:
                return "app.py"
            if command in {"write-tree", "-c"}:
                return "object"
            return ""

        def allowed(report):
            return report["proposal_digest"]

        with (
            patch.object(repair, "invoke_model", return_value=model),
            patch.object(repair, "run_isolated_check") as check,
            patch.object(repair, "git") as vcs,
            patch.object(subprocess, "run"),
        ):
            for fault, error in (
                ("drift", "repository drift"),
                ("passing", "already pass"),
                ("missing", "symbolic"),
                ("redirect", "path traversal"),
                ("nonunique", "not unique"),
                ("bool", "interactive"),
                ("race", "file changed"),
                ("scope", "escaped"),
                ("validator", "changed candidate"),
                ("identity", "commit_identity"),
                ("ref", "persistence"),
                ("decline", None),
            ):

                def faulty_git(path, command, *args):
                    if fault == "drift" and command == "status" and "-uall" in args:
                        return "dirty"
                    if fault == "missing" and command == "ls-files":
                        return ""
                    if fault == "scope" and command == "diff":
                        return "test.py"
                    if (
                        fault == "validator"
                        and command == "diff"
                        and "--cached" not in args
                    ):
                        return "changed"
                    return git(path, command, *args)

                vcs.side_effect = faulty_git
                check.side_effect = [
                    {"exit_code": int(fault != "passing")},
                    {"exit_code": 0},
                ]
                model["response"] = json.dumps(
                    dict(
                        proposal, old_text="unknown" if fault == "nonunique" else "bad"
                    )
                )
                spec["commit_identity"]["name"] = "" if fault == "identity" else "test"
                original = Path.resolve

                def resolve(path, *args, **kwargs):
                    if (
                        path.name == "app.py"
                        and kwargs.get("strict")
                        and fault == "redirect"
                    ):
                        return self.cfg
                    if (
                        path.name == "app.py"
                        and kwargs.get("strict")
                        and fault == "race"
                    ):
                        path.write_text("bad edited")
                    return original(path, *args, **kwargs)

                def review_callback(report):
                    if fault == "race":
                        target = next(
                            call.args[4]
                            for call in vcs.call_args_list[::-1]
                            if call.args[1] == "worktree"
                        )
                        (Path(target) / "app.py").write_text("changed")
                    return allowed(report)

                with self.subTest(fault=fault), patch.object(Path, "resolve", resolve):
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            repair.execute(
                                cfg,
                                approve=True if fault == "bool" else review_callback,
                            )
                    else:
                        result = repair.execute(cfg, approve=lambda _: "")
                        self.assertEqual(result["status"], "DECLINED")
