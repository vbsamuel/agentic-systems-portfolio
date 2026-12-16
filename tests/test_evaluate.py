"""Run each raw defect with the real validation subprocess."""

import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path

from agentic_portfolio.evaluate import CASES, metrics, observations, prepare
from agentic_portfolio.repair_agent import run_isolated_check


class EvaluationTests(unittest.TestCase):
    def test_all_baselines_fail_and_preserve_control(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = list(CASES.glob("*.json"))
            self.assertGreaterEqual(len(paths), 5)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                metrics(Path(temp))
            for path in paths:
                with self.subTest(case=path.stem):
                    repo = Path(temp) / path.stem
                    spec = prepare(json.loads(path.read_bytes()), repo)
                    start = time.monotonic()
                    result = run_isolated_check(
                        spec["validation_command"], str(repo), 15
                    )
                    self.assertEqual(
                        observations(result), {"control": True, "defect": False}
                    )
                    report = {
                        "case": path.stem,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "revision": "baseline-test",
                        "model": "not-called",
                        "elapsed": time.monotonic() - start,
                        "report": {
                            "status": "BASELINE_ONLY",
                            "events": [
                                {"stage": "baseline_reproduction", "result": result}
                            ],
                        },
                    }
                    record = Path(temp) / path.name
                    record.write_text(json.dumps(report), encoding="utf-8")
            summary = metrics(Path(temp))
            self.assertEqual(summary["success_rate"], 0)
            self.assertIsNone(summary["regression_rate"])
            self.assertIsNone(summary["total_tokens"])
            report["sha256"] = "invalid"
            record.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "case drift"):
                metrics(Path(temp))
