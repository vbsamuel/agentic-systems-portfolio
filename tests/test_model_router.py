"""Exercise policy, learning and receipt boundaries without network calls."""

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

from agentic_portfolio import demo
from agentic_portfolio import model_router as router
from agentic_portfolio.repair_replay import fingerprint

POLICY = Path("config/model-router.example.json")


class RouteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "policy"
        self.policy = json.loads(POLICY.read_bytes())
        self.entries = self.policy["deployments"]

    def dispatch(self, task="repair"):
        self.path.write_text(json.dumps(self.policy))
        with temporary_env({"MODEL_ROUTER": str(self.path)}):
            return router.route(
                {"token": "other", "url": "unused", "system_prompt": "system"}, task
            )

    def test_local_boundary(self):
        with (
            temporary_env({"LOCAL_LLM_BASE_URL": "https://example.invalid"}),
            self.assertRaisesRegex(ValueError, "loopback"),
        ):
            demo.endpoint()

    def test_modes(self):
        self.assertEqual(demo.endpoint()["model"], "google/gemma-4-12b")
        with temporary_env({"MODEL_ROUTER": str(POLICY), "MODEL_URL": "unused"}):
            self.assertEqual(demo.endpoint()["route"]["selected"], "gemma-local")
            with self.assertRaisesRegex(ValueError, "decision changed"):
                router.route({"route": {"selected": "other"}}, "repair")
        self.assertEqual(self.dispatch()["token"], "")
        self.policy["allowed"] = ["deepseek-local", "gemma-local"]
        self.assertEqual(self.dispatch("diagnosis")["protocol"], "openai")
        self.assertEqual(self.dispatch("catalog")["protocol"], "openai")
        self.entries["deepseek-local"]["token_env"] = "TEST_ROUTER_AUTH"
        with self.assertRaisesRegex(ValueError, "credential"):
            self.dispatch()
        with temporary_env({"TEST_ROUTER_AUTH": "from-env"}):
            routed = self.dispatch()
            self.assertEqual(routed["token"], "from-env")
            self.assertNotIn("from-env", str(routed["route"]))

    def test_integrity(self):
        with (
            temporary_env({"MODEL_ROUTER_SHA256": "bad"}),
            self.assertRaisesRegex(ValueError, "path required"),
        ):
            demo.endpoint()
        for raw in ["[]", '{"a":0,"a":1}']:
            self.path.write_text(raw)
            with (
                temporary_env({"MODEL_ROUTER": str(self.path)}),
                self.assertRaises(ValueError),
            ):
                demo.endpoint()
        with (
            temporary_env({"MODEL_ROUTER_SHA256": "bad"}),
            self.assertRaisesRegex(ValueError, "digest"),
        ):
            self.dispatch()
        for names in [["missing"], [], ["deepseek-local"], ["gemma-local"] * 2]:
            self.policy["allowed"] = names
            with self.assertRaises(ValueError):
                self.dispatch("catalog")
        self.policy["version"] = False
        with self.assertRaises(ValueError):
            self.dispatch()

    def test_offline_update(self):
        self.policy["allowed"] = list(self.entries)
        for i, group in enumerate(["training", "validation"]):
            for reward, item in enumerate(self.entries.values()):
                self.policy[group].append(
                    dict(
                        task="repair",
                        deployment_sha256=fingerprint(item),
                        evidence_sha256=fingerprint([i, reward]),
                        outcome=reward,
                        verified=True,
                    )
                )
        decision = self.dispatch()["route"]
        self.assertEqual(decision["selected"], "deepseek-local")
        self.assertEqual(decision, self.dispatch()["route"])
        self.policy["allowed"] = ["gemma-local"]
        self.assertEqual(self.dispatch()["route"]["selected"], "gemma-local")
        self.policy["validation"][0]["outcome"] = 1
        with self.assertRaisesRegex(ValueError, "calibration"):
            self.dispatch()
        self.entries["gemma-local"]["revision"] = "changed"
        with self.assertRaisesRegex(ValueError, "insufficient"):
            self.dispatch()

    def test_cli(self):
        args = [
            "router",
            "repair",
            str(POLICY),
            "--sha256",
            hashlib.sha256(POLICY.read_bytes()).hexdigest(),
        ]
        output = io.StringIO()
        with (
            patch.object(sys, "argv", args),
            redirect_stdout(output),
            self.assertRaises(SystemExit) as status,
        ):
            run_cli_module(router.__name__)
        self.assertEqual(status.exception.code, 0)
        self.assertEqual(json.loads(output.getvalue())["selected"], "gemma-local")
        args[1] = "experience"
        with (
            patch.object(sys, "argv", args),
            self.assertRaisesRegex(ValueError, "malformed"),
        ):
            router.main()
