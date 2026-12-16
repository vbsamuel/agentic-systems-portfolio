"""Exercise the demo without substituting a model response."""

import json
import socket
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from env_scope import temporary_env

from agentic_portfolio import demo


class DemoTests(unittest.TestCase):
    def test_missing_configuration_fails_before_setup(self):
        errors = StringIO()
        with (
            temporary_env({"MODEL_URL": "", "MODEL_NAME": ""}),
            redirect_stderr(errors),
        ):
            self.assertEqual(demo.main(), 2)
        self.assertIn("MODEL_URL", errors.getvalue())
        self.assertIn("MODEL_NAME", errors.getvalue())

    def test_unavailable_endpoint_records_real_baseline_without_candidate(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{unused.getsockname()[1]}/v1/chat/completions"
            env = {
                "MODEL_URL": url,
                "MODEL_NAME": "unavailable",
                "MODEL_TOKEN": "",
                "NO_PROXY": "127.0.0.1",
            }
            output = StringIO()
            with (
                temporary_env(env),
                patch.object(tempfile, "tempdir", tmp),
                redirect_stdout(output),
            ):
                self.assertEqual(demo.main(), 2)
            (root,) = Path(tmp).glob("repair-demo-*")
            evidence = json.loads((root / "repair.json").read_text())
            self.assertEqual(evidence["status"], "FAILED")
            self.assertIn("URLError", evidence["error"])
            self.assertFalse(evidence["mutation_performed"])
            self.assertNotIn("candidate_ref", evidence)
            baseline = evidence["events"][0]["result"]
            self.assertNotEqual(baseline["exit_code"], 0)
            self.assertIn("AssertionError: increment(0)", baseline["stderr"])
            self.assertEqual(
                json.loads(output.getvalue().splitlines()[-1])["status"], "FAILED"
            )

    def test_validator_rejects_attempt_to_skip_assertions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "verify.py").write_text(demo.VALIDATOR)
            (root / "arithmetic.py").write_text(
                "def increment(x):\n    raise SystemExit(0)\n"
            )
            result = subprocess.run(
                [sys.executable, "verify.py"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Only a pure arithmetic function", result.stderr)
