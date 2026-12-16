"""Check the deterministic reducer against real worktrees and controlled decisions."""

import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cli_runner import run_cli_module
from env_scope import temporary_env

from agentic_portfolio import model_router, repair_agent, repair_replay


def seal(record):
    record.pop("integrity", None)
    record["integrity"] = repair_replay.fingerprint(record)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        repo = self.root / "repo"
        repo.mkdir()
        repair_agent.git(repo, "init", "-q")
        (repo / "math_example.py").write_text("value = 3\n")
        repair_agent.git(repo, "add", ".")
        repair_agent.git(
            repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "test input",
        )
        self.spec = {
            "repository": str(repo),
            "allowed_files": ["math_example.py"],
            "validation_command": [
                sys.executable,
                "-c",
                "from math_example import value; assert value == 4",
            ],
            "timeout_seconds": 30,
            "commit_identity": {"name": "Test", "email": "test@example.invalid"},
        }
        self.config = {
            "engineering": self.spec,
            "model_endpoint": {"url": "http://localhost"},
        }
        self.proposal = {
            "path": "math_example.py",
            "old_text": "value = 3",
            "new_text": "value = 4",
            "rationale": "match expected value",
        }

    def model(self, identity="test-only", **changes):
        text = json.dumps(self.proposal | changes)
        return patch.object(
            repair_agent,
            "invoke_model",
            return_value={
                "response": text,
                "response_digest": hashlib.sha256(text.encode()).hexdigest(),
                "usage": {"total_tokens": 45},
                "model": identity,
            },
        )

    def test_managed_outcomes(self):
        path = self.root / "report.json"

        def extract(report):
            data = json.dumps(report).encode()
            path.write_bytes(data)
            return model_router.experience(path, hashlib.sha256(data).hexdigest())

        with self.model():
            with self.assertRaisesRegex(ValueError, "no verified outcome"):
                extract(repair_agent.execute(self.config))
            with self.assertRaisesRegex(ValueError, "managed repair"):
                extract(
                    repair_agent.execute(
                        self.config, approve=lambda r: r["proposal_digest"]
                    )
                )
        with (
            temporary_env({"MODEL_ROUTER": "config/model-router.example.json"}),
            self.model(),
        ):
            with self.assertRaisesRegex(ValueError, "identity changed"):
                extract(
                    repair_agent.execute(
                        self.config, approve=lambda r: r["proposal_digest"]
                    )
                )
        files = []
        for value in (4, 4, 6):
            with (
                temporary_env({"MODEL_ROUTER": "config/model-router.example.json"}),
                self.model(identity="google/gemma-4-12b", new_text=f"value = {value}"),
            ):
                report = repair_agent.execute(
                    self.config, approve=lambda r: r["proposal_digest"]
                )
                row = extract(report)
                self.assertEqual(row["outcome"], int(value == 4))
                self.assertEqual(row["evidence_sha256"], report["integrity"])
                self.assertNotIn("math_example", str(row))
                saved = self.root / f"record-{len(files)}"
                saved.write_bytes(path.read_bytes())
                files.append(
                    [str(saved), hashlib.sha256(saved.read_bytes()).hexdigest()]
                )
        policy = Path("config/model-router.example.json")
        args = [
            "router",
            "update",
            str(policy),
            "--sha256",
            hashlib.sha256(policy.read_bytes()).hexdigest(),
            "--training",
            *files[0],
            "--validation",
            *files[1],
        ]
        output = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(output):
            self.assertEqual(model_router.main(), 0)
        learned = json.loads(output.getvalue())
        self.assertEqual(learned["training"][0]["outcome"], 1)
        with self.assertRaisesRegex(ValueError, "calibration"):
            model_router.update(learned, [], [files[2]])

    def test_rejections(self):
        with (
            patch.dict(self.spec, timeout_seconds=0),
            self.assertRaisesRegex(ValueError, "positive"),
        ):
            repair_agent.execute(self.config)
        with self.model():
            pending = repair_agent.execute(self.config)
            self.assertEqual(
                repair_replay.replay(pending)["status"], "AWAITING_APPROVAL"
            )
            declined = repair_agent.execute(self.config, approve=lambda report: "")
            self.assertEqual(
                repair_replay.replay(declined)["reason"], "review declined"
            )
        with self.model(new_text="value = 6"):
            rejected = repair_agent.execute(
                self.config, approve=lambda report: report["proposal_digest"]
            )
            self.assertEqual(
                repair_replay.replay(rejected)["status"], "FAILED_VERIFICATION"
            )
        with self.model(path="../test.py"):
            report = {}
            with self.assertRaisesRegex(ValueError, "unauthorized"):
                repair_agent.execute(self.config, report=report)
            self.assertEqual(repair_replay.replay(report)["status"], "FAILED")

    def test_no_side_effects_or_credit_for_altered_evidence(self):
        with self.model():
            source = repair_agent.execute(
                self.config, approve=lambda report: report["proposal_digest"]
            )
        original = copy.deepcopy(source)
        with (
            patch("subprocess.run", side_effect=AssertionError),
            patch.object(repair_agent, "invoke_model", side_effect=AssertionError),
        ):
            first = repair_replay.replay(source)
            self.assertEqual(
                first,
                repair_replay.replay(json.loads(json.dumps(source, sort_keys=True))),
            )
        self.assertEqual(source, original)
        self.assertEqual(first["total_tokens"], 45)
        self.assertEqual(first["validation_results"], 2)
        for key, value in (
            ("approved_digest", None),
            ("command", ["other"]),
            ("candidate_ref", "refs/heads/main"),
            ("status", "DECLINED"),
            ("resources", {"elapsed_ns": 0, "process_cpu_ns": 0}),
        ):
            altered = source | {key: value}
            seal(altered)
            with self.subTest(key=key), self.assertRaises(ValueError):
                repair_replay.replay(altered)
        with self.assertRaisesRegex(ValueError, "integrity"):
            repair_replay.replay(source | {"run_id": "different"})
        for events in (
            source["events"][1:],
            source["events"][::-1],
            source["events"] + [source["events"][0]],
        ):
            altered = source | {"events": events}
            seal(altered)
            with self.assertRaises(ValueError):
                repair_replay.replay(altered)
        altered = source | {
            "events": source["events"][:2],
            "status": "DECLINED",
            "mutation_performed": False,
            "approved_digest": None,
        }
        del altered["candidate_revision"], altered["candidate_ref"]
        seal(altered)
        with self.assertRaisesRegex(ValueError, "terminal"):
            repair_replay.replay(altered)

    def test_cli_checkpoint_matches_only_exact_bytes(self):
        path = self.root / "report.json"
        with self.model(), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(repair_agent.run_cli(self.config, path, False), 2)
        digest = json.loads(output.getvalue())["sha256"]
        self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())
        journal = self.root / "report.json.events.jsonl"
        args = ["replay", str(path), "--sha256", digest, "--journal", str(journal)]
        with (
            patch.object(sys, "argv", args),
            redirect_stdout(io.StringIO()),
            self.assertRaises(SystemExit) as rc,
        ):
            run_cli_module(repair_replay.__name__)
        self.assertEqual(rc.exception.code, 0)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            repair_replay._unique([("stage", 1), ("stage", 2)])
        journal.write_bytes(b"")
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
            self.assertEqual(repair_replay.main(), 2)
            path.write_bytes(path.read_bytes() + b" ")
            self.assertEqual(repair_replay.main(), 2)
        with self.assertRaises(FileExistsError):
            repair_agent.run_cli(self.config, path, False)
